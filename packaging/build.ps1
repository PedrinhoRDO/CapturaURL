$ErrorActionPreference='Stop'
Set-Location (Split-Path $PSScriptRoot)
$work='work/release'
New-Item -ItemType Directory -Force "$work/embed-3.13.17"|Out-Null
if(!(Test-Path "$work/python-3.13.17.zip")){
 Invoke-WebRequest https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip -OutFile "$work/python-3.13.17.zip"
}
if((Get-FileHash "$work/python-3.13.17.zip").Hash -ne '9E35319BFFEDAB8B36AD44D8F377CB4F1733BCEC257A0B6D04D94F01486DDB38'){throw 'Python inválido'}
Expand-Archive "$work/python-3.13.17.zip" "$work/embed-3.13.17" -Force
if(!(Test-Path "$work/pip-26.3.1-py3-none-any.whl")){
 $url=((Invoke-RestMethod https://pypi.org/pypi/pip/26.3.1/json).urls | Where-Object filename -eq 'pip-26.3.1-py3-none-any.whl').url
 Invoke-WebRequest $url -OutFile "$work/pip-26.3.1-py3-none-any.whl"
}
if((Get-FileHash "$work/pip-26.3.1-py3-none-any.whl").Hash -ne '5a08f47025d7d2502ca1434017098ba9ad26ab253cbfde8065aa4accc0d22afb'){throw 'pip inválido'}
@('python313.zip','.','..\baixador','libs','pip.whl') | Set-Content "$work/embed-3.13.17/python313._pth" -Encoding ascii
$csc="$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
foreach($mode in 'exe','winexe'){
 & $csc /nologo /optimize /target:$mode /win32icon:baixador\logo.ico "/out:work\release\$mode.exe" packaging\Launcher.cs
 if($LASTEXITCODE){throw 'Launcher'}
}
$iscc="$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
if(!(Test-Path $iscc)){$iscc="C:\Program Files (x86)\Inno Setup 6\ISCC.exe"}
$version=(Get-Content baixador/VERSION -Raw).Trim()
& $iscc /Qp "/DVersion=$version" packaging/setup.iss
if($LASTEXITCODE){throw 'Inno Setup'}


