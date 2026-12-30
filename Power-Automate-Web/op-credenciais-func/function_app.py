"""
Azure Function (Python, modelo v2) que entrega credenciais do 1Password ao Power Automate.

A Function NÃO chama nenhum sistema de destino. Ela só lê campos de itens do 1Password
(via SDK + Service Account) e devolve os valores ao fluxo, que faz a chamada à API (ex.: Jira).

  Power Automate --POST /api/credenciais--> Function --SDK--> 1Password (Service Account)
  Power Automate --usa a credencial--------> API de destino (Jira, ERP, etc.)

Contrato:
  POST /api/credenciais
  Header: x-functions-key: <chave da função>
  Corpo:  {"item": "poc-atlassian", "campos": ["username", "password"]}
  Retorno 200: {"username": "...", "password": "..."}

Configurações (App Settings):
  OP_SERVICE_ACCOUNT_TOKEN  Token da Service Account (use referência ao Key Vault)
  OP_VAULT                  Cofre fixo de onde a Function lê. Ex.: POC
  OP_ALLOWED_ITEMS          Itens que podem ser lidos, separados por vírgula. Ex.: poc-atlassian,erp-api
"""

import json
import logging
import os
import re

import azure.functions as func
from onepassword.client import Client

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)

# Só letras, números, ponto, hífen e sublinhado: impede montar referências para outros cofres
NOME_VALIDO = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
CAMPOS_PADRAO = ["username", "password"]
MAX_CAMPOS = 10

_client: Client | None = None


async def _get_client() -> Client:
    """Autentica uma vez e reaproveita a sessão entre execuções da Function."""
    global _client
    if _client is None:
        _client = await Client.authenticate(
            auth=os.environ["OP_SERVICE_ACCOUNT_TOKEN"],
            integration_name="Power Automate Credenciais",
            integration_version="v1.0.0",
        )
    return _client


def _itens_permitidos() -> set[str]:
    valor = os.environ.get("OP_ALLOWED_ITEMS", "")
    return {x.strip() for x in valor.split(",") if x.strip()}


def _resposta(corpo: dict, status: int = 200) -> func.HttpResponse:
    return func.HttpResponse(
        json.dumps(corpo, ensure_ascii=False),
        status_code=status,
        mimetype="application/json",
        headers={"Cache-Control": "no-store"},
    )


@app.route(route="credenciais", methods=["POST"])
async def credenciais(req: func.HttpRequest) -> func.HttpResponse:
    global _client

    # 1. Validar a entrada
    try:
        corpo = req.get_json() or {}
    except ValueError:
        return _resposta({"erro": "JSON inválido"}, 400)

    item = corpo.get("item")
    campos = corpo.get("campos") or CAMPOS_PADRAO

    if not isinstance(item, str) or not NOME_VALIDO.match(item):
        return _resposta({"erro": "Informe 'item' com letras, números, '.', '-' ou '_'"}, 400)
    if (
        not isinstance(campos, list)
        or len(campos) > MAX_CAMPOS
        or not all(isinstance(c, str) and NOME_VALIDO.match(c) for c in campos)
    ):
        return _resposta({"erro": f"'campos' deve ser uma lista com até {MAX_CAMPOS} nomes válidos"}, 400)

    # 2. Conferir a configuração e a lista de itens liberados
    vault = os.environ.get("OP_VAULT", "")
    permitidos = _itens_permitidos()
    if not vault or not permitidos:
        logging.error("Configuração ausente: OP_VAULT e/ou OP_ALLOWED_ITEMS")
        return _resposta({"erro": "Function não configurada"}, 500)
    if item not in permitidos:
        logging.warning("Item não permitido solicitado: %s", item)
        return _resposta({"erro": "Item não permitido"}, 403)

    # 3. Ler os campos no 1Password
    try:
        client = await _get_client()
        resultado = {}
        for campo in campos:
            resultado[campo] = await client.secrets.resolve(f"op://{vault}/{item}/{campo}")
    except KeyError:
        logging.error("Configuração ausente: OP_SERVICE_ACCOUNT_TOKEN")
        return _resposta({"erro": "Function não configurada"}, 500)
    except Exception as e:
        # Registra só o tipo do erro: a mensagem pode conter dados do 1Password
        if isinstance(e, OSError):
            # Erro de sistema (ex.: biblioteca nativa do SDK): a mensagem não contém segredos
            logging.error("Falha ao ler %s/%s: OSError: %s", item, campos, e)
        else:
            logging.error("Falha ao ler %s/%s: %s", item, campos, type(e).__name__)
        _client = None  # força nova autenticação na próxima chamada (ex.: token trocado)
        return _resposta({"erro": "Não foi possível ler o item ou os campos no 1Password"}, 502)

    # Auditoria sem valores
    logging.info("Credenciais entregues: item=%s campos=%s", item, campos)
    return _resposta(resultado)


@app.route(route="health", methods=["GET"], auth_level=func.AuthLevel.ANONYMOUS)
def health(req: func.HttpRequest) -> func.HttpResponse:
    return _resposta({"status": "ok"})
