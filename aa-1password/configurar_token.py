"""
Grava o token da Service Account no Gerenciador de Credenciais do Windows e testa o acesso.

Rode UMA VEZ em cada Bot Runner, logado com o MESMO usuário Windows que executa o robô:
    python configurar_token.py            grava (ou troca) o token e testa
    python configurar_token.py --testar   só testa o token já gravado
    python configurar_token.py --remover  apaga o token do Bot Runner

O token não aparece na tela ao colar. O Windows protege a entrada com DPAPI:
só esse usuário, nessa máquina, consegue lê-la.
Para usar outro nome de entrada (ex.: Dev e Prod na mesma máquina), defina OP_KEYRING_SERVICE.
"""

import getpass
import sys

import keyring

import aa_1password as op


def gravar():
    token = getpass.getpass("Cole o token da Service Account (ops_...) e tecle Enter: ").strip()
    if not token.startswith("ops_"):
        sys.exit("Token inválido: o token de Service Account começa com 'ops_'. Nada foi gravado.")
    try:
        keyring.set_password(op.nome_keyring(), op.KEYRING_USUARIO, token)
    except Exception as e:
        sys.exit(f"Falha ao gravar no Gerenciador de Credenciais ({type(e).__name__}).")
    if keyring.get_password(op.nome_keyring(), op.KEYRING_USUARIO) != token:
        sys.exit("O token gravado não confere com o digitado. Tente de novo.")
    print(f"Token gravado na entrada '{op.nome_keyring()}' do usuário {getpass.getuser()}.")


def testar():
    try:
        print("Teste:", op.testar_conexao([""]))
    except op.ErroOnePassword as e:
        sys.exit(f"Teste falhou: {e}")


def remover():
    try:
        keyring.delete_password(op.nome_keyring(), op.KEYRING_USUARIO)
        print(f"Entrada '{op.nome_keyring()}' removida.")
    except keyring.errors.PasswordDeleteError:
        print(f"Entrada '{op.nome_keyring()}' não existe.")


if __name__ == "__main__":
    opcao = sys.argv[1] if len(sys.argv) > 1 else ""
    if opcao == "--remover":
        remover()
    elif opcao == "--testar":
        testar()
    else:
        gravar()
        testar()
