; Se compila con: ISCC /DVersion=X.Y.Z instalador\WhisperLocal.iss
#ifndef Version
  #error Falta /DVersion=X.Y.Z
#endif

[Setup]
AppId={{B0E0E6C5-6B7D-4C0E-9C58-5D5A3C1F7A42}
AppName=Whisper Local
AppVersion={#Version}
AppPublisher=federicoramos67
AppPublisherURL=https://github.com/federicoramos67/whisper-local
DefaultDirName={localappdata}\Programs\WhisperLocal
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=WhisperLocal-Setup-{#Version}
SetupIconFile=..\recursos\icono.ico
UninstallDisplayIcon={app}\WhisperLocal.exe
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
CloseApplications=no

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[InstallDelete]
; Al actualizar no quedan archivos de la versión anterior.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\WhisperLocal\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{userprograms}\Whisper Local"; Filename: "{app}\WhisperLocal.exe"
Name: "{userdesktop}\Whisper Local"; Filename: "{app}\WhisperLocal.exe"

[Run]
Filename: "{app}\WhisperLocal.exe"; Description: "Abrir Whisper Local"; Flags: nowait postinstall skipifsilent
Filename: "{app}\WhisperLocal.exe"; Flags: nowait; Check: PidieronReabrir

[Messages]
es.ConfirmUninstall=¿Querés desinstalar %1?%n%nNo se borran los modelos, la configuración ni los textos que hiciste.
es.UninstalledAll=%1 se desinstaló.%n%nLos modelos, la configuración y tus textos siguen en su lugar.

[Code]
function PidieronReabrir: Boolean;
begin
  Result := ExpandConstant('{param:REABRIR|0}') = '1';
end;

function EsperarCierre(Intentos: Integer): Boolean;
begin
  while CheckForMutexes('WhisperLocalAbierto') and (Intentos > 0) do
  begin
    Sleep(500);
    Intentos := Intentos - 1;
  end;
  Result := not CheckForMutexes('WhisperLocalAbierto');
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  { Al actualizar, el programa se está cerrando: se lo espera hasta 30 segundos. }
  if EsperarCierre(60) then
    Result := ''
  else
    Result := 'Whisper Local está abierto. Cerralo y volvé a intentar.';
end;

function InitializeUninstall: Boolean;
begin
  Result := EsperarCierre(6);
  if not Result then
    SuppressibleMsgBox('Whisper Local está abierto. Cerralo y volvé a intentar.', mbError, MB_OK, IDOK);
end;
