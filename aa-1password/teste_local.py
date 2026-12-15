"""Teste local do aa_1password.py, sem mostrar segredos.

Uso (depois de rodar configurar_token.py com o mesmo usuário Windows):
    python teste_local.py op://Cofre/Item/campo
Simula o AA: as listas não levam token; o script busca o token no Bot Runner.
"""
import json
import sys

import aa_1password as m

if len(sys.argv) < 2:
    sys.exit("Informe a referência: python teste_local.py op://Cofre/Item/campo")
ref = sys.argv[1]
partes = ref[5:].split("/")

print("testar_conexao:", m.testar_conexao(None))
valor = m.ler_segredo([ref])
print(f"ler_segredo: OK ({len(valor)} caracteres)")
dados = json.loads(m.ler_item([partes[0], partes[1], "username,password"]))
print("ler_item:", {k: f"{len(v)} caracteres" for k, v in dados.items()})
