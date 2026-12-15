"""
Leitura de segredos do 1Password para robôs do Automation Anywhere (pacote "Python Script").

O robô abre este arquivo com "Python Script: Open" e chama as funções com
"Python Script: Execute function". O argumento de entrada deve ser uma variável do tipo
LISTA. O retorno é sempre texto (String).

Funções disponíveis
-------------------
ler_segredo(args)
    args = [token, referencia]
    referencia no formato op://<cofre>/<item>/<campo>, ex.: op://RPA-Prod/SAP-Usuario/password
    Retorna o valor do campo.

ler_item(args)
    args = [token, cofre, item, campos]
    campos separados por vírgula, ex.: "username,password". Vazio = "username,password".
    Retorna JSON: {"username": "...", "password": "..."}

testar_conexao(args)
    args = [token]
    Retorna "OK" e o número de cofres visíveis. Não lê nenhum segredo.

Token
-----
Passe o token da Service Account como 1º item da lista (vindo do Credential Vault do AA).
Se ele vier vazio, o script usa a variável de ambiente OP_SERVICE_ACCOUNT_TOKEN do Bot Runner.

Erros
-----
Em caso de falha a função lança uma exceção com mensagem sem segredos. Trate com Try/Catch no robô.
"""

import asyncio
import json
import os
import re

from onepassword.client import Client

INTEGRATION_NAME = "Automation Anywhere Bot"
INTEGRATION_VERSION = "v1.0.0"

# Só letras, números, espaço, ponto, hífen e sublinhado nos nomes de cofre, item e campo
NOME_VALIDO = re.compile(r"^[A-Za-z0-9 ._-]{1,100}$")
REFERENCIA_VALIDA = re.compile(r"^op://[^/\s]+/[^/\s]+(/[^/\s]+)?/[^/\s]+$")
CAMPOS_PADRAO = ["username", "password"]
MAX_CAMPOS = 10

# Um único event loop e um único cliente por sessão do "Python Script: Open".
# Assim o robô autentica uma vez e reaproveita a sessão nas chamadas seguintes,
# o que reduz o consumo do limite de requisições da Service Account.
_loop = asyncio.new_event_loop()
_client = None
_token_em_uso = None


class ErroOnePassword(Exception):
    """Erro com mensagem segura para aparecer no log do robô."""


def _rodar(coro):
    return _loop.run_until_complete(coro)


def _como_lista(args):
    if args is None:
        return []
    if isinstance(args, (list, tuple)):
        return [("" if a is None else str(a)) for a in args]
    # O AA pode mandar uma String única quando a variável não é lista
    return [str(args)]


def _resolver_token(token):
    token = (token or "").strip()
    if not token:
        token = os.environ.get("OP_SERVICE_ACCOUNT_TOKEN", "").strip()
    if not token:
        raise ErroOnePassword(
            "Token da Service Account ausente: passe-o como 1º item da lista "
            "ou defina OP_SERVICE_ACCOUNT_TOKEN no Bot Runner"
        )
    if not token.startswith("ops_"):
        raise ErroOnePassword("Token inválido: o token de Service Account começa com 'ops_'")
    return token


def _obter_cliente(token):
    global _client, _token_em_uso
    if _client is None or _token_em_uso != token:
        try:
            _client = _rodar(
                Client.authenticate(
                    auth=token,
                    integration_name=INTEGRATION_NAME,
                    integration_version=INTEGRATION_VERSION,
                )
            )
        except Exception as e:
            _client = None
            raise ErroOnePassword(f"Falha ao autenticar no 1Password ({type(e).__name__})") from None
        _token_em_uso = token
    return _client


def _resolver(token, referencia):
    global _client
    client = _obter_cliente(token)
    try:
        return _rodar(client.secrets.resolve(referencia))
    except Exception as e:
        # Não repassa a mensagem original: ela pode conter dados do 1Password.
        _client = None  # força nova autenticação na próxima chamada (ex.: token trocado)
        raise ErroOnePassword(
            f"Não foi possível ler {referencia} ({type(e).__name__}). "
            "Confira cofre, item, campo e a permissão da Service Account"
        ) from None


# ---------------------------------------------------------------------------
# Funções chamadas pelo Automation Anywhere
# ---------------------------------------------------------------------------

def ler_segredo(args):
    a = _como_lista(args)
    if len(a) < 2:
        raise ErroOnePassword("Use a lista [token, referencia]")
    token = _resolver_token(a[0])
    referencia = a[1].strip()
    if not REFERENCIA_VALIDA.match(referencia):
        raise ErroOnePassword("Referência inválida. Formato: op://cofre/item/campo")
    return _resolver(token, referencia)


def ler_item(args):
    a = _como_lista(args)
    if len(a) < 3:
        raise ErroOnePassword("Use a lista [token, cofre, item, campos]")
    token = _resolver_token(a[0])
    cofre, item = a[1].strip(), a[2].strip()
    campos_txt = a[3].strip() if len(a) > 3 else ""
    campos = [c.strip() for c in campos_txt.split(",") if c.strip()] or CAMPOS_PADRAO

    for nome, valor in (("cofre", cofre), ("item", item)):
        if not NOME_VALIDO.match(valor):
            raise ErroOnePassword(f"Nome de {nome} inválido")
    if len(campos) > MAX_CAMPOS or not all(NOME_VALIDO.match(c) for c in campos):
        raise ErroOnePassword(f"Campos inválidos (máximo {MAX_CAMPOS}, separados por vírgula)")

    resultado = {c: _resolver(token, f"op://{cofre}/{item}/{c}") for c in campos}
    return json.dumps(resultado, ensure_ascii=False)


def testar_conexao(args):
    global _client
    a = _como_lista(args)
    token = _resolver_token(a[0] if a else "")
    client = _obter_cliente(token)
    try:
        cofres = _rodar(client.vaults.list())
    except Exception as e:
        _client = None
        raise ErroOnePassword(f"Autenticou, mas falhou ao listar cofres ({type(e).__name__})") from None
    return f"OK - {len(cofres)} cofre(s) visível(is)"
