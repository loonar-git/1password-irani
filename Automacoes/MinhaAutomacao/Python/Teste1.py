import os
import sys

def obrigatoria(nome: str) -> str:
    valor = os.environ.get(nome)
    if not valor:
        sys.exit(f"{nome} não definido")
    return valor

usuario = obrigatoria("POC_USUARIO")
senha = obrigatoria("POC_SENHA")
token = obrigatoria("ERP_API_TOKEN")

# use as credenciais aqui; nunca grave os valores em log
print(f"Credenciais carregadas: usuário: {usuario} senha:{senha} token:{token}")