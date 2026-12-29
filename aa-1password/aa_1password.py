"""
Leitura de segredos do 1Password para robôs do Automation Anywhere (pacote "Python Script").

O robô abre este arquivo com "Python Script: Open" e chama as funções com
"Python Script: Execute function". O argumento de entrada deve ser uma variável do tipo
LISTA. O retorno é sempre texto (String).

Funções disponíveis
-------------------
ler_segredo(args)
    args = [referencia]
    referencia no formato op://<cofre>/<item>/<campo>, ex.: op://RPA-Prod/SAP-Usuario/password
    Retorna o valor do campo.

ler_item(args)
    args = [cofre, item, campos]
    campos separados por vírgula, ex.: "username,password". Vazio = "username,password".
    Retorna JSON: {"username": "...", "password": "..."}

testar_conexao(args)
    args = qualquer lista (pode ser vazia) ou nenhum argumento
    Retorna "OK" e o número de cofres visíveis. Não lê nenhum segredo.

listar_itens(args)
    args = [cofre]
    Retorna JSON: {"cofre": "...", "itens": ["titulo 1", "titulo 2"]}. Não lê segredos.

listar_campos(args)
    args = [cofre, item]
    Retorna JSON: {"cofre": "...", "item": "...", "campos": [{"campo": "username", "preenchido": true}]}.
    Diz só se cada campo tem valor. Nunca devolve os valores.

Token
-----
O AA não deixa passar credenciais do Credential Vault para o Python Script. Por isso o
token não vai na lista: o script busca o token no próprio Bot Runner, nesta ordem:
  1. Gerenciador de Credenciais do Windows do usuário que roda o robô
     (entrada gravada por configurar_token.py; nome padrão "1Password-AA",
     ou o valor da variável de ambiente OP_KEYRING_SERVICE);
  2. variável de ambiente OP_SERVICE_ACCOUNT_TOKEN.
Compatibilidade: se o 1º item da lista for vazio ou começar com "ops_", ele é tratado
como o campo de token (vazio = buscar no Bot Runner; "ops_..." = usar esse token, só em testes).

Erros
-----
Em caso de falha a função lança uma exceção com mensagem sem segredos. Trate com Try/Catch no robô.
"""

import asyncio
import json
import os
import re
import time

from onepassword.client import Client

try:
    import keyring
except ImportError:  # keyring é opcional: sem ele, só a variável de ambiente funciona
    keyring = None

INTEGRATION_NAME = "Automation Anywhere Bot"
INTEGRATION_VERSION = "v1.1.0"

KEYRING_SERVICE_PADRAO = "1Password-AA"
KEYRING_USUARIO = "service-account"

# Só letras, números, espaço, ponto, hífen e sublinhado nos nomes de cofre, item e campo
NOME_VALIDO = re.compile(r"^[A-Za-z0-9 ._-]{1,100}$")
REFERENCIA_VALIDA = re.compile(r"^op://[^/\s]+/[^/\s]+(/[^/\s]+)?/[^/\s]+$")
CAMPOS_PADRAO = ["username", "password"]
MAX_CAMPOS = 10
# Falhas transitórias do SDK ao ler itens grandes (ex.: campo com ~1 MB)
TENTATIVAS_LEITURA = 3
ESPERA_SEGUNDOS = 2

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


def nome_keyring():
    return os.environ.get("OP_KEYRING_SERVICE", "").strip() or KEYRING_SERVICE_PADRAO


def _token_do_keyring():
    if keyring is None:
        return ""
    try:
        return (keyring.get_password(nome_keyring(), KEYRING_USUARIO) or "").strip()
    except Exception:
        return ""


def _resolver_token(token):
    token = (token or "").strip()
    if not token:
        token = _token_do_keyring()
    if not token:
        token = os.environ.get("OP_SERVICE_ACCOUNT_TOKEN", "").strip()
    if not token:
        raise ErroOnePassword(
            f"Token da Service Account não encontrado no Bot Runner. Rode configurar_token.py "
            f"com o usuário Windows do robô (entrada '{nome_keyring()}' no Gerenciador de "
            "Credenciais) ou defina OP_SERVICE_ACCOUNT_TOKEN"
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


def _chamar(fabrica, acao):
    """Roda uma chamada ao SDK com nova tentativa em caso de falha transitória.

    fabrica: função sem argumentos que devolve a coroutine (cria uma nova a cada tentativa).
    """
    global _client
    ultimo = None
    for tentativa in range(TENTATIVAS_LEITURA):
        try:
            return _rodar(fabrica())
        except Exception as e:
            ultimo = e
            if tentativa < TENTATIVAS_LEITURA - 1:
                time.sleep(ESPERA_SEGUNDOS)
    _client = None  # força nova autenticação na próxima chamada
    raise ErroOnePassword(
        f"Falha ao {acao} após {TENTATIVAS_LEITURA} tentativas ({type(ultimo).__name__})"
    ) from None


def _rotulo_campo(campo):
    return (
        getattr(campo, "title", None)
        or getattr(campo, "label", None)
        or getattr(campo, "id", "(sem nome)")
    )


def _campo_preenchido(campo):
    valor = getattr(campo, "value", None)
    return valor is not None and str(valor) != ""


def _cofre_por_nome(token, nome_cofre):
    client = _obter_cliente(token)
    cofres = _chamar(lambda: client.vaults.list(), "listar cofres")
    cofre = next((v for v in cofres if v.title == nome_cofre), None)
    if cofre is None:
        raise ErroOnePassword(f"Cofre não encontrado: {nome_cofre}")
    return client, cofre


# ---------------------------------------------------------------------------
# Funções chamadas pelo Automation Anywhere
# ---------------------------------------------------------------------------

def _separar_token(args):
    """Aceita a lista com ou sem o token no início.

    ["op://..."]            -> token buscado no Bot Runner
    ["", "op://..."]        -> idem (formato antigo, 1º item vazio)
    ["ops_...", "op://..."] -> token informado (só para testes)
    """
    a = _como_lista(args)
    if a and (a[0].strip() == "" or a[0].strip().startswith("ops_")):
        return _resolver_token(a[0]), a[1:]
    return _resolver_token(""), a


def ler_segredo(args):
    token, a = _separar_token(args)
    if len(a) < 1:
        raise ErroOnePassword("Use a lista [referencia], ex.: [op://cofre/item/campo]")
    referencia = a[0].strip()
    if not REFERENCIA_VALIDA.match(referencia):
        raise ErroOnePassword("Referência inválida. Formato: op://cofre/item/campo")
    return _resolver(token, referencia)


def ler_item(args):
    token, a = _separar_token(args)
    if len(a) < 2:
        raise ErroOnePassword("Use a lista [cofre, item, campos]")
    cofre, item = a[0].strip(), a[1].strip()
    campos_txt = a[2].strip() if len(a) > 2 else ""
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
    token, _ = _separar_token(args)
    client = _obter_cliente(token)
    try:
        cofres = _rodar(client.vaults.list())
    except Exception as e:
        _client = None
        raise ErroOnePassword(f"Autenticou, mas falhou ao listar cofres ({type(e).__name__})") from None
    return f"OK - {len(cofres)} cofre(s) visível(is)"


def listar_itens(args):
    token, a = _separar_token(args)
    if len(a) < 1:
        raise ErroOnePassword("Use a lista [cofre], ex.: [POC]")
    nome_cofre = a[0].strip()
    if not NOME_VALIDO.match(nome_cofre):
        raise ErroOnePassword("Nome de cofre inválido")

    client, cofre = _cofre_por_nome(token, nome_cofre)
    itens = _chamar(lambda: client.items.list(cofre.id), "listar itens")
    return json.dumps(
        {"cofre": cofre.title, "itens": [i.title for i in itens]}, ensure_ascii=False
    )


def listar_campos(args):
    token, a = _separar_token(args)
    if len(a) < 2:
        raise ErroOnePassword("Use a lista [cofre, item], ex.: [POC, poc-credenciais]")
    nome_cofre, nome_item = a[0].strip(), a[1].strip()
    for nome, valor in (("cofre", nome_cofre), ("item", nome_item)):
        if not NOME_VALIDO.match(valor):
            raise ErroOnePassword(f"Nome de {nome} inválido")

    client, cofre = _cofre_por_nome(token, nome_cofre)
    itens = _chamar(lambda: client.items.list(cofre.id), "listar itens")
    resumo = next((i for i in itens if i.title == nome_item), None)
    if resumo is None:
        raise ErroOnePassword(f"Item não encontrado no cofre {nome_cofre}: {nome_item}")

    item = _chamar(lambda: client.items.get(cofre.id, resumo.id), "ler o item")
    campos = [
        {"campo": _rotulo_campo(c), "preenchido": _campo_preenchido(c)}
        for c in (item.fields or [])
    ]
    return json.dumps(
        {"cofre": cofre.title, "item": item.title, "campos": campos}, ensure_ascii=False
    )
