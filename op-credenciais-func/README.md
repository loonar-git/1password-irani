# Guia: Power Automate (web) obtendo credenciais do 1Password via Azure Function

**Resumo:** o fluxo do Power Automate chama uma Azure Function. A Function lê a credencial no
1Password (SDK + Service Account) e devolve o valor ao fluxo. O fluxo usa a credencial para chamar
qualquer API. O exemplo deste guia é uma consulta ao Jira.

```
┌────────────────┐  1. POST /api/credenciais   ┌────────────────┐  2. SDK  ┌────────────┐
│ Power Automate │ ──────────────────────────▶ │ Azure Function │ ───────▶ │ 1Password  │
│   (fluxo web)  │ ◀────────────────────────── │    (Python)    │ ◀─────── │ (cofre)    │
└───────┬────────┘   {"username","password"}   └───────┬────────┘          └────────────┘
        │ 3. GET com Basic Auth                        │ lê o token da Service Account
        ▼                                              ▼
┌────────────────┐                             ┌────────────────┐
│ API de destino │                             │ Azure Key Vault│
│ (ex.: Jira)    │                             └────────────────┘
└────────────────┘
```

## Fases
| Fase | O que entrega | Onde |
|---|---|---|
| 0 | Pré-requisitos e licenças | — |
| 1 | Cofre, item e Service Account | 1Password.com |
| 2 | Código da Function | esta pasta |
| 3 | Teste local | seu computador |
| 4 | Function publicada e protegida | Azure |
| 5 | Fluxo usando a credencial | Power Automate |
| 6 | Validação de ponta a ponta | Power Automate + Azure |
| 7 | Operação: rotação, logs e problemas | Azure + 1Password |

---

## Fase 0 — Pré-requisitos

| Item | Por quê |
|---|---|
| 1Password **Teams ou Business** | Service Accounts não existem nos planos Individual e Families |
| Assinatura **Azure** | Hospedar a Function e o Key Vault |
| Licença **Power Automate Premium** (ou Process) | As ações **HTTP** e **Azure Key Vault** são Premium |
| Python **3.12** | Linguagem da Function. **Não use 3.11**: a imagem do Azure tem glibc 2.31 e o SDK do 1Password exige 2.32+ |
| **Azure CLI** e **Azure Functions Core Tools v4** | Criar recursos e publicar |
| **Azurite** (opcional) | Simular o storage no teste local |

Instalação no Windows (um comando por vez):
```powershell
winget install Python.Python.3.12
winget install Microsoft.AzureCLI
winget install Microsoft.Azure.FunctionsCoreTools
```

---

## Fase 1 — Preparar o 1Password

### 1.1 Cofre
Este guia usa o cofre **`POC`**. Mantenha nele apenas as credenciais de que os fluxos precisam.

### 1.2 Item de exemplo (Jira): `op://POC/poc-atlassian`
O item **`poc-atlassian`** já existe no cofre `POC`, com os campos `username` e `password`.
As referências usadas pela Function são:

| Campo | Referência | Conteúdo |
|---|---|---|
| `username` | `op://POC/poc-atlassian/username` | E-mail da conta de serviço do Jira |
| `password` | `op://POC/poc-atlassian/password` | **Token de API** do Jira |

> **Atenção:** a API REST do Jira Cloud não aceita a senha de login da conta na autenticação Básica.
> Ela exige um **token de API**. Se `password` guarda a senha de login (usada no fluxo do
> Power Automate Desktop), escolha uma das opções:
> - **Recomendado:** adicione ao item um campo novo, por exemplo `token`, com o token de API.
>   No fluxo, peça `"campos": ["username", "token"]` e use `?['token']` na autenticação.
> - Ou troque o conteúdo de `password` pelo token. Isso quebra o login por senha do fluxo Desktop.
>
> Gere o token em id.atlassian.com > Segurança > Tokens de API, logado com a conta de serviço.

Confira o nome exato de cada campo: botão direito no campo > **Copy Secret Reference**.

**Regra de nomes:** use só letras, números, `.`, `-` e `_` no nome do item e dos campos. A Function
recusa espaços.

### 1.3 Service Account
Se você já tem uma Service Account com **leitura** no cofre `POC` (a usada nos testes com o
Power Automate Desktop), pode reaproveitar o token dela. Para separar acessos e auditoria, o ideal é
criar uma só para a Function:

1. Em 1Password.com: **Developer > Directory > Service Account** (o nome do menu pode variar).
2. Nome: `power-automate`.
3. Acesso: **somente leitura** no cofre `POC`. Nada mais.
   - As permissões não mudam depois de criadas. Para alterar, crie outra Service Account.
4. Copie o token `ops_...`. Ele aparece **uma única vez**. Guarde-o como item no 1Password até a Fase 4.

---

## Fase 2 — Entender o código

| Arquivo | Função |
|---|---|
| `function_app.py` | Endpoints `POST /api/credenciais` (exige chave) e `GET /api/health` (aberto) |
| `requirements.txt` | `azure-functions` e `onepassword-sdk` |
| `host.json` | Configuração do runtime |
| `local.settings.example.json` | Modelo de configuração local |

### Contrato da API
```
POST /api/credenciais
x-functions-key: <chave da função>
Content-Type: application/json

{ "item": "poc-atlassian", "campos": ["username", "password"] }
```
Resposta 200:
```json
{ "username": "conta-servico@empresa.com.br", "password": "ATATT..." }
```
Sem `campos`, a Function lê `username` e `password`.

### Configurações da Function
| Nome | Exemplo | Para que serve |
|---|---|---|
| `OP_SERVICE_ACCOUNT_TOKEN` | referência ao Key Vault | Autentica no 1Password |
| `OP_VAULT` | `POC` | Cofre fixo. O fluxo não escolhe o cofre |
| `OP_ALLOWED_ITEMS` | `poc-atlassian,erp-api` | Lista de itens liberados. Outros recebem 403 |

### Respostas de erro
| Código | Significado |
|---|---|
| 400 | Corpo inválido ou nome fora do padrão |
| 401 | Chave da função ausente ou errada (gerado pelo Azure) |
| 403 | Item fora de `OP_ALLOWED_ITEMS` |
| 500 | Configuração ausente na Function |
| 502 | Item ou campo não existe, ou o token da Service Account é inválido |

---

## Fase 3 — Testar localmente

```powershell
cd C:\Users\mauri\1Password\op-credenciais-func
```
```powershell
py -3.12 -m venv .venv
```
```powershell
.\.venv\Scripts\Activate.ps1
```
```powershell
pip install -r requirements.txt
```
```powershell
Copy-Item local.settings.example.json local.settings.json
```

Carregue o token **só na sessão do terminal** (fica oculto ao digitar e não vai para arquivo):
```powershell
$env:OP_SERVICE_ACCOUNT_TOKEN = [System.Net.NetworkCredential]::new('', (Read-Host 'Token da Service Account' -AsSecureString)).Password
```
```powershell
func start
```

Em outro terminal (localmente a chave não é exigida):
```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:7071/api/credenciais -ContentType 'application/json' -Body '{"item":"poc-atlassian","campos":["username"]}'
```
Peça só o `username` no teste, para não exibir o token na tela.

Teste o bloqueio (deve dar 403):
```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:7071/api/credenciais -ContentType 'application/json' -Body '{"item":"outro-item"}'
```

Ao terminar:
```powershell
Remove-Item Env:OP_SERVICE_ACCOUNT_TOKEN
```

---

## Fase 4 — Publicar no Azure

Troque os nomes se necessário. Nomes de storage, Function e Key Vault precisam ser únicos no Azure.

### 4.1 Login e recursos
```powershell
az login
```
```powershell
az group create --name rg-op-func --location brazilsouth
```
```powershell
az storage account create --name stopfunccredenciais --resource-group rg-op-func --sku Standard_LRS
```
```powershell
az functionapp create --name fn-op-credenciais --resource-group rg-op-func --storage-account stopfunccredenciais --consumption-plan-location brazilsouth --os-type Linux --runtime python --runtime-version 3.12 --functions-version 4
```
```powershell
az keyvault create --name kv-op-credenciais --resource-group rg-op-func --enable-rbac-authorization true
```

### 4.2 Guardar o token da Service Account no Key Vault
1. Dê a você mesmo o papel **Key Vault Secrets Officer** no cofre (Portal > Key Vault > Controle de acesso (IAM)).
2. Portal > Key Vault > **Segredos > Gerar/Importar**. Nome: `op-sa-token`. Valor: o token `ops_...`.

Use o Portal, não o terminal: assim o token não fica no histórico de comandos.

### 4.3 Dar à Function acesso ao Key Vault (identidade gerenciada)
```powershell
$principalId = az functionapp identity assign --name fn-op-credenciais --resource-group rg-op-func --query principalId -o tsv
```
```powershell
$kvId = az keyvault show --name kv-op-credenciais --query id -o tsv
```
```powershell
az role assignment create --assignee $principalId --role "Key Vault Secrets User" --scope $kvId
```

### 4.4 Configurar a Function
O token entra como **referência** ao Key Vault, não como valor:
```powershell
az --% functionapp config appsettings set --name fn-op-credenciais --resource-group rg-op-func --settings "OP_SERVICE_ACCOUNT_TOKEN=@Microsoft.KeyVault(VaultName=kv-op-credenciais;SecretName=op-sa-token)" OP_VAULT=POC OP_ALLOWED_ITEMS=poc-atlassian
```
O `--%` é necessário no PowerShell: sem ele, os parênteses e o `;` da referência ao Key Vault quebram
o comando (erro "OP_VAULT foi inesperado neste momento").

### 4.5 Publicar o código
```powershell
func azure functionapp publish fn-op-credenciais --python --build remote
```

### 4.6 Conferir
1. Portal > Function App > **Configurações > Variáveis de ambiente**: `OP_SERVICE_ACCOUNT_TOKEN` com **ícone verde**
   (referência ao Key Vault resolvida).
2. Abra `https://fn-op-credenciais.azurewebsites.net/api/health`. Deve responder `{"status": "ok"}`.

### 4.7 Chave da função para o Power Automate
1. Portal > Function App > Funções > `credenciais` > **Chaves de função** > **Nova chave**, nome `power-automate`.
2. Guarde a chave no Key Vault como segredo **`fn-op-key`**.

Uma chave por cliente facilita revogar só o Power Automate, se preciso.

---

## Fase 5 — Criar o fluxo no Power Automate (exemplo Jira)

Em **make.powerautomate.com**, no ambiente certo: **Meus fluxos > Novo fluxo > Fluxo da nuvem agendado**
(ou instantâneo, para testes).

### 5.1 Obter a chave da Function
- Ação: **Azure Key Vault > Obter segredo**.
- Conexão: cofre `kv-op-credenciais`. A conta da conexão precisa do papel **Key Vault Secrets User**.
- Segredo: `fn-op-key`.
- **Configurações > Saídas seguras: ligado.**
- Renomeie a ação para **`Chave_Function`**.

### 5.2 Buscar a credencial no 1Password (via Function)
- Ação: **HTTP**. Renomeie para **`Credencial_1P`**.

| Campo | Valor |
|---|---|
| URI | `https://fn-op-credenciais.azurewebsites.net/api/credenciais` |
| Método | `POST` |
| Cabeçalhos | `x-functions-key` = `@{body('Chave_Function')?['value']}` |
| | `Content-Type` = `application/json` |
| Corpo | `{ "item": "poc-atlassian", "campos": ["username", "password"] }` |

- **Configurações:** **Entradas seguras** e **Saídas seguras** ligados.

### 5.3 Usar a credencial na API de destino (Jira)
- Ação: **HTTP**. Renomeie para **`Consulta_Jira`**.

| Campo | Valor |
|---|---|
| URI | `https://loonar-osb.atlassian.net/rest/api/3/search/jql` |
| Método | `GET` |
| Cabeçalhos | `Accept` = `application/json` |
| Consultas | `jql` = `project = OP AND issuetype = Oportunidade AND 'Agente IA' = 'Ativado'` |
| | `fields` = `parent,key` |
| | `maxResults` = `100` |
| Parâmetros avançados > Autenticação | **Básica** |
| Nome de usuário | `@{body('Credencial_1P')?['username']}` |
| Senha | `@{body('Credencial_1P')?['password']}` |

- **Configurações:** **Entradas seguras** ligado (a resposta do Jira não é secreta).

O mesmo padrão serve para outros tipos de autenticação:

| A API usa | Como montar |
|---|---|
| Basic Auth | Autenticação *Básica*, como acima |
| API Key | Header (ex.: `X-API-Key`) = `@{body('Credencial_1P')?['password']}` |
| Bearer fixo | Header `Authorization` = `Bearer @{body('Credencial_1P')?['password']}` |
| OAuth2 client credentials | 1º HTTP `POST /token` com `client_id`/`client_secret` do 1Password; 2º HTTP com `Bearer` do `access_token` |

### 5.4 Ler a resposta do Jira
- Ação: **Analisar JSON**.
- **Conteúdo:** clique em **fx** e digite `body('Consulta_Jira')` (sem aspas em volta). Se digitar como texto,
  o Power Automate envia a frase literal e dá erro `InvalidJSON`.
- **Esquema:** cole o esquema abaixo (não o exemplo de resposta). Ele aceita issues sem `fields` ou sem `parent`:
  ```json
  {
    "type": "object",
    "properties": {
      "issues": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "id": { "type": "string" },
            "key": { "type": "string" },
            "fields": {
              "type": "object",
              "properties": {
                "parent": {
                  "type": ["object", "null"],
                  "properties": { "key": { "type": "string" } }
                }
              }
            }
          },
          "required": ["key"]
        }
      },
      "isLast": { "type": "boolean" },
      "nextPageToken": { "type": "string" }
    }
  }
  ```
- Depois, **Aplicar a cada** sobre `issues`. Para o pai, use a expressão
  `items('Aplicar_a_cada')?['fields']?['parent']?['key']` (retorna vazio quando não há pai).
- Se a resposta vier sem `fields`, confira na `Consulta_Jira` a consulta `fields` = `parent,key`.

### 5.5 Tratar falhas
- Adicione uma ação de alerta (e-mail ou Teams) com **Executar após** = *falhou* / *atingiu o tempo limite*
  na ação `Credencial_1P` e na `Consulta_Jira`.
- Na mensagem, use `outputs('Credencial_1P')?['statusCode']`. Não inclua o corpo da resposta da Function.

### Desenho final do fluxo
```
Recorrência
 └ Chave_Function    (Key Vault: fn-op-key)         [saídas seguras]
 └ Credencial_1P     (HTTP POST Function)           [entradas e saídas seguras]
 └ Consulta_Jira     (HTTP GET Jira, Basic Auth)    [entradas seguras]
 └ Analisar JSON
 └ Aplicar a cada issues
     └ ...lógica do negócio
 └ Alerta            (executar após falha)
```

---

## Fase 6 — Validar de ponta a ponta

| # | Teste | Resultado esperado |
|---|---|---|
| 1 | **Testar > Manualmente** | Todas as ações verdes |
| 2 | Abrir `Credencial_1P` no histórico | Entradas e saídas aparecem **ocultas** |
| 3 | Abrir `Consulta_Jira` | Status **200** e lista de issues |
| 4 | Mudar o corpo para `"item": "outro-item"` | `Credencial_1P` falha com **403** |
| 5 | Mudar a chave da Function para um valor errado | `Credencial_1P` falha com **401** |
| 6 | Portal > Function > **Monitor** | Log "Credenciais entregues: item=poc-atlassian" sem valores |

---

## Fase 7 — Operação

### Rotação
| O quê | Como | Impacto |
|---|---|---|
| Token do Jira | Atualize o campo `password` (ou `token`) no item `poc-atlassian` | Imediato, sem mexer no fluxo |
| Token da Service Account | Crie nova Service Account, atualize `op-sa-token` no Key Vault, reinicie a Function, apague a antiga | Poucos minutos |
| Chave da Function | Gere nova chave, atualize `fn-op-key` no Key Vault, apague a antiga | Imediato |

### Liberar uma nova credencial para os fluxos
1. Crie o item no cofre `POC`.
2. Acrescente o nome em `OP_ALLOWED_ITEMS` (ex.: `poc-atlassian,erp-api`).
3. No fluxo, mude só o corpo da ação `Credencial_1P`.

### Problemas comuns
| Sintoma | Causa provável | Ação |
|---|---|---|
| 401 na `Credencial_1P` | Chave da Function errada ou ausente | Confira `fn-op-key` e o header `x-functions-key` |
| 403 | Item fora da lista | Inclua em `OP_ALLOWED_ITEMS` |
| 500 "Function não configurada" | Falta `OP_VAULT`, `OP_ALLOWED_ITEMS` ou o token | Revise a Fase 4.4 |
| 502 | Nome do item/campo errado, ou Service Account sem acesso ao cofre | Use **Copy Secret Reference** e confira as permissões |
| Referência do Key Vault em vermelho | Identidade sem o papel | Refaça a Fase 4.3 |
| 401 na `Consulta_Jira` | Token do Jira revogado ou usuário errado | Atualize o item `poc-atlassian` |
| 502 e log "GLIBC_2.32 not found" | Function criada com Python 3.11 | `az functionapp config set --name fn-op-credenciais --resource-group rg-op-func --linux-fx-version "Python\|3.12"` e republique com `--build remote` |
| Fluxo não salva (selo Premium) | Licença sem Premium | Atribua Power Automate Premium |

---

## Segurança
- **Menor privilégio em camadas:** a Service Account só lê um cofre, a Function só entrega itens listados
  e cada fluxo pede só os campos de que precisa.
- **Nada de segredo no fluxo:** a chave da Function vem do Key Vault e as ações usam entradas/saídas seguras.
- **Credencial em trânsito:** a senha passa pelo Power Automate (mascarada no histórico). Para credenciais
  muito sensíveis, prefira uma Function que faça a chamada inteira e devolva só o resultado.
- **Autenticação mais forte:** troque a chave da função por **Microsoft Entra ID (Easy Auth)** e use
  "Active Directory OAuth" na ação HTTP.
- **Rede:** se possível, restrinja o acesso de entrada da Function às faixas de IP do Power Platform.
