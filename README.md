# 1Password – POC Irani

Exemplos e guias para usar credenciais do **1Password** em automações, sem gravar segredos no código.
Tudo usa uma **Service Account** com leitura no cofre `POC`.

Seis formas de integração estão cobertas:

| Forma | Quando usar | Pasta |
|---|---|---|
| `op run` + arquivo `.env` | Programa lê variáveis de ambiente (C#, Python, qualquer linguagem) | [Automacoes](Automacoes/), [1PasswordTeste](1PasswordTeste/) |
| `op read` / SDK no código | Programa busca o segredo direto no 1Password | [1PasswordTeste2](1PasswordTeste2/), [Automacoes/MinhaAutomacao/Python](Automacoes/MinhaAutomacao/Python/) |
| Consulta de itens e campos | Ver quais itens e campos existem, sem mostrar valores | [python-listar_itens](python-listar_itens/) |
| Azure Function + SDK | Power Automate na nuvem (web): credenciais de API | [Power-Automate-Web/op-credenciais-func](Power-Automate-Web/op-credenciais-func/) |
| Azure Function + banco SQL | Power Automate na nuvem (web): consulta SQL com credenciais do 1Password | [Power-Automate-Web/consulta-sql](Power-Automate-Web/consulta-sql/) |
| SDK Python no Bot Runner | Robôs do Automation Anywhere | [aa-1password](aa-1password/) |

## Estrutura

```
1Password/
├── 1PasswordTeste/              Console C# que lê credenciais de variáveis de ambiente (via op run)
├── 1PasswordTeste2/             Console C# que chama "op read" para buscar cada segredo
├── aa-1password/                Script Python que entrega credenciais a robôs do Automation Anywhere
├── Apresentacoes/               Apresentação "1Password - Service Accounts - Windows" (OSB)
├── Automacoes/
│   ├── MinhaAutomacao/          Scripts PowerShell que executam os testes C# e Python no servidor
│   │   └── Python/              Mesmos exemplos em Python (op run e onepassword-sdk)
│   └── Segredos/                Token local (ignorado pelo git; não versionar)
├── python-listar_itens/         Lista itens e campos de um cofre, sem mostrar valores
└── Power-Automate-Web/
    ├── consulta-sql/            Azure Function que consulta um banco SQL com credenciais do 1Password
    └── op-credenciais-func/     Azure Function que entrega credenciais ao Power Automate (web)
```

## Descrição das pastas

### [1PasswordTeste](1PasswordTeste/) — C# com variáveis de ambiente
Console .NET Framework. Lê `POC_USUARIO`, `POC_SENHA` e `ERP_API_TOKEN` do ambiente.
O programa não conhece o 1Password: quem injeta os valores é o `op run`, a partir de referências `op://`
no arquivo `.env` ou de um **Ambiente** do 1Password.
Executado por [Teste1.ps1](Automacoes/MinhaAutomacao/Teste1.ps1) e [Teste-Env.ps1](Automacoes/MinhaAutomacao/Teste-Env.ps1).

### [1PasswordTeste2](1PasswordTeste2/) — C# chamando a CLI
Console .NET Framework. Chama `op.exe read --no-newline "op://POC/..."` para cada segredo:
- `op://POC/poc-credenciais/username`
- `op://POC/poc-credenciais/password`
- `op://POC/poc-token-api/credential`

Recusa referências com aspas para evitar injeção de argumentos. Executado por [Teste2.ps1](Automacoes/MinhaAutomacao/Teste2.ps1).

### [Apresentacoes](Apresentacoes/)
Apresentação **1Password - Service Accounts - Windows** com identidade visual da OSB. Cobre:
fundamentos da CLI, setup no servidor (instalação da CLI, token criptografado, permissões da pasta,
arquivo `.env`), exemplos em C# e Python e integração com Power Automate.

### [Automacoes/MinhaAutomacao](Automacoes/MinhaAutomacao/) — scripts de execução no servidor
Espelha a pasta `C:\Automacoes\MinhaAutomacao` do servidor Windows. Cada script abre o token da Service
Account salvo em `C:\Automacoes\Segredos\op-token.xml` (protegido por DPAPI, só o usuário Windows que o
criou consegue abrir) e o coloca em `OP_SERVICE_ACCOUNT_TOKEN` para a execução.

| Script | O que faz |
|---|---|
| `Teste1.ps1` | `op run --env-file=automacao.env` + `1PasswordTeste.exe` |
| `Teste-Env.ps1` | `op run --environment=<id>` (Ambiente do 1Password) + `1PasswordTeste.exe` |
| `Teste2.ps1` | Executa `1PasswordTeste2.exe`, que usa `op read` |
| `automacao.env` | Referências `op://` usadas pelo `op run --env-file` (sem valores) |

Os `.exe` não estão no repositório: compile os projetos C# e copie a saída de `bin\Release` para esta pasta.

### [Automacoes/MinhaAutomacao/Python](Automacoes/MinhaAutomacao/Python/) — mesmos exemplos em Python
| Arquivo | O que faz |
|---|---|
| `Teste1.py` + `Automacao1.ps1` | Lê variáveis de ambiente injetadas pelo `op run --env-file` |
| `Teste2.py` + `Automacao2.ps1` | Usa o `onepassword-sdk` para resolver as referências `op://`. O script remove o token da sessão ao final |

Requer Python 3.12+ e `pip install onepassword-sdk` para o Teste2.

### [python-listar_itens](python-listar_itens/) — consulta de itens e campos
Mostra os itens de um cofre e os campos de cada item, indicando só se cada campo está preenchido. **Não exibe valores.**

| Arquivo | O que faz |
|---|---|
| `listar_itens.py` | Consulta o cofre com o SDK oficial do 1Password |
| `listar_itens.ps1` | Prepara o token, executa o Python e remove o token ao final |
| `gerar_token.ps1` | Grava o token da Service Account no arquivo protegido (uma vez por máquina) |

Guia completo, com pré-requisitos e mensagens de erro: [README da pasta](python-listar_itens/README.md).

### [Power-Automate-Web](Power-Automate-Web/) — Azure Functions para Power Automate (web)

#### [op-credenciais-func](Power-Automate-Web/op-credenciais-func/) — entrega credenciais
Function em Python que lê campos de um item do 1Password e devolve ao fluxo do Power Automate.
O token da Service Account fica no **Azure Key Vault**; a Function só entrega itens listados em
`OP_ALLOWED_ITEMS`. O exemplo do guia consulta o Jira com a credencial `op://POC/poc-atlassian`.
O [README da pasta](Power-Automate-Web/op-credenciais-func/README.md) traz o guia completo, da Fase 0 (pré-requisitos) à Fase 7 (operação).

#### [consulta-sql](Power-Automate-Web/consulta-sql/) — consulta em banco SQL
Function em Python que lê usuário, senha e servidor de um item do 1Password, executa uma consulta
`SELECT` no banco e devolve as linhas ao fluxo. O fluxo nunca recebe a senha do banco.
Inclui o código da Function, o teste local e a apresentação. O [README da pasta](Power-Automate-Web/consulta-sql/README.md)
traz o passo a passo para reproduzir a integração, do banco de teste à publicação.

### [aa-1password](aa-1password/) — Automation Anywhere
O robô chama `aa_1password.py` pelo pacote **Python Script** e recebe o segredo lido no 1Password.

| Arquivo | O que faz |
|---|---|
| `aa_1password.py` | Funções chamadas pelo robô |
| `configurar_token.py` | Grava o token no Gerenciador de Credenciais do Windows. **É este que o robô usa** |
| `teste_local.py` | Testa a leitura fora do AA, sem mostrar valores |

O [LEIAME da pasta](aa-1password/LEIAME.md) traz o passo a passo do Bot Runner e do robô.

## Preparar o servidor (resumo)
1. Instalar a 1Password CLI em `C:\Program Files\1Password CLI\`.
2. Criar a Service Account em 1Password.com com **leitura** só no cofre `POC`.
3. Gravar o token criptografado, logado com o usuário que vai rodar a automação:
   ```powershell
   $t = Read-Host 'Token da Service Account' -AsSecureString
   $t | Export-Clixml 'C:\Automacoes\Segredos\op-token.xml'
   ```
4. Restringir a pasta `C:\Automacoes\Segredos` a esse usuário.
5. Conferir as referências `op://` em `automacao.env`.

## Segurança
- Nenhum segredo está no repositório. O `.gitignore` bloqueia `*.env` (exceto o `automacao.env` de teste),
  `local.settings.json`, `op-token.xml`, a pasta `Automacoes/Segredos/`, binários e ambientes virtuais.
- A pasta `Automacoes/Segredos/` existe só no computador local, com o token protegido por DPAPI. Não copie esse arquivo para outro lugar.
- Arquivos `.env` guardam só referências `op://`, nunca valores.
- Os programas de teste **imprimem** as credenciais na tela para validar a POC. Em produção, remova
  esses `Console.WriteLine` / `print`.

## Referências
- 1Password CLI: https://developer.1password.com/docs/cli
- Service Accounts: https://developer.1password.com/docs/service-accounts
- SDK Python: https://developer.1password.com/docs/sdks
