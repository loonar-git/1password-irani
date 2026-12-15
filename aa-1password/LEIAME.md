# Automation Anywhere + 1Password (Service Account, SDK Python)

O robô do AA chama `aa_1password.py` pelo pacote **Python Script**. O script usa o SDK oficial do 1Password com o token de uma Service Account e devolve o segredo ao robô.

```
Credential Vault do AA (token ops_...)  ->  robô  ->  aa_1password.py  ->  SDK  ->  1Password
```

## Arquivos
| Arquivo | Função |
|---|---|
| `aa_1password.py` | Funções chamadas pelo robô: `ler_segredo`, `ler_item`, `testar_conexao` |
| `requirements.txt` | Dependência: `onepassword-sdk` |
| `teste_local.py` | Teste fora do AA, sem mostrar valores |

## 1. 1Password
1. Em 1Password.com > **Developer > Service Accounts**, crie uma conta por ambiente (ex.: `AA-Prod`).
2. Dê **só leitura** e **só no cofre do robô** (ex.: `RPA-Prod`).
3. Copie o token `ops_...`. Ele aparece uma única vez.

## 2. Bot Runner (cada máquina que executa o robô)
1. Instale o **Python 3.9 ou superior, 64 bits**, e marque "Add to PATH". Confira na documentação do AA qual versão o seu Control Room suporta.
2. Instale o SDK no Python que o AA vai usar:
   ```powershell
   python -m pip install -r requirements.txt
   ```
3. Copie `aa_1password.py` para uma pasta fixa, ex.: `C:\RPA\Scripts\aa_1password.py`. Outra opção é anexar o arquivo ao robô (Control Room > arquivos do bot), assim ele vai junto no deploy.
4. A máquina precisa de acesso HTTPS a `*.1password.com`.

## 3. Control Room
1. **Credential Vault > Lockers:** crie o locker `1Password` e dê acesso só aos consumers/roles dos robôs.
2. Crie a credencial `op_service_account` com o atributo `token`, do tipo **mascarado (masked)**, e cole o token.

## 4. Robô (Bot Editor)
Variáveis: `lstArgs` (List de String), `strUsuario` (String), `strSenha` (String), `strJson` (String).

| # | Ação | Configuração |
|---|---|---|
| 1 | **Try** | |
| 2 | Python Script: **Open** | Arquivo `C:\RPA\Scripts\aa_1password.py` (ou o arquivo anexado). Session: `op` |
| 3 | List: **Add item** | `lstArgs` ← credencial `1Password / op_service_account / token` |
| 4 | List: **Add item** | `lstArgs` ← `op://RPA-Prod/SAP-Usuario/username` |
| 5 | Python Script: **Execute function** | Session `op`, função `ler_segredo`, argumento `lstArgs`, saída `strUsuario` |
| 6 | Repita os passos 3 a 5 | com `.../password` → `strSenha` |
| 7 | Use os valores | ex.: digitar no campo de senha do sistema |
| 8 | **Catch** | Registre `$Exception$`: a mensagem não contém segredos |
| 9 | **Finally** | Python Script: **Close** (session `op`); limpe `strSenha` e `lstArgs` |

Para vários campos de uma vez, use `ler_item` com a lista `[token, cofre, item, "username,password"]`. O retorno é um JSON; leia-o com o pacote **JSON** do AA.

Dica: chame `testar_conexao` com `[token]` para validar o Bot Runner sem ler segredos.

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

### Ponto de atenção: credencial → texto
O AA protege variáveis do tipo credencial. Para colocar o token numa lista e passá-lo ao Python, o Control Room pode exigir a opção que permite usar credenciais como texto ("insecure string"). Confirme com o administrador do AA. Se essa opção não for liberada:
- deixe o 1º item da lista **vazio** (`""`);
- defina `OP_SERVICE_ACCOUNT_TOKEN` como variável de ambiente **do usuário Windows que roda o robô** no Bot Runner. O script usa esse valor automaticamente.

## Segurança
- O segredo volta ao robô como String. Não o grave em log, arquivo ou e-mail, e limpe a variável logo após o uso.
- O script autentica **uma vez por sessão** do Python Script e reaproveita o cliente. Isso poupa o limite de requisições da Service Account. Abra a sessão uma vez por execução, não dentro de loops.
- As mensagens de erro trazem só o tipo do erro e a referência, nunca valores.
- Para revogar: apague a Service Account no 1Password. Todos os robôs param de ler na hora.

## Teste local (fora do AA)
```powershell
$env:OP_SERVICE_ACCOUNT_TOKEN = Read-Host "Token" -MaskInput
python teste_local.py op://RPA-Prod/SAP-Usuario/username
Remove-Item Env:OP_SERVICE_ACCOUNT_TOKEN
```

## Problemas comuns
| Mensagem | Causa provável | Ação |
|---|---|---|
| `No module named 'onepassword'` | SDK instalado em outro Python | Rode o `pip install` com o mesmo Python que o AA usa |
| `Token da Service Account ausente` | Lista sem token e sem variável de ambiente | Veja "credencial → texto" acima |
| `Falha ao autenticar no 1Password` | Token errado, revogado ou sem internet | Gere outro token; teste o acesso a `my.1password.com` |
| `Não foi possível ler op://...` | Cofre, item ou campo com nome errado, ou sem permissão | Confira os nomes no 1Password e o acesso da Service Account ao cofre |
