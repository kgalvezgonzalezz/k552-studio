; Inno Setup 6: instalador por usuario (sin administrador).
; Compilar con installer\build.ps1 (pasa /DAppVersion=x.y.z).

#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{6F1C8E52-5A43-4B7E-9C1D-552000000552}
AppName=K552 Studio
AppVersion={#AppVersion}
AppVerName=K552 Studio {#AppVersion}
AppPublisher=K552 Studio (proyecto comunitario)
AppComments=Configurador no oficial para el teclado Kumara K552 RGB. Sin afiliación con Redragon.
DefaultDirName={localappdata}\Programs\K552 Studio
DefaultGroupName=K552 Studio
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=Output
OutputBaseFilename=K552Studio-Setup-{#AppVersion}
SetupIconFile=..\web\icon.ico
UninstallDisplayIcon={app}\K552Studio.exe
UninstallDisplayName=K552 Studio
LicenseFile=..\LICENSE
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\K552Studio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\K552 Studio"; Filename: "{app}\K552Studio.exe"
Name: "{autodesktop}\K552 Studio"; Filename: "{app}\K552Studio.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\K552Studio.exe"; Description: "{cm:LaunchProgram,K552 Studio}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM K552Studio.exe"; Flags: runhidden; RunOnceId: "StopK552"

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Cmd: String;
begin
  // Quitar "Iniciar con Windows" solo si apunta a esta instalación.
  if CurUninstallStep = usPostUninstall then
    if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'K552Studio', Cmd) then
      if Pos(Lowercase(ExpandConstant('{app}')), Lowercase(Cmd)) > 0 then
        RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'K552Studio');
end;
