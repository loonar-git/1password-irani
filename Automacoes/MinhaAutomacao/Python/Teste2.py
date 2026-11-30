import asyncio
import os
from onepassword.client import Client

async def main():
    client = await Client.authenticate(
        auth=os.environ["OP_SERVICE_ACCOUNT_TOKEN"],
        integration_name="Automacao POC Irani",
        integration_version="v1.0.0",
    )
    usuario = await client.secrets.resolve("op://POC/poc-credenciais/username")
    senha = await client.secrets.resolve("op://POC/poc-credenciais/password")
    token = await client.secrets.resolve("op://POC/poc-token-api/credential")
    # use as credenciais aqui

    print(f"Credenciais carregadas: usuário: {usuario} senha:{senha} token:{token}")

asyncio.run(main())