import asyncio
import os
import sys

from onepassword.client import Client


# Falhas transitórias do SDK ao ler itens grandes (ex.: campo com ~1 MB)
TENTATIVAS = 3
ESPERA_SEGUNDOS = 2


def rotulo(campo) -> str:
    """Nome do campo. Usa title e, se não existir, label ou id."""
    return (
        getattr(campo, "title", None)
        or getattr(campo, "label", None)
        or getattr(campo, "id", "(sem nome)")
    )


def preenchido(campo) -> bool:
    """Diz só se o campo tem valor. Nunca imprime o valor."""
    valor = getattr(campo, "value", None)
    return valor is not None and str(valor) != ""


async def main() -> None:
    if len(sys.argv) < 2:
        print('Uso: python listar_itens.py "Nome do Cofre" ["Nome do Item"]')
        sys.exit(2)

    token = os.environ.get("OP_SERVICE_ACCOUNT_TOKEN")
    if not token:
        sys.exit("OP_SERVICE_ACCOUNT_TOKEN não definido")

    nome_cofre = sys.argv[1]
    nome_item = sys.argv[2] if len(sys.argv) > 2 else None

    client = await Client.authenticate(
        auth=token,
        integration_name="Listar itens POC",
        integration_version="v1.0.0",
    )

    cofres = await client.vaults.list()
    cofre = next((v for v in cofres if v.title == nome_cofre), None)
    if cofre is None:
        sys.exit(f"Cofre não encontrado: {nome_cofre}")

    itens = await client.items.list(cofre.id)
    if nome_item:
        itens = [i for i in itens if i.title == nome_item]
        if not itens:
            sys.exit(f"Item não encontrado no cofre {nome_cofre}: {nome_item}")

    print(f"Cofre: {cofre.title} ({len(itens)} item(ns))")

    for resumo in itens:
        print(f"\nItem: {resumo.title}")
        item = None
        for tentativa in range(1, TENTATIVAS + 1):
            try:
                item = await client.items.get(cofre.id, resumo.id)
                break
            except Exception as erro:
                if tentativa == TENTATIVAS:
                    print(f"  erro ao ler o item após {TENTATIVAS} tentativas: {erro}")
                else:
                    await asyncio.sleep(ESPERA_SEGUNDOS)
        if item is None:
            continue
        for campo in item.fields or []:
            status = "preenchido" if preenchido(campo) else "vazio"
            print(f"  - {rotulo(campo)}: {status}")


if __name__ == "__main__":
    asyncio.run(main())
