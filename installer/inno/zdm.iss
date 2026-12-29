; ZOD Download Manager 2.0 (Polyglot Edition) — Inno Setup 6 Installer Script
; Supports English + Arabic UI, optional bundled Python Embeddable, Chrome/Edge Native Messaging, and PATH.

#define MyAppName "ZOD Download Manager"
#define MyAppVersion "3.0.0"
#define MyAppPublisher "ZOD Software"
#define MyAppExeName "ZDM.exe"

[Setup]
AppId={{8F5E9C2A-3D41-4A1E-9B72-7C1D42E90A10}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\..\dist\installer
OutputBaseFilename=ZDM-Setup-{#MyAppVersion}
SetupIconFile=..\..\assets\zdm.ico
UninstallDisplayIcon={app}\assets\zdm.ico
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
ChangesEnvironment=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "arabic";  MessagesFile: "compiler:Languages\Arabic.isl"

[Tasks]
Name: "desktopicon";    Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "startup";        Description: "Start {#MyAppName} automatically with Windows"; GroupDescription: "Startup options"; Flags: unchecked
Name: "nativebrowser";  Description: "Register Native Messaging Host for Chrome, Edge & Firefox"; GroupDescription: "Browser Integration"
Name: "addpath";        Description: "Add zdm-core to user PATH"; GroupDescription: "Command-line tools"; Flags: unchecked

[Files]
Source: "..\..\dist\windows\ZDM.exe";               DestDir: "{app}";                  Flags: ignoreversion skipifsourcedoesntexist
Source: "..\..\dist\windows\bin\zdm-core.exe";      DestDir: "{app}\bin";              Flags: ignoreversion
Source: "..\..\dist\windows\bin\zdm-desktop.exe";   DestDir: "{app}\bin";              Flags: ignoreversion skipifsourcedoesntexist
Source: "..\..\dist\windows\bin\WebView2Loader.dll"; DestDir: "{app}\bin";             Flags: ignoreversion skipifsourcedoesntexist
Source: "..\..\dist\windows\python-embed\*";        DestDir: "{app}\python-embed";     Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist
Source: "..\..\dist\windows\backend-python\*";      DestDir: "{app}\backend-python";   Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\dist\windows\frontend-web\*";        DestDir: "{app}\frontend-web";     Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\dist\windows\plugins\*";             DestDir: "{app}\plugins";          Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\dist\windows\extensions\*";          DestDir: "{app}\extensions";       Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\dist\windows\extension-js\*";        DestDir: "{app}\extension-js";     Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\dist\windows\native-messaging\*";    DestDir: "{app}\native-messaging"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\dist\windows\assets\*";              DestDir: "{app}\assets";           Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\README.md";                          DestDir: "{app}";                  Flags: ignoreversion isreadme

[Icons]
Name: "{group}\{#MyAppName}";                     Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\assets\zdm.ico"
Name: "{group}\Uninstall {#MyAppName}";           Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}";               Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\assets\zdm.ico"; Tasks: desktopicon
Name: "{userstartup}\{#MyAppName}";               Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\assets\zdm.ico"; Tasks: startup

[Registry]
Root: HKCU; Subkey: "Environment"; ValueType: expandsz; ValueName: "Path"; ValueData: "{olddata};{app}\bin"; Tasks: addpath; Check: NeedsAddPath(ExpandConstant('{app}\bin'))
Root: HKCU; Subkey: "Software\Google\Chrome\NativeMessagingHosts\com.zod.zdm"; ValueType: string; ValueData: "{app}\native-messaging\com.zod.zdm.json"; Flags: uninsdeletekey; Tasks: nativebrowser
Root: HKCU; Subkey: "Software\Microsoft\Edge\NativeMessagingHosts\com.zod.zdm"; ValueType: string; ValueData: "{app}\native-messaging\com.zod.zdm.json"; Flags: uninsdeletekey; Tasks: nativebrowser
Root: HKCU; Subkey: "Software\Mozilla\NativeMessagingHosts\com.zod.zdm"; ValueType: string; ValueData: "{app}\native-messaging\com.zod.zdm.firefox.json"; Flags: uninsdeletekey; Tasks: nativebrowser

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent skipifdoesntexist

[UninstallDelete]
Type: filesandordirs; Name: "{app}\backend-python\__pycache__"

[Code]
function NeedsAddPath(Param: string): boolean;
var
  OrigPath: string;
begin
  if not RegQueryStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', OrigPath) then
  begin
    Result := True;
    exit;
  end;
  Result := Pos(';' + UpperCase(Param) + ';', ';' + UpperCase(OrigPath) + ';') = 0;
end;

procedure StopRunningZdm();
var
  ResultCode: Integer;
begin
  Exec('taskkill.exe', '/IM ZDM.exe /F', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Exec('taskkill.exe', '/IM zdm-desktop.exe /F', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Exec('taskkill.exe', '/IM zdm-core.exe /F', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;

function InitializeSetup(): Boolean;
begin
  StopRunningZdm();
  Result := True;
end;

function InitializeUninstall(): Boolean;
begin
  StopRunningZdm();
  Result := True;
end;
