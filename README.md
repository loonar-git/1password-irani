# 1Password – POC Irani

Exemplos e guias para usar credenciais do **1Password** em automações, sem gravar segredos no código.
Tudo usa uma **Service Account** com leitura no cofre `POC`.

Três formas de integração estão cobertas:

| Forma | Quando usar | Pasta |
|---|---|---|
| `op run` + arquivo `.env` | Programa lê variáveis de ambiente (C#, Python, qualquer linguagem) | [Automacoes](Automacoes/), [1PasswordTeste](1PasswordTeste/) |
| `op read` / SDK no código | Programa busca o segredo direto no 1Password | [1PasswordTeste2](1PasswordTeste2/), [Automacoes/MinhaAutomacao/Python](Automacoes/MinhaAutomacao/Python/) |
| Azure Function + SDK | Power Automate na nuvem (web) | [op-credenciais-func](op-credenciais-func/) |

## Estrutura

```
1Password/
├── 1PasswordTeste/          Console C# que lê credenciais de variáveis de ambiente (via op run)
├── 1PasswordTeste2/         Console C# que chama "op read" para buscar cada segredo
├── Apresentacoes/           Apresentação "1Password - Service Accounts - Windows" (OSB)
├── Automacoes/
│   └── MinhaAutomacao/      Scripts PowerShell que executam os testes C# e Python no servidor
│       └── Python/          Mesmos exemplos em Python (op run e onepassword-sdk)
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

### [op-credenciais-func](op-credenciais-func/) — Azure Function para Power Automate (web)
Function em Python que lê campos de um item do 1Password e devolve ao fluxo do Power Automate.
O token da Service Account fica no **Azure Key Vault**; a Function só entrega itens listados em
`OP_ALLOWED_ITEMS`. O exemplo do guia consulta o Jira com a credencial `op://POC/poc-atlassian`.
O [README da pasta](op-credenciais-func/README.md) traz o guia completo, da Fase 0 (pré-requisitos) à Fase 7 (operação).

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
  `local.settings.json`, `op-token.xml`, binários e ambientes virtuais.
- Arquivos `.env` guardam só referências `op://`, nunca valores.
- Os programas de teste **imprimem** as credenciais na tela para validar a POC. Em produção, remova
  esses `Console.WriteLine` / `print`.

## Referências
- 1Password CLI: https://developer.1password.com/docs/cli
- Service Accounts: https://developer.1password.com/docs/service-accounts
- SDK Python: https://developer.1password.com/docs/sdks
