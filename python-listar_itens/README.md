# Consulta de itens e campos no 1Password

Esta ferramenta consulta um cofre do 1Password e mostra:

1. **Os itens** de um cofre.
2. **Os campos** de um item, indicando quais estão preenchidos.

Ela **não mostra os valores** dos campos. Só informa se cada campo tem conteúdo ou está vazio. Assim, a consulta pode ser usada sem expor senhas ou outros segredos.

---

## Arquivos

| Arquivo | Função |
|---|---|
| `listar_itens.py` | Script Python que faz a consulta usando o SDK oficial da 1Password. |
| `listar_itens.ps1` | Script PowerShell que prepara o token, executa o Python e remove o token ao final. |
| `gerar_token.ps1` | Script PowerShell que grava o token da Service Account no arquivo protegido (uma vez por máquina). |
| `README.md` | Esta documentação. |

---

## Pré-requisitos

- **Windows** com **PowerShell 5.1** ou superior.
- **Python 3.11** ou superior instalado e disponível no PATH.
- **SDK da 1Password para Python** instalado:

  ```powershell
  python -m pip install onepassword-sdk
  ```

- **Token de Service Account** da 1Password, com acesso de leitura ao cofre que será consultado. O token é fornecido pela equipe responsável e guardado em um arquivo protegido no computador (ver [Configuração do token](#configuração-do-token)).

---

## Configuração do token

O token **não fica no código**. Ele é guardado em um arquivo protegido pelo Windows (DPAPI), que só o usuário que o criou consegue abrir.

O arquivo padrão usado pelo `listar_itens.ps1` é:

```
C:\Automacoes\Segredos\op-token.xml
```

Para criar o arquivo, execute uma vez, logado com o usuário que vai rodar a consulta:

```powershell
.\gerar_token.ps1
```

O script pede o token sem mostrá-lo na tela e grava o arquivo no caminho padrão. Para outro caminho, use `.\gerar_token.ps1 -Destino 'C:\Caminho\op-token.xml'` e ajuste `$tokenPath` no `listar_itens.ps1`. Se o arquivo já existir, o script pergunta antes de substituí-lo.

Se o token digitado não começar com `ops_`, o script recusa e não grava nada.

> **Importante:** o arquivo só funciona para o **mesmo usuário do Windows** que o gerou, na **mesma máquina**. Para usar em outro computador ou com outro usuário, é preciso gerar o arquivo novamente.

---

## Primeiro uso (uma vez por máquina)

1. Abra o PowerShell na pasta da ferramenta, logado com o usuário que vai rodar a consulta.
2. Execute:

   ```powershell
   .\gerar_token.ps1
   ```

3. Cole o token da Service Account quando for pedido. Ele não aparece na tela.
4. Confirme a gravação: a mensagem `Token gravado em ...` indica sucesso.
5. Teste com a listagem de itens de um cofre (próxima seção).

Detalhes sobre o caminho do arquivo e a substituição de um token existente estão em [Configuração do token](#configuração-do-token).

## Como usar

Execute a partir da pasta da ferramenta.

### Listar os itens de um cofre

```powershell
.\listar_itens.ps1 -Cofre "Nome do Cofre"
```

### Listar os campos de um item

```powershell
.\listar_itens.ps1 -Cofre "Nome do Cofre" -Item "Nome do Item"
```

Se o nome do cofre ou do item tiver espaços, use aspas, como nos exemplos acima.

---

## Exemplo de saída

Com o cofre `Cofre Exemplo`:

```
Cofre: Cofre Exemplo (3 item(ns))

Item: Acesso Sistema A
  - username: preenchido
  - password: preenchido
  - url: vazio

Item: Chave de API
  - credencial: preenchido
  - validade: vazio

Item: Conta de Serviço
  - username: preenchido
  - password: preenchido
```

Como ler:

- **`preenchido`**: o campo tem algum conteúdo.
- **`vazio`**: o campo existe, mas não tem conteúdo.
- Cada linha `Item:` é um item do cofre. Os campos aparecem abaixo dele.

Quando a consulta é feita só com o nome do cofre, a saída lista os itens. Quando o nome do item também é informado, a saída lista os campos desse item.

---

## Mensagens de erro

| Mensagem | O que significa | O que fazer |
|---|---|---|
| `Cofre não encontrado: ...` | O nome do cofre não existe ou a Service Account não tem acesso a ele. | Confira o nome, com letras maiúsculas e minúsculas, e a permissão da Service Account. |
| `Item não encontrado no cofre ...` | O item não existe nesse cofre. | Confira o nome do item. |
| `Erro ao ler o item após 3 tentativas` | O SDK não conseguiu ler o item, mesmo após novas tentativas. | Tente novamente. Se continuar, informe o nome do item à equipe responsável. |
| `OP_SERVICE_ACCOUNT_TOKEN não definido` | O token não foi carregado. | Confira o arquivo de token e o usuário do Windows. |
| Erro ao ler o arquivo de token (ex.: `Import-Clixml`) | O arquivo foi gerado por outro usuário ou em outra máquina, ou não existe no caminho indicado. | Confira o caminho em `$tokenPath`. Se necessário, gere o arquivo novamente com o usuário que executa a consulta. |

---

## Observações técnicas

- **Nova tentativa:** a consulta tenta até 3 vezes cada item, com 2 segundos entre as tentativas. Isso contorna falhas momentâneas do SDK, mais comuns em itens com campos grandes (perto de 1 MB).
- **Itens grandes:** a leitura de um campo grande pode levar alguns segundos. Isso é esperado.
- **Limpeza:** ao final, o `listar_itens.ps1` remove o token da sessão, mesmo se houver erro.
- **Código de saída:** a execução retorna `0` quando conclui e `1` quando há erro. Use esse valor se a ferramenta for chamada por outro processo.

---

## Segurança

- O script **não grava nem exibe valores** de campos. Ele informa apenas se estão preenchidos.
- O token **não aparece no código**, no histórico de comandos nem na saída.
- Não compartilhe o arquivo de token. Quem tiver acesso a ele, na mesma máquina e com o mesmo usuário, pode consultar o cofre com as permissões da Service Account.
- Se o token for comprometido, peça à equipe responsável a revogação e a geração de um novo token.

---

## Suporte

Em caso de dúvida ou erro não listado acima, entre em contato com a equipe responsável pela implantação, informando:

- o comando executado (sem o token);
- a mensagem de erro completa;
- a data e o horário da execução.
