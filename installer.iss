; Inno Setup 6 script -> dist\NetMap-Setup.exe   (iscc installer.iss)
#define AppName "NetMap"
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{6E7B2C58-3D1A-4B52-9C0E-7A4F1D2B9E31}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=NetMap
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; per-user install by default: no admin needed. The user may switch to "all users" in the first dialog.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=dist
OutputBaseFilename=NetMap-Setup
SetupIconFile=assets\netmap.ico
UninstallDisplayIcon={app}\NetMap.exe
WizardImageFile=assets\wizard.bmp
WizardSmallImageFile=assets\wizard_small.bmp
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "autostart"; Description: "Start NetMap with Windows (tray icon only)"; GroupDescription: "Options:"; Flags: unchecked
Name: "nmap"; Description: "Open the Nmap download page after setup (optional: enables OS / service-version detection)"; GroupDescription: "Options:"; Flags: unchecked

[Files]
Source: "dist\NetMap\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\NetMap.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\NetMap.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "NetMap"; ValueData: """{app}\NetMap.exe"" --background"; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "https://nmap.org/download.html#windows"; Description: "Nmap download page"; Flags: shellexec postinstall skipifsilent; Tasks: nmap
Filename: "{app}\NetMap.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM NetMap.exe"; Flags: runhidden; RunOnceId: "KillNetMap"

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    if MsgBox('Also delete NetMap data (device database, settings)?', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(ExpandConstant('{userappdata}\NetMap'), True, True, True);
end;
