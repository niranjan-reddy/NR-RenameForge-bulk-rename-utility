#define AppName "RenameForge"
#define AppVersion "1.0.0"
#define RepoRoot AddBackslash(SourcePath) + "..\.."

[Setup]
AppId={{A7E74CE4-44B7-4F29-9B9E-8EACB0DF0A42}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\RenameForge
DefaultGroupName={#AppName}
OutputDir=..\..\dist\installer
OutputBaseFilename=RenameForge-Setup-v{#AppVersion}
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=lowest
UninstallDisplayIcon={app}\RenameForge.exe
LicenseFile=..\..\EULA.md
WizardStyle=modern
Compression=lzma2
SolidCompression=yes

[Files]
Source: "{#RepoRoot}\dist\RenameForge\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#RepoRoot}\EULA.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#RepoRoot}\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#RepoRoot}\build\windows\renameforge.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\RenameForge"; Filename: "{app}\RenameForge.exe"; IconFilename: "{app}\renameforge.ico"

[Tasks]
Name: "explorercontext"; Description: "Add Bulk Rename with RenameForge to Windows Explorer"; GroupDescription: "Windows Explorer integration:"; Flags: unchecked

[Registry]
Root: HKCU; Subkey: "Software\Classes\Directory\shell\RenameForge"; ValueType: string; ValueName: ""; ValueData: "Bulk Rename with RenameForge"; Tasks: explorercontext; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Directory\shell\RenameForge\command"; ValueType: string; ValueName: ""; ValueData: """{app}\RenameForge.exe"" ""%1"""; Tasks: explorercontext; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Directory\Background\shell\RenameForge"; ValueType: string; ValueName: ""; ValueData: "Bulk Rename with RenameForge"; Tasks: explorercontext; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\Directory\Background\shell\RenameForge\command"; ValueType: string; ValueName: ""; ValueData: """{app}\RenameForge.exe"" ""%V"""; Tasks: explorercontext; Flags: uninsdeletekey

[Code]
function InitializeSetup(): Boolean;
begin
  Result := True;
  if WizardSilent and (Lowercase(ExpandConstant('{param:ACCEPTEULA|no}')) <> 'yes') then
  begin
    Log('Silent setup requires /ACCEPTEULA=yes to confirm the EULA.');
    Result := False;
  end;
end;