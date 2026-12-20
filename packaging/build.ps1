$ErrorActionPreference='Stop'
Set-Location (Split-Path $PSScriptRoot)
$work='work/release'
New-Item -ItemType Directory -Force "$work/embed"|Out-Null
if(!(Test-Path "$work/python.zip")){
 Invoke-WebRequest https://www.python.org/ftp/python/3.13.12/python-3.13.12-embed-amd64.zip -OutFile "$work/python.zip"
}
if((Get-FileHash "$work/python.zip").Hash -ne '76F238F606250C87C6BEAC75DCCD35EE99070A13490555936ABB6CB64ECCE3D0'){throw 'Python inválido'}
Expand-Archive "$work/python.zip" "$work/embed" -Force
if(!(Test-Path "$work/pip-25.3-py3-none-any.whl")){
 $url=((Invoke-RestMethod https://pypi.org/pypi/pip/25.3/json).urls | Where-Object filename -eq 'pip-25.3-py3-none-any.whl').url
 Invoke-WebRequest $url -OutFile "$work/pip-25.3-py3-none-any.whl"
}
if((Get-FileHash "$work/pip-25.3-py3-none-any.whl").Hash -ne '9655943313A94722B7774661C21049070F6BBB0A1516BF02F7C8D5D9201514CD'){throw 'pip inválido'}
@('python313.zip','.','..\baixador','libs','pip.whl') | Set-Content "$work/embed/python313._pth" -Encoding ascii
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


