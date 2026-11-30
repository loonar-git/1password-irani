$ErrorActionPreference = 'Stop'

$seguro = Import-Clixml 'C:\Automacoes\Segredos\op-token.xml'
$env:OP_SERVICE_ACCOUNT_TOKEN = [System.Net.NetworkCredential]::new('', $seguro).Password
& 'C:\Automacoes\MinhaAutomacao\1PasswordTeste2.exe'


exit $LASTEXITCODE