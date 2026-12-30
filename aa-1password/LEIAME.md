# Automation Anywhere + 1Password (Service Account, SDK Python)

O robô do AA chama `aa_1password.py` pelo pacote **Python Script**. O script usa o SDK oficial do 1Password com o token de uma Service Account e devolve o segredo ao robô.

```
robô  ->  aa_1password.py  ->  token no Gerenciador de Credenciais do Windows  ->  SDK  ->  1Password
```

**Por que o token não fica no Credential Vault do AA?** O AA não permite usar uma credencial em campos de texto comum. Isso vale para *List: Add item* e para o pacote *Python Script*. Então o token não tem como sair do Credential Vault para o script. A solução é guardar o token no próprio Bot Runner, protegido pelo Windows, e deixar o script buscá-lo lá.

## Arquivos
| Arquivo | Função |
|---|---|
| `aa_1password.py` | Funções chamadas pelo robô: `ler_segredo`, `ler_item`, `testar_conexao` |
| `configurar_token.py` | Grava, testa ou remove o token no Bot Runner (rodar uma vez por máquina) |
| `requirements.txt` | Dependências: `onepassword-sdk` e `keyring` |
| `teste_local.py` | Teste fora do AA, sem mostrar valores |

## 1. 1Password
1. Em 1Password.com > **Developer > Service Accounts**, crie uma conta por ambiente (ex.: `AA-Prod`).
2. Dê **só leitura** e **só no cofre do robô** (ex.: `RPA-Prod`).
3. Copie o token `ops_...`. Ele aparece uma única vez.

## 2. Bot Runner (cada máquina que executa o robô)
1. Instale o **Python 3.9 ou superior, 64 bits**, e marque "Add to PATH". Confira na documentação do AA qual versão o seu Control Room suporta.
2. Copie a pasta `aa-1password` para um local fixo, ex.: `C:\RPA\Scripts\aa-1password`.
3. Instale as dependências no Python que o AA vai usar:
   ```powershell
   python -m pip install -r C:\RPA\Scripts\aa-1password\requirements.txt
   ```
4. **Grave o token.** Faça login no Windows com o **mesmo usuário que executa o robô** (o usuário do Bot Runner/Device) e rode:
   ```powershell
   cd C:\RPA\Scripts\aa-1password
   python configurar_token.py
   ```
   O script pede o token sem mostrá-lo na tela, grava a entrada `1Password-AA` no Gerenciador de Credenciais do Windows e testa o acesso. A saída esperada é `Teste: OK - N cofre(s) visível(is)`.
   - Só testar de novo: `python configurar_token.py --testar`
   - Trocar o token: rode `python configurar_token.py` outra vez
   - Remover do Bot Runner: `python configurar_token.py --remover`
5. A máquina precisa de acesso HTTPS a `*.1password.com`.

> Se o token for gravado com outro usuário Windows, o robô não o encontra. O Windows protege a entrada com DPAPI: só aquele usuário, naquela máquina, consegue lê-la.

## 3. Robô (Bot Editor)
Variáveis: `lstArgs` (List de String), `strUsuario` (String), `strSenha` (String), `strJson` (String).

A lista **não leva token**: só a referência do segredo.

| # | Ação | Configuração |
|---|---|---|
| 1 | **Try** | |
| 2 | Python Script: **Open** | Arquivo `C:\RPA\Scripts\aa-1password\aa_1password.py`. Session: `op` |
| 3 | List: **Add item** | `lstArgs` ← `op://RPA-Prod/SAP-Usuario/username` |
| 4 | Python Script: **Execute function** | Session `op`, função `ler_segredo`, argumento `lstArgs`, saída `strUsuario` |
| 5 | List: **Remove all items** | `lstArgs` |
| 6 | Repita os passos 3 a 5 | com `.../password` → `strSenha` |
| 7 | Use os valores | ex.: digitar no campo de senha do sistema |
| 8 | **Catch** | Registre `$Exception$`: a mensagem não contém segredos |
| 9 | **Finally** | Python Script: **Close** (session `op`); limpe `strSenha` e `lstArgs` |

Para vários campos de uma vez, use `ler_item` com a lista `[cofre, item, "username,password"]`, ex.: `[RPA-Prod, SAP-Usuario, username,password]`. O retorno é um JSON. Leia-o com o pacote **JSON** do AA (veja abaixo).

Dica: chame `testar_conexao` sem argumento para validar o Bot Runner sem ler segredos.

### Usar os valores lidos no robô
**A. Um campo por chamada (`ler_segredo`)** – a saída já é o valor. Use `$strUsuario$` e `$strSenha$` direto nas ações.

**B. Vários campos (`ler_item`)** – a saída `strJson` é `{"username":"...","password":"..."}`:
1. JSON: **Start session** – Source: *Text* = `$strJson$`, Session: `cred`
2. JSON: **Get node value** – Session `cred`, caminho `$.username` → `strUsuario`
3. JSON: **Get node value** – Session `cred`, caminho `$.password` → `strSenha`
4. JSON: **End session** – `cred`
5. String: **Assign** – `strJson` = vazio

**Onde usar:**
| Caso | Ação do AA | Valor |
|---|---|---|
| Login em tela (web ou desktop) | Recorder: **Capture** > *Set text* nos campos de usuário e senha | `$strUsuario$` / `$strSenha$` |
| Campo que não aceita Set text | **Simulate keystrokes** | `$strSenha$` |
| API | REST Web Service: **Get/Post** > Header `Authorization` | `Bearer $strToken$` |
| Banco de dados | Database: **Connect** > connection string | `...;User Id=$strUsuario$;Password=$strSenha$` |

**Depois de usar:** String: **Assign** vazio em `strSenha`, `strUsuario` e `lstArgs`. Nunca use Message box, Log to file ou e-mail com essas variáveis.

### Onde o script procura o token
1. Gerenciador de Credenciais do Windows, entrada `1Password-AA`. Para usar outro nome, como Dev e Prod na mesma máquina, defina a variável de ambiente `OP_KEYRING_SERVICE` com o nome desejado, tanto ao rodar `configurar_token.py` quanto para o usuário do robô.
2. Variável de ambiente `OP_SERVICE_ACCOUNT_TOKEN`. Use só se o Gerenciador de Credenciais não for possível, porque o valor fica em texto aberto no registro do Windows.

## Segurança
- O segredo volta ao robô como String. Não o grave em log, arquivo ou e-mail, e limpe a variável logo após o uso.
- O script autentica **uma vez por sessão** do Python Script e reaproveita o cliente. Isso poupa o limite de requisições da Service Account. Abra a sessão uma vez por execução, não dentro de loops.
- As mensagens de erro trazem só o tipo do erro e a referência, nunca valores.
- O token fica só no Bot Runner, protegido por DPAPI. Ele não passa pelo robô, pelo Control Room nem pelos logs do AA.
- Para revogar: apague a Service Account no 1Password. Todos os robôs param de ler na hora. Depois rode `configurar_token.py --remover` em cada Bot Runner.

## Teste local (fora do AA)
Depois do passo 4 do Bot Runner, com o mesmo usuário Windows:
```powershell
python teste_local.py op://RPA-Prod/SAP-Usuario/username
```

## Problemas comuns
| Mensagem | Causa provável | Ação |
|---|---|---|
| `No module named 'onepassword'` ou `'keyring'` | Dependências instaladas em outro Python | Rode o `pip install` com o mesmo Python que o AA usa |
| `Token da Service Account não encontrado no Bot Runner` | Token não gravado ou gravado com outro usuário Windows | Rode `configurar_token.py` logado com o usuário do robô |
| `Falha ao autenticar no 1Password` | Token errado, revogado ou sem internet | Gere outro token; teste o acesso a `my.1password.com` |
| `Não foi possível ler op://...` | Cofre, item ou campo com nome errado, ou sem permissão | Confira os nomes no 1Password e o acesso da Service Account ao cofre |
