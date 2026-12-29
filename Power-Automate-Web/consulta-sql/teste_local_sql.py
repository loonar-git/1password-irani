"""
Teste LOCAL das credenciais SQL, sem publicar nada.

Lê o item do 1Password e, se pedido, tenta abrir a conexão com o banco e rodar SELECT 1.
Nenhum valor de segredo é impresso: só tamanhos e o resultado.

Uso (depois de definir OP_SERVICE_ACCOUNT_TOKEN na sessão; requer pip install pymssql):
  python teste_local_sql.py                 # só lê o 1Password
  python teste_local_sql.py --conectar      # também testa a conexão com o banco (SELECT 1)
"""

import argparse
import asyncio
import os
import sys

from onepassword.client import Client

VAULT = os.environ.get("OP_VAULT", "POC")
ITEM = os.environ.get("OP_SQL_ITEM", "sql-teste")
CAMPOS = ["server", "database", "username", "password"]


async def ler_campos():
    client = await Client.authenticate(
        auth=os.environ["OP_SERVICE_ACCOUNT_TOKEN"],
        integration_name="Teste SQL local",
        integration_version="v1.0.0",
    )
    valores = {}
    for campo in CAMPOS:
        ref = f"op://{VAULT}/{ITEM}/{campo}"
        try:
            valores[campo] = await client.secrets.resolve(ref)
            print(f"{campo}: ok ({len(valores[campo])} caracteres)")
        except Exception as e:
            print(f"{campo}: FALHA {type(e).__name__}: {str(e)[:150]}")
            return None
    return valores


def testar_conexao(v):
    """Abre a conexão e roda SELECT 1. Usa pymssql (sem ODBC)."""
    try:
        import pymssql
    except ImportError:
        print("pymssql não instalado: pip install pymssql")
        return 2
    try:
        conn = pymssql.connect(
            server=v["server"], user=v["username"], password=v["password"],
            database=v["database"], login_timeout=15, timeout=30,
        )
        conn.cursor().execute("SELECT 1")
        conn.close()
        print("conexão com o banco: OK (SELECT 1 executado)")
        return 0
    except pymssql.Error as e:
        print("conexão com o banco: FALHA", e.args[0] if e.args else type(e).__name__)
        return 3


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--conectar", action="store_true", help="também testa a conexão com o banco")
    args = ap.parse_args()

    if not os.environ.get("OP_SERVICE_ACCOUNT_TOKEN"):
        print("Defina OP_SERVICE_ACCOUNT_TOKEN na sessão antes de rodar.")
        return 1

    valores = asyncio.run(ler_campos())
    if valores is None:
        return 4
    if args.conectar:
        return testar_conexao(valores)
    return 0


if __name__ == "__main__":
    sys.exit(main())
