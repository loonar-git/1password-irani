# Consulta SQL pelo Power Automate com credenciais do 1Password

Passo a passo para reproduzir a integração entre o **Power Automate (web)**, uma **Azure Function**, o **1Password** e um **banco SQL**. Todos os valores abaixo são de teste. Nenhum segredo deve ser escrito neste guia, no chat ou em arquivos do projeto.

**Versão:** 2026-12-29 · **Status:** testado de ponta a ponta.

---

## 1. Visão geral

```
Power Automate (web)
   |  1. Get secret (Key Vault)  -> chave da Function
   |  2. HTTP POST /api/sql-consulta  (cofre, item, query)
   v
Azure Function (fn-op-sql-loonar-eus2, Python 3.12)
   |  3. Lê server/database/username/password do item no 1Password (SDK + Service Account)
   |  4. Executa a consulta com pymssql
   v
Banco Azure SQL (bancoteste)  ->  linhas  ->  resposta JSON ao fluxo
```

**Quem guarda o quê**
| Segredo | Onde fica | Quem lê |
|---|---|---|
| Token da Service Account do 1Password | Key Vault `kv-op-loonar`, segredo `op-sa-token` | Function (referência ao Key Vault) |
| Chave da Function | Key Vault `kv-op-loonar`, segredo `fn-sql-key` | Power Automate (ação Get secret) |
| Usuário e senha do banco | Item `sql-teste` no cofre `POC` do 1Password | Function, em tempo de execução |
| Senha de admin do banco | Key Vault, segredo `sql-teste-admin` | Só o administrador (manutenção) |

O fluxo **nunca** recebe usuário nem senha do banco.

---

## 2. Pré-requisitos

| Item | Detalhe |
|---|---|
| Assinatura Azure | Uma assinatura com permissão de Contributor e a região East US 2 disponível |
| Permissão | Contributor na assinatura e **Key Vault Secrets Officer** no `kv-op-loonar` |
| Conta 1Password | Cofre `POC` e uma **Service Account** com leitura no `POC` |
| Ferramentas | Azure CLI, Azure Functions Core Tools v4, Python 3.12, Git Bash ou PowerShell |
| Power Automate | Licença que inclua os conectores **HTTP** e **Azure Key Vault** (Premium) |

**Cota de Function:** a assinatura tinha cota zero de Consumo (Y1) em todas as regiões testadas. Por isso a Function usa **Flex Consumption** em **East US 2**. Antes de começar, confirme a cota no portal (**Cotas -> App Service / Functions**).

---

## 3. Preparar o 1Password

1. Crie ou confirme o cofre **POC**.
2. Crie um item chamado **`sql-teste`** com quatro campos com **estes nomes exatos**:

| Campo | Valor (exemplo) |
|---|---|
| `server` | `sqlsrv-op-teste-loonar.database.windows.net` |
| `database` | `bancoteste` |
| `username` | `leitor_teste` |
| `password` | senha do usuário `leitor_teste` |

> **Armadilha:** o campo chamado `servidor` (nome diferente) faz a leitura falhar com `the specified field cannot be found within the item`. Use `server`.

3. Em **Developer -> Service Accounts**, crie ou use uma conta com **leitura** no `POC`. Gere o token (`ops_…`). **Não** cole o token no chat.

---

## 4. Criar o banco de teste

```powershell
# Variáveis de exemplo (ajuste os nomes se já existirem)
$RG = "rg-op-func"
$SRV = "sqlsrv-op-teste-loonar"   # nome único no Azure
$DB = "bancoteste"
```

**4.1 Senhas no Key Vault (sem exibir na tela).** Gere duas senhas fortes e grave-as como segredos `sql-teste-admin` e `sql-teste-leitor`. Use um arquivo temporário para não aparecer no histórico.

**4.2 Servidor e banco:**
```powershell
az sql server create -g $RG -n $SRV -l brazilsouth -u adminteste -p "<valor de sql-teste-admin>"
az sql db create -g $RG -s $SRV -n $DB --service-objective Basic --backup-storage-redundancy Local --zone-redundant false --yes
```

**4.3 Firewall:**
```powershell
az sql server firewall-rule create -g $RG -s $SRV -n AllowAzure --start-ip-address 0.0.0.0 --end-ip-address 0.0.0.0
az sql server firewall-rule create -g $RG -s $SRV -n MeuIP --start-ip-address <SEU_IP> --end-ip-address <SEU_IP>
```
`AllowAzure` deixa a Function acessar o banco. `MeuIP` serve para o seu teste local. Se o seu IP mudar, recrie a regra.

**4.4 Tabela, dados e usuário somente leitura.** No **Editor de consultas** do portal, conectado como admin:
```sql
CREATE TABLE dbo.pedidos (id INT PRIMARY KEY, cliente NVARCHAR(100), data DATE);
INSERT INTO dbo.pedidos VALUES (1, 'Acme', '2026-12-10'), (2, 'Globex', '2026-12-20');

CREATE USER leitor_teste WITH PASSWORD = '<valor de sql-teste-leitor>';
ALTER ROLE db_datareader ADD MEMBER leitor_teste;
```
Não crie o usuário com permissão de escrita. Essa é a proteção principal do projeto.

**4.5 Validar:** conecte como `leitor_teste`, rode `SELECT` e confirme que `DELETE` é bloqueado.

---

## 5. Preparar o Key Vault

Cadastre o token da Service Account como segredo **`op-sa-token`** no `kv-op-loonar`, pelo portal (**Segredos -> Gerar/Importar**). Não passe o token pelo terminal nem pelo chat.

Dê à sua conta o papel **Key Vault Secrets Officer** no cofre, se ainda não tiver.

---

## 6. Criar storage e Function

**Ordem importante:** o storage precisa existir **antes** da Function. Se a Function for criada primeiro, o plano Flex guarda uma configuração de deploy que não funciona depois, e o publish falha com `Server failed to authenticate the request`.

```powershell
$RG = "rg-op-func"
$STG = "stopfunsqleus2"
$FN = "fn-op-sql-loonar-eus2"

# 1. Storage (confirme que o comando terminou sem erro)
az storage account create -g $RG -n $STG -l eastus2 --sku Standard_LRS --kind StorageV2 --allow-shared-key-access true

# 2. Function Flex Consumption
az functionapp create -g $RG -n $FN -s $STG --flexconsumption-location eastus2 --runtime python --runtime-version 3.12 --instance-memory 2048
```

> **Armadilha:** comandos com `grep` ou `tail` podem esconder erros. Rode o `storage account create` sem filtro e confira o resultado.

---

## 7. Identidade, acesso ao cofre e variáveis

**7.1 Identidade gerenciada e papel no cofre:**
```powershell
az functionapp identity assign -g $RG -n $FN
$P = az functionapp identity show -g $RG -n $FN --query principalId -o tsv
$KV = az keyvault show --name kv-op-loonar --query id -o tsv
az role assignment create --assignee-object-id $P --assignee-principal-type ServicePrincipal --role "Key Vault Secrets User" --scope $KV
```

**7.2 Variáveis da Function:**
```powershell
az functionapp config appsettings set -g $RG -n $FN --settings "OP_SERVICE_ACCOUNT_TOKEN=@Microsoft.KeyVault(VaultName=kv-op-loonar;SecretName=op-sa-token)" OP_ALLOWED_VAULTS=POC OP_ALLOWED_ITEMS=sql-teste
```

| Variável | Função |
|---|---|
| `OP_SERVICE_ACCOUNT_TOKEN` | Referência ao Key Vault. A Function lê o token sem ele aparecer no código |
| `OP_ALLOWED_VAULTS` | Cofres que a Function aceita. Qualquer outro retorna 403 |
| `OP_ALLOWED_ITEMS` | Itens que a Function aceita. Qualquer outro retorna 403 |
| `OP_MAX_LINHAS` | Opcional. Limite de linhas por resposta (padrão 1000) |

Confirme que a referência está resolvida: no portal, **Configurações -> Variáveis de ambiente** deve mostrar o ícone verde.

---

## 8. Publicar o código

No diretório do projeto (`C:\dev\Power-Automate-Web\consulta-sql`):
```powershell
func azure functionapp publish fn-op-sql-loonar-eus2 --python --build remote
```
Ao final, a saída deve listar `health` e `sql_consulta`.

O código tem três arquivos principais:
- `function_app.py`: as rotas `sql-consulta` (POST) e `health` (GET).
- `requirements.txt`: `azure-functions`, `onepassword-sdk`, `pymssql`.
- `host.json`: configuração do host.

---

## 9. Gerar a chave e guardar no Key Vault

```powershell
az functionapp function keys set -g $RG -n $FN --function-name sql_consulta --key-name power-automate
```
Depois, copie o valor **sem exibi-lo** para o segredo `fn-sql-key`:
```powershell
$k = az functionapp function keys list -g $RG -n $FN --function-name sql_consulta --query '"power-automate"' -o tsv
az keyvault secret set --vault-name kv-op-loonar --name fn-sql-key --value $k
Remove-Variable k
```
Aguarde cerca de um minuto antes do primeiro teste.

---

## 10. Testes da Function

Use a chave lida do Key Vault. Não cole a chave em documentos.

| # | Chamada | Esperado |
|---|---|---|
| 1 | `GET /api/health` | 200 |
| 2 | `POST /api/sql-consulta` **sem** chave | 401 |
| 3 | `"item": "outro"` ou `"cofre": "outro"` | 403 |
| 4 | `"query": "DELETE FROM dbo.pedidos"` | 400 |
| 5 | `"query": "SELECT id, cliente FROM dbo.pedidos ORDER BY id"` | 200 com 2 linhas |

Corpo do teste 5:
```json
{ "cofre": "POC", "item": "sql-teste", "query": "SELECT id, cliente FROM dbo.pedidos ORDER BY id" }
```
Resposta esperada:
```json
{ "colunas": ["id", "cliente"], "linhas": [[1, "Acme"], [2, "Globex"]], "total": 2, "truncado": false }
```

Resultado do último teste: os cinco cenários passaram.

---

## 11. Montar o fluxo no Power Automate (web)

Crie um **fluxo de nuvem instantâneo** ou **manual**: `Manually trigger a flow`.

1. **Get secret** (conector Azure Key Vault)
   - Conexão com a conta do tenant atual, cofre `kv-op-loonar`.
   - Nome do segredo: `fn-sql-key`.
   - Se a lista de segredos aparecer vazia, use **Enter custom value**.

2. **HTTP**
   - Método: `POST`
   - URI: `https://fn-op-sql-loonar-eus2.azurewebsites.net/api/sql-consulta`
   - Headers:
     - `Content-Type`: `application/json`
     - `x-functions-key`: `outputs('Get_secret')?['value']`
   - Corpo: o JSON do teste 5.
   - Ative **Secure inputs** e **Secure outputs** nas configurações da ação.

3. **Parse JSON**
   - Content: `body('HTTP')`
   - Schema:
```json
{
  "type": "object",
  "properties": {
    "colunas": { "type": "array", "items": { "type": "string" } },
    "linhas": { "type": "array", "items": { "type": "array" } },
    "total": { "type": "integer" },
    "truncado": { "type": "boolean" }
  }
}
```

4. **Compose** (ou outra ação)
   - Expressão: `body('Parse_JSON')?['linhas']`
   - Resultado esperado: `[[1,"Acme"],[2,"Globex"]]`

**Expressões no editor:** no campo **fx**, escreva a expressão sem `@{ }`.

---


## 12. Segurança

- **Banco:** usuário somente leitura, só nas tabelas necessárias. A proteção principal está aqui.
- **Filtro de consulta:** aceita só `SELECT`, uma instrução, sem comentários e sem palavras de escrita. É uma primeira barreira, não substitui o usuário somente leitura.
- **Chave da Function:** guardada no Key Vault. Quem tiver a chave pode executar consultas permitidas. Troque a chave se ela vazar: `az functionapp function keys set … --key-name power-automate`.
- **Logs:** a Function registra o cofre, o item e a mensagem de erro, mas nunca os valores dos campos. Não use dados pessoais em consultas de teste.
- **Rede:** o plano Flex em East US 2 acessa o banco pela internet, com TLS e firewall. Para banco interno, é preciso VNet.

---

## 13. Limpeza após os testes

Quando o teste acabar, remova os recursos que não serão mais usados:
```powershell
az functionapp delete -g rg-op-func -n fn-op-sql-loonar-eus2
az storage account delete -g rg-op-func -n stopfunsqleus2 --yes
az sql db delete -g rg-op-func -s sqlsrv-op-teste-loonar -n bancoteste --yes
az sql server delete -g rg-op-func -n sqlsrv-op-teste-loonar --yes
```
Remova também os segredos `sql-teste-admin`, `sql-teste-leitor` e `fn-sql-key` do Key Vault, e o item `sql-teste` do 1Password, se não forem mais usados.


---

---

## Anexo A. Código da Function

Os arquivos desta pasta já são o código final. Para publicar, use a seção 8 a partir desta pasta.

### A.1 function_app.py

Arquivo: `function_app.py`

```python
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
```

### A.2 requirements.txt

Arquivo: `requirements.txt`

```text
azure-functions
onepassword-sdk
pymssql
```

### A.3 host.json

Arquivo: `host.json`

```json
{
  "version": "2.0",
  "extensionBundle": {
    "id": "Microsoft.Azure.Functions.ExtensionBundle",
    "version": "[4.*, 5.0.0)"
  }
}
```

### A.4 teste_local_sql.py (teste local, opcional)

Arquivo: `teste_local_sql.py`

```python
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
```
