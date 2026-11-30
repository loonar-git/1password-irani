$ErrorActionPreference = 'Stop'

# 1. Abre o token da Service Account (DPAPI do usuário OSBPLUS)
$seguro = Import-Clixml 'C:\Automacoes\Segredos\op-token.xml'
$env:OP_SERVICE_ACCOUNT_TOKEN = [System.Net.NetworkCredential]::new('', $seguro).Password

# 2. Executa o Python; o SDK lê o token da variável de ambiente
& 'C:\Program Files\Python314\python.exe' 'C:\Automacoes\MinhaAutomacao\Python\Teste2.py'
$codigo = $LASTEXITCODE

# 3. Remove o token da sessão
Remove-Item Env:\OP_SERVICE_ACCOUNT_TOKEN

exit $codigo