param(
    [Parameter(Mandatory = $true)][string]$Cofre,
    [string]$Item
)

$ErrorActionPreference = 'Stop'

# Token da Service Account, protegido pelo DPAPI do usuario do Windows
$tokenPath  = 'C:\Automacoes\Segredos\op-token.xml'
$pythonExe  = 'C:\Program Files\Python314\python.exe'
if (-not (Test-Path $pythonExe)) { $pythonExe = (Get-Command python).Source }
$scriptPath = Join-Path $PSScriptRoot 'listar_itens.py'

# 1. Abre o token e expoe so para este processo
$seguro = Import-Clixml $tokenPath
$env:OP_SERVICE_ACCOUNT_TOKEN = [System.Net.NetworkCredential]::new('', $seguro).Password

try {
    # 2. Executa o Python; o SDK le o token da variavel de ambiente
    if ($Item) {
        & $pythonExe $scriptPath $Cofre $Item
    } else {
        & $pythonExe $scriptPath $Cofre
    }
    $codigo = $LASTEXITCODE
}
finally {
    # 3. Remove o token da sessao
    Remove-Item Env:\OP_SERVICE_ACCOUNT_TOKEN -ErrorAction SilentlyContinue
}

exit $codigo
