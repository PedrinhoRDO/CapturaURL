[Setup]
AppId=CapturaURL.Open.Windows
AppName=CapturaURL
AppVersion={#Version}
AppPublisher=CapturaURL
DefaultDirName={localappdata}\Programs\CapturaURL
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=..\baixador\logo.ico
UninstallDisplayIcon={app}\CapturaURL.exe
OutputDir=..\work\release
OutputBaseFilename=CapturaURL-Setup
Compression=lzma2/fast
WizardStyle=modern
ChangesEnvironment=yes
CloseApplications=no
VersionInfoVersion={#Version}
[Languages]
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
[Files]
Source: "..\work\release\embed-3.13.17\*"; DestDir: "{tmp}\py"; Flags: dontcopy
Source: "..\work\release\pip-26.3.1-py3-none-any.whl"; DestDir: "{tmp}\py"; DestName: "pip.whl"; Flags: dontcopy
Source: "requirements.txt"; DestDir: "{tmp}\py"; Flags: dontcopy
Source: "..\work\release\embed-3.13.17\*"; DestDir: "{app}\runtime"; Flags: ignoreversion
Source: "{tmp}\libs\*"; DestDir: "{app}\runtime\libs"; Excludes: "\bin\*,\Scripts\*,__pycache__\*,*.pyc,\PySide6\qml\*,\PySide6\examples\*"; Flags: external recursesubdirs ignoreversion
Source: "..\work\release\winexe.exe"; DestDir: "{app}"; DestName: "CapturaURL.exe"; Flags: ignoreversion
Source: "..\work\release\exe.exe"; DestDir: "{app}\bin"; DestName: "capturaurl.exe"; Flags: ignoreversion
Source: "..\work\release\exe.exe"; DestDir: "{app}\runtime\tools"; DestName: "yt-dlp.exe"; Flags: ignoreversion
Source: "..\work\release\exe.exe"; DestDir: "{app}\runtime\tools"; DestName: "gallery-dl.exe"; Flags: ignoreversion
Source: "..\baixador\VERSION"; DestDir: "{app}\baixador"; Flags: ignoreversion
Source: "..\baixador\app.css"; DestDir: "{app}\baixador"; Flags: ignoreversion
Source: "..\baixador\app.html"; DestDir: "{app}\baixador"; Flags: ignoreversion
Source: "..\baixador\app.js"; DestDir: "{app}\baixador"; Flags: ignoreversion
Source: "..\baixador\cli.py"; DestDir: "{app}\baixador"; Flags: ignoreversion
Source: "..\baixador\core.py"; DestDir: "{app}\baixador"; Flags: ignoreversion
Source: "..\baixador\desktop.py"; DestDir: "{app}\baixador"; Flags: ignoreversion
Source: "..\baixador\logo.ico"; DestDir: "{app}\baixador"; Flags: ignoreversion
Source: "..\baixador\logo.svg"; DestDir: "{app}\baixador"; Flags: ignoreversion
Source: "..\baixador\media.py"; DestDir: "{app}\baixador"; Flags: ignoreversion
Source: "..\baixador\updates.py"; DestDir: "{app}\baixador"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"
[Icons]
Name: "{userprograms}\CapturaURL"; Filename: "{app}\CapturaURL.exe"; IconFilename: "{app}\baixador\logo.ico"; AppUserModelID: "CapturaURL.Open.Windows"
[Run]
Filename: "{app}\CapturaURL.exe"; Description: "Abrir CapturaURL"; Flags: nowait postinstall skipifsilent
[Code]
var Page: TOutputProgressWizardPage;
procedure InitializeWizard;
begin
  Page:=CreateOutputProgressPage('Preparando o CapturaURL','Baixando e conferindo os componentes. Mantenha a conexão com a internet.');
end;
function PrepareToInstall(var NeedsRestart: Boolean): String;
var Code: Integer;
begin
  Result:='';
  if CheckForMutexes('CapturaURL.Open.Windows.Running') then begin
    Result:='Feche o CapturaURL antes de continuar.';
    exit;
  end;
  Page.SetText('Instalando os componentes de vídeo e interface. Isso pode levar alguns minutos.','');
  Page.Show;
  try
    ExtractTemporaryFiles('{tmp}\py\*');
    if not Exec(ExpandConstant('{tmp}\py\python.exe'), '-B -m pip --isolated install --disable-pip-version-check --no-input --no-deps --no-compile --only-binary=:all: --require-hashes --target "..\libs" -r requirements.txt', ExpandConstant('{tmp}\py'), SW_HIDE, ewWaitUntilTerminated, Code) or (Code<>0) then
      Result:='Falha ao baixar ou validar as dependências. Verifique a conexão e o espaço disponível e tente novamente.';
  finally
    Page.Hide;
  end;
end;
procedure ChangePath(Add: Boolean);
var P,Bin,NewP: String;
begin
  Bin:=ExpandConstant('{app}\bin');
  RegQueryStringValue(HKCU,'Environment','Path',P);
  NewP:=';'+P+';';
  if Add then begin
    if Pos(';' + LowerCase(Bin) + ';', LowerCase(NewP))>0 then exit;
    if (P<>'') and (P[Length(P)]<>';') then P:=P+';';
    P:=P+Bin;
  end else begin
    if StringChangeEx(NewP,';'+Bin+';',';',True)=0 then exit;
    P:=Copy(NewP,2,Length(NewP)-2);
  end;
  RegWriteExpandStringValue(HKCU,'Environment','Path',P);
end;
procedure CurStepChanged(Step: TSetupStep);
begin
  if Step=ssPostInstall then ChangePath(True);
end;
procedure CurUninstallStepChanged(Step: TUninstallStep);
begin
  if Step=usUninstall then ChangePath(False);
end;
