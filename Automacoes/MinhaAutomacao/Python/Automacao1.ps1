$ErrorActionPreference = 'Stop'
$seguro = Import-Clixml 'C:\Automacoes\Segredos\op-token.xml'
$env:OP_SERVICE_ACCOUNT_TOKEN = [System.Net.NetworkCredential]::new('', $seguro).Password

& 'C:\Program Files\1Password CLI\op.exe' run `
    --env-file="C:\Automacoes\MinhaAutomacao\automacao.env"  --no-masking `
    -- 'C:\Program Files\Python314\python.exe' 'c:\Automacoes\MinhaAutomacao\Python\Teste1.py'

exit $LASTEXITCODE