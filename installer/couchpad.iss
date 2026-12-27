; Instalador de Couchpad (Inno Setup 6).
; Un solo permiso de Windows: copia la app, deja la red lista y la abre. No hay más avisos después.
#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif
#define MyAppExe "Couchpad.exe"

[Setup]
AppId={{B7D1E0C4-52A9-4F0B-9E63-C0C4BAD0A115}
AppName=Couchpad
AppVersion={#MyAppVersion}
AppVerName=Couchpad {#MyAppVersion}
AppPublisher=Pablo Grasa
AppPublisherURL=https://github.com/civercras/pc-remote-app
AppSupportURL=https://github.com/civercras/pc-remote-app/issues
VersionInfoVersion={#MyAppVersion}
DefaultDirName={autopf}\Couchpad
DisableWelcomePage=yes
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
DisableFinishedPage=yes
ShowLanguageDialog=no
PrivilegesRequired=admin
OutputDir=..\dist
OutputBaseFilename=Couchpad-Setup
SetupIconFile=..\icon.ico
UninstallDisplayIcon={app}\{#MyAppExe}
UninstallDisplayName=Couchpad
Compression=lzma2/ultra64
SolidCompression=yes
#if Ver >= EncodeVer(6,6,0)
WizardStyle=modern dynamic
#else
WizardStyle=modern
#endif
WizardSmallImageFile=wizard.bmp
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=no
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[CustomMessages]
english.Autostart=Start Couchpad with Windows
spanish.Autostart=Iniciar Couchpad con Windows
english.Options=Options:
spanish.Options=Opciones:

[Tasks]
Name: "autostart"; Description: "{cm:Autostart}"; GroupDescription: "{cm:Options}"
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:Options}"; Flags: unchecked

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\app\Couchpad\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Couchpad"; Filename: "{app}\{#MyAppExe}"
Name: "{autodesktop}\Couchpad"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Run]
; Con el permiso ya dado: reglas de red para que el móvil pueda entrar
Filename: "{app}\{#MyAppExe}"; Parameters: "--permitir-red 8765"; Flags: runhidden waituntilterminated
; La app se abre como el usuario normal, sin permisos de administrador
Filename: "{app}\{#MyAppExe}"; Parameters: "--ventana --autoinicio"; Flags: nowait runasoriginaluser; Tasks: autostart
Filename: "{app}\{#MyAppExe}"; Parameters: "--ventana"; Flags: nowait runasoriginaluser; Tasks: not autostart

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/IM {#MyAppExe} /F"; Flags: runhidden; RunOnceId: "kill"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""Couchpad"""; Flags: runhidden; RunOnceId: "fw1"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""Couchpad mDNS"""; Flags: runhidden; RunOnceId: "fw2"
Filename: "{sys}\reg.exe"; Parameters: "delete HKCU\Software\Microsoft\Windows\CurrentVersion\Run /v Couchpad /f"; Flags: runhidden; RunOnceId: "run"

[Code]
// Cierra cualquier Couchpad abierto (vive junto al reloj) antes de actualizar sus archivos
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  R: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/IM Couchpad.exe /F', '', SW_HIDE, ewWaitUntilTerminated, R);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/IM MandoPC.exe /F', '', SW_HIDE, ewWaitUntilTerminated, R);
  Sleep(600);
  Result := '';
end;
