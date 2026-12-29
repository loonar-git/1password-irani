"""
Azure Function (Python 3.12): lê as credenciais de um banco SQL no 1Password e executa uma consulta.

  Power Automate --POST /api/sql-consulta--> Function --SDK--> 1Password (4 campos do item)
                                                    --pymssql--> Banco SQL --> linhas

Contrato:
  POST /api/sql-consulta
  Header: x-functions-key: <chave da função>
  Corpo:  {"cofre": "POC", "item": "sql-teste", "query": "SELECT id, cliente FROM pedidos WHERE data >= %s", "parametros": ["2026-12-01"]}
  Retorno 200: {"colunas": ["id", "cliente"], "linhas": [[1, "Acme"]], "total": 1}

Configurações (App Settings):
  OP_SERVICE_ACCOUNT_TOKEN  Referência ao Key Vault (op-sa-token)
  OP_ALLOWED_VAULTS         Cofres que podem ser usados. Ex.: POC
  OP_ALLOWED_ITEMS          Itens com server, database, username e password. Ex.: sql-teste
  OP_MAX_LINHAS             Limite de linhas por resposta. Padrão: 1000

Proteção: o filtro de consulta abaixo é uma primeira barreira. A barreira real é o usuário do
banco ter apenas permissão de leitura.
"""

import asyncio
import json
import logging
import os
import re

import azure.functions as func
import pymssql
from onepassword.client import Client

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)

NOME_COFRE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
CAMPOS_CONEXAO = ["server", "database", "username", "password"]

# Só consultas de leitura. Qualquer palavra destas derruba a requisição.
PALAVRAS_PROIBIDAS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|MERGE|DROP|ALTER|CREATE|TRUNCATE|EXEC|EXECUTE|GRANT|REVOKE|"
    r"INTO|OPENROWSET|OPENQUERY|SHUTDOWN|BACKUP|RESTORE|DBCC)\b|xp_",
    re.IGNORECASE,
)

_client: Client | None = None


async def _get_client() -> Client:
    global _client
    if _client is None:
        _client = await Client.authenticate(
            auth=os.environ["OP_SERVICE_ACCOUNT_TOKEN"],
            integration_name="Power Automate SQL",
            integration_version="v1.0.0",
        )
    return _client


def _resposta(corpo: dict, status: int = 200) -> func.HttpResponse:
    return func.HttpResponse(
        json.dumps(corpo, ensure_ascii=False, default=str),
        status_code=status,
        mimetype="application/json",
        headers={"Cache-Control": "no-store"},
    )


def _validar_consulta(query: str) -> str | None:
    """Devolve o motivo da recusa, ou None se a consulta for aceita."""
    q = query.strip().rstrip(";").strip()
    if not q:
        return "Consulta vazia"
    if ";" in q:
        return "Uma consulta por vez (sem ';' no meio)"
    if "--" in q or "/*" in q:
        return "Comentários SQL não são permitidos"
    if not re.match(r"^SELECT\b", q, re.IGNORECASE):
        return "A consulta deve começar com SELECT"
    if PALAVRAS_PROIBIDAS.search(q):
        return "A consulta contém comando não permitido"
    return None


def _executar_sql(credenciais: dict, query: str, parametros: list, limite: int) -> dict:
    # pymssql não exige escape: usuário e senha são passados separadamente
    conn = pymssql.connect(
        server=credenciais["server"],
        user=credenciais["username"],
        password=credenciais["password"],
        database=credenciais["database"],
        login_timeout=15,
        timeout=30,
        as_dict=False,
    )
    try:
        cur = conn.cursor()
        cur.execute(query.strip().rstrip(";"), tuple(parametros) if parametros else None)
        colunas = [d[0] for d in cur.description] if cur.description else []
        linhas = cur.fetchmany(limite + 1)
        truncado = len(linhas) > limite
        linhas = [list(r) for r in linhas[:limite]]
        return {"colunas": colunas, "linhas": linhas, "total": len(linhas), "truncado": truncado}
    finally:
        conn.close()


@app.route(route="sql-consulta", methods=["POST"])
async def sql_consulta(req: func.HttpRequest) -> func.HttpResponse:
    global _client

    try:
        corpo = req.get_json() or {}
    except ValueError:
        return _resposta({"erro": "JSON inválido"}, 400)

    cofre = corpo.get("cofre")
    item = corpo.get("item")
    query = corpo.get("query")
    parametros = corpo.get("parametros") or []

    if not isinstance(cofre, str) or not NOME_COFRE.match(cofre):
        return _resposta({"erro": "Informe 'cofre' com letras, números, '.', '-' ou '_'"}, 400)
    if not isinstance(item, str) or not NOME_COFRE.match(item):
        return _resposta({"erro": "Informe 'item' com letras, números, '.', '-' ou '_'"}, 400)
    if not isinstance(query, str):
        return _resposta({"erro": "Informe 'query' como texto"}, 400)
    if not isinstance(parametros, list) or not all(isinstance(p, (str, int, float, bool)) or p is None for p in parametros):
        return _resposta({"erro": "'parametros' deve ser uma lista de valores simples"}, 400)

    permitidos = {x.strip() for x in os.environ.get("OP_ALLOWED_VAULTS", "").split(",") if x.strip()}
    itens_permitidos = {x.strip() for x in os.environ.get("OP_ALLOWED_ITEMS", "").split(",") if x.strip()}
    if not permitidos or not itens_permitidos:
        logging.error("Configuração ausente: OP_ALLOWED_VAULTS e/ou OP_ALLOWED_ITEMS")
        return _resposta({"erro": "Function não configurada"}, 500)
    if cofre not in permitidos:
        logging.warning("Cofre não permitido solicitado: %s", cofre)
        return _resposta({"erro": "Cofre não permitido"}, 403)
    if item not in itens_permitidos:
        logging.warning("Item não permitido solicitado: %s", item)
        return _resposta({"erro": "Item não permitido"}, 403)

    motivo = _validar_consulta(query)
    if motivo:
        logging.warning("Consulta recusada: %s", motivo)
        return _resposta({"erro": motivo}, 400)

    limite = int(os.environ.get("OP_MAX_LINHAS", "1000"))

    try:
        client = await _get_client()
        credenciais = {}
        for campo in CAMPOS_CONEXAO:
            credenciais[campo] = await client.secrets.resolve(f"op://{cofre}/{item}/{campo}")
    except Exception as e:
        logging.error("Falha ao ler %s/%s: %s: %s", cofre, item, type(e).__name__, str(e)[:300])
        _client = None
        return _resposta({"erro": "Não foi possível ler as credenciais no 1Password"}, 502)

    try:
        resultado = await asyncio.to_thread(_executar_sql, credenciais, query, parametros, limite)
    except pymssql.Error as e:
        # Mensagem do driver pode citar o usuário; registra só o código
        logging.error("Falha na consulta SQL: %s", e.args[0] if e.args else type(e).__name__)
        return _resposta({"erro": "Falha ao executar a consulta no banco"}, 502)

    logging.info("Consulta executada: cofre=%s linhas=%s", cofre, resultado["total"])
    return _resposta(resultado)


@app.route(route="health", methods=["GET"], auth_level=func.AuthLevel.ANONYMOUS)
def health(req: func.HttpRequest) -> func.HttpResponse:
    return _resposta({"status": "ok"})
