$ErrorActionPreference = 'Stop'

$seguro = Import-Clixml 'C:\Automacoes\Segredos\op-token.xml'
$env:OP_SERVICE_ACCOUNT_TOKEN = [System.Net.NetworkCredential]::new('', $seguro).Password

& 'c:\Program Files\1Password CLI\op.exe' run --env-file="C:\Automacoes\MinhaAutomacao\automacao.env"  --no-masking -- "C:\Automacoes\MinhaAutomacao\1PasswordTeste.exe"

exit $LASTEXITCODE