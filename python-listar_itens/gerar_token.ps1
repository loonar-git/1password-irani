# Gera o arquivo protegido com o token da Service Account (usado pelo listar_itens.ps1).
# O token é digitado sem aparecer na tela e gravado com DPAPI: só o usuário do Windows
# que executou este script, nesta máquina, consegue abri-lo.
#
# Uso:
#   .\gerar_token.ps1
#   .\gerar_token.ps1 -Destino 'C:\Automacoes\Segredos\op-token.xml'

param(
    [string]$Destino = 'C:\Automacoes\Segredos\op-token.xml'
)

$ErrorActionPreference = 'Stop'

$pasta = Split-Path -Parent $Destino
if (-not (Test-Path -LiteralPath $pasta)) {
    New-Item -ItemType Directory -Path $pasta -Force | Out-Null
}

if (Test-Path -LiteralPath $Destino) {
    $resposta = Read-Host "O arquivo $Destino já existe. Substituir? (s/N)"
    if ($resposta -notmatch '^[sS]$') {
        Write-Host 'Nada foi alterado.'
        exit 0
    }
}

$seguro = Read-Host 'Cole o token da Service Account (começa com ops_)' -AsSecureString

# Confere o formato sem guardar o texto em variável além do necessário
$texto = [System.Net.NetworkCredential]::new('', $seguro).Password
$formatoValido = $texto.StartsWith('ops_')
$texto = $null

if (-not $formatoValido) {
    Write-Error 'Token inválido: o token de Service Account começa com ops_. Nada foi gravado.'
    exit 1
}

$seguro | Export-Clixml -LiteralPath $Destino
Write-Host "Token gravado em $Destino"
Write-Host 'Teste agora com: .\listar_itens.ps1 -Cofre "Nome do Cofre"'
exit 0
