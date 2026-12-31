; Inno Setup recipe for the Windows installer. Run it through build_windows.py, which sets
; HAUL_VERSION. It installs for one person, so it needs no administrator.
#define Version GetEnv("HAUL_VERSION")

[Setup]
AppId=local.haul.app
AppName=Download Manager
AppVersion={#Version}
AppVerName=Download Manager {#Version}
AppPublisher=Innosence Digital
AppPublisherURL=https://github.com/innosencedigital/download-manager
VersionInfoVersion={#Version}
PrivilegesRequired=lowest
DefaultDirName={autopf}\Download Manager
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
SetupIconFile=packaging\icon.ico
UninstallDisplayIcon={app}\Download Manager.exe
WizardStyle=modern
SourceDir=..
OutputDir=dist
OutputBaseFilename=Download-Manager-{#Version}-setup
; An open copy is asked to end the way it is when Windows shuts down, so it saves first.
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: desktop; Description: "Add an icon to the desktop"; Flags: unchecked

[InstallDelete]
; Files from the version being replaced, which the new one may not have.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\Download Manager\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Download Manager"; Filename: "{app}\Download Manager.exe"
Name: "{autodesktop}\Download Manager"; Filename: "{app}\Download Manager.exe"; Tasks: desktop

[Run]
Filename: "{app}\Download Manager.exe"; Description: "Open Download Manager"; Flags: nowait postinstall skipifsilent

[Code]
function InitializeUninstall(): Boolean;
begin
  Result := not CheckForMutexes('DownloadManagerIsOpen');
  if not Result then
    SuppressibleMsgBox('Download Manager is open. Right-click its icon beside the clock, choose ' +
      'Quit Download Manager, then uninstall it again.', mbError, MB_OK, IDOK);
end;
