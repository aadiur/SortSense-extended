; SortSense — Inno Setup Script
; Professional Windows Desktop Installer with Per-User Installation and Data Safety

#define MyAppName "SortSense"
; Pass the version from app/__init__.py: ISCC /DMyAppVersion=1.1.0 installer\sortsense.iss
#ifndef MyAppVersion
  #error Pass the version, for example /DMyAppVersion=1.1.0
#endif
#define MyAppPublisher "SortSense Team"
#define MyAppURL "https://github.com/aadiur/sortsense-extended"
#define MyAppExeName "SortSense.exe"

[Setup]
AppId={{5C1D8213-9E4B-4E38-A32B-975F78DE26A1}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
; No licence page: the MIT licence asks nothing of the person who uses the program. It is installed with it.
VersionInfoVersion={#MyAppVersion}
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}
VersionInfoDescription={#MyAppName} Setup
OutputDir=..\dist
; No version in the name, so a link to the latest release never changes
OutputBaseFilename=SortSense-Setup
SetupIconFile=..\assets\icon.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\SortSense\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\_internal\assets\icon.ico"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon; IconFilename: "{app}\_internal\assets\icon.ico"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
; An update started by SortSense itself opens it again when the user chose to restart
Filename: "{app}\{#MyAppExeName}"; Flags: nowait; Check: OpenAgain

[UninstallDelete]
; Clean up any logs or transient caches created inside the installation directory itself
Type: filesandordirs; Name: "{app}\__pycache__"

; NOTE ON DATA PRESERVATION:
; User configuration, rules, operation history, and state stored in %USERPROFILE%\.sortsense
; are intentionally NOT listed here and are preserved across uninstallation and reinstallation.

[Code]
function OpenAgain: Boolean;
begin
  Result := ExpandConstant('{param:RELAUNCH|0}') = '1';
end;

{ SortSense starts its update just before it closes: wait until its program file is free }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Tries: Integer;
  Program_: String;
  Handle: TFileStream;
begin
  Result := '';
  Program_ := ExpandConstant('{app}\{#MyAppExeName}');
  if not WizardSilent or not FileExists(Program_) then
    Exit;
  for Tries := 1 to 120 do
  begin
    try
      Handle := TFileStream.Create(Program_, fmOpenReadWrite or fmShareExclusive);
      Handle.Free;
      Exit;
    except
      Sleep(250);
    end;
  end;
end;
