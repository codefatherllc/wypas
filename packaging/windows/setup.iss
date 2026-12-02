[Setup]
AppId={{971DED09-87FD-4528-8530-A071A22FD2FC}
AppName=Wypas Client
AppVersion={#AppVersion}
AppPublisher=The Codefather Sp. z o.o.
VersionInfoVersion={#NumericVersion}
VersionInfoDescription=Wypas Client Installer
VersionInfoCompany=The Codefather Sp. z o.o.
DefaultDirName={localappdata}\Programs\Wypas Client
DisableDirPage=yes
DefaultGroupName=Wypas Client
DisableProgramGroupPage=yes
OutputBaseFilename=wypas-setup
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=..\wypas.ico
UninstallDisplayIcon={app}\bin\wypas-client.exe
PrivilegesRequired=lowest

[InstallDelete]
Type: filesandordirs; Name: "{app}\bin"
Type: filesandordirs; Name: "{app}\runtime"

[Files]
Source: "{#BundleDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Wypas Client"; Filename: "{app}\bin\wypas-client.exe"; Parameters: """--asset-root={app}\runtime"" ""--appearance-content-origin={#ContentOrigin}"" ""--appearance-catalog={#Catalog}"""; WorkingDir: "{app}"
Name: "{userdesktop}\Wypas Client"; Filename: "{app}\bin\wypas-client.exe"; Parameters: """--asset-root={app}\runtime"" ""--appearance-content-origin={#ContentOrigin}"" ""--appearance-catalog={#Catalog}"""; WorkingDir: "{app}"

[Registry]
Root: HKCU; Subkey: "Software\Classes\{#ReplayScheme}"; ValueType: string; ValueData: "URL:Wypas Client Replay"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\{#ReplayScheme}"; ValueType: string; ValueName: "URL Protocol"
Root: HKCU; Subkey: "Software\Classes\{#ReplayScheme}\shell\open\command"; ValueType: string; ValueData: """{app}\bin\wypas-client.exe"" ""--asset-root={app}\runtime"" ""%1"" ""--appearance-content-origin={#ContentOrigin}"" ""--appearance-catalog={#Catalog}"""
