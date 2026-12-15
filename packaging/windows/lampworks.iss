; Instalador do LampWorks para Windows (Inno Setup 6).
; Uso: iscc /DVersao=0.6.0 packaging\windows\lampworks.iss
#ifndef Versao
  #define Versao "0.0.0"
#endif

[Setup]
AppId={{8B1E5B9A-4C1D-4E7A-9F2C-1A2B3C4D5E6F}
AppName=LampWorks
AppVersion={#Versao}
AppPublisher=LampWorks
AppPublisherURL=https://github.com/littlefarm7/lampworks
DefaultDirName={localappdata}\Programs\LampWorks
DefaultGroupName=LampWorks
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\..\saida
OutputBaseFilename=LampWorks-{#Versao}-Windows-Setup
SetupIconFile=..\icones\lampworks.ico
UninstallDisplayIcon={app}\LampWorks.exe
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ChangesEnvironment=yes

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "addpath"; Description: "Usar o comando lampworks-cli no terminal (para agentes de IA e MCP)"; GroupDescription: "Opções:"; Flags: unchecked

[Files]
Source: "..\..\dist\LampWorks\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\LampWorks"; Filename: "{app}\LampWorks.exe"
Name: "{autodesktop}\LampWorks"; Filename: "{app}\LampWorks.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Environment"; ValueType: expandsz; ValueName: "Path"; ValueData: "{olddata};{app}"; Tasks: addpath; Check: PrecisaPath(ExpandConstant('{app}'))

[Run]
Filename: "{app}\LampWorks.exe"; Description: "Abrir o LampWorks"; Flags: nowait postinstall skipifsilent

[Code]
function PrecisaPath(Pasta: string): Boolean;
var
  Atual: string;
begin
  if not RegQueryStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', Atual) then
  begin
    Result := True;
    exit;
  end;
  Result := Pos(';' + Uppercase(Pasta) + ';', ';' + Uppercase(Atual) + ';') = 0;
end;
