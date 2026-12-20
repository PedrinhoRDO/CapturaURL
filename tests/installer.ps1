# Executar somente em uma VM descartável do GitHub Actions.
$ErrorActionPreference = 'Stop'
$root = "$env:LOCALAPPDATA\Programs\CapturaURL"
$data = "$env:LOCALAPPDATA\CapturaURL\dados"
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or
    (Test-Path $root) -or (Test-Path $data)) { throw 'É necessário um runner Windows limpo' }

function Install-CapturaURL([string]$Setup, [string]$Version) {
    $process = Start-Process -FilePath $Setup -WindowStyle Hidden -Wait -PassThru -ArgumentList '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-'
    if ($process.ExitCode -ne 0) { throw "Instalador $Version falhou com código $($process.ExitCode)" }
    $result = & "$root\bin\capturaurl.exe" doctor
    if ($LASTEXITCODE) { throw "Falha em doctor para $Version" }
    $result
    $report = $result | ConvertFrom-Json
    if (!$report.ok -or $report.version -ne $Version) { throw 'Instalação incorreta' }
}

$previous = "$env:RUNNER_TEMP\CapturaURL-1.2.0.exe"
Invoke-WebRequest 'https://github.com/PedrinhoRDO/CapturaURL/releases/download/v1.2.0/CapturaURL-Setup.exe' -OutFile $previous
if ((Get-FileHash $previous).Hash -ne '087F8A1041A5D4381231563553780631830B80115326B88DF50E34975CB26865') { throw 'Hash da versão anterior divergente' }
Install-CapturaURL $previous '1.2.0'
New-Item -ItemType Directory -Force $data | Out-Null
Set-Content "$data\preservar.txt" 'teste'
Install-CapturaURL "$PWD\work\release\CapturaURL-Setup.exe" (Get-Content baixador/VERSION -Raw).Trim()
if ((Get-Content "$data\preservar.txt") -ne 'teste') { throw 'Dados removidos' }
if (([Environment]::GetEnvironmentVariable('Path','User') -split ';') -notcontains "$root\bin") { throw 'PATH ausente' }
$link = [Environment]::GetFolderPath('Programs') + '\CapturaURL.lnk'
if (!(Test-Path $link)) { throw 'Atalho ausente' }
$env:QTWEBENGINE_CHROMIUM_FLAGS = '--disable-gpu'
$launcher = Start-Process -FilePath "$root\CapturaURL.exe" -WindowStyle Hidden -PassThru
foreach ($attempt in 1..45) {
    Start-Sleep 1
    $window = Get-Process pythonw -ErrorAction SilentlyContinue | Where-Object {
        $_.Path -eq "$root\runtime\pythonw.exe" -and $_.MainWindowTitle -like '*CapturaURL*' -and $_.Responding
    }
    if ($window) {
        Write-Host 'Atualização, dados, PATH, atalho e abertura da janela verificados.'
        $window.CloseMainWindow() | Out-Null
        return
    }
    if ($launcher.HasExited) { break }
}
throw 'A janela instalada não respondeu'
