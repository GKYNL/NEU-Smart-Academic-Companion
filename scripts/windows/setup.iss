#ifndef AppVersion
  #error AppVersion must be provided by build_installer.py
#endif
#ifndef RuntimeDir
  #error RuntimeDir must point to the frozen NEUCompanion folder
#endif
#ifndef ProjectDir
  #error ProjectDir must point to the source folder
#endif
#ifndef OutputDir
  #error OutputDir must point to the output folder
#endif

[Setup]
AppId={{C423FC01-01B8-47BD-A554-19D1355F7E56}
AppName=NEU Smart Academic Companion
AppVersion={#AppVersion}
AppPublisher=NEU Companion Student Project
AppCopyright=Unofficial student project
DefaultDirName={localappdata}\Programs\NEUCompanion
DisableDirPage=yes
DefaultGroupName=NEU Companion
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
UninstallDisplayIcon={app}\NEUCompanion.exe
UninstallDisplayName=NEU Smart Academic Companion
SetupIconFile={#ProjectDir}\assets\app.ico
OutputDir={#OutputDir}
OutputBaseFilename=NEUCompanion-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
WizardSizePercent=110
SetupLogging=yes
CloseApplications=yes
CloseApplicationsFilter=*.exe,*.dll
RestartApplications=no
AppMutex=NEUCompanion.GUI
Uninstallable=yes
ChangesAssociations=yes

[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
turkish.DesktopIcon=Masaüstüne kısayol oluştur
turkish.LaunchApp=NEU Companion'ı aç
english.DesktopIcon=Create a desktop shortcut
english.LaunchApp=Open NEU Companion

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopIcon}"; Flags: unchecked

[Files]
Source: "{#RuntimeDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#RuntimeDir}\..\THIRD_PARTY_NOTICES.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#RuntimeDir}\..\licenses\*"; DestDir: "{app}\licenses"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\NEU Companion"; Filename: "{app}\NEUCompanion.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\NEU Companion"; Filename: "{app}\NEUCompanion.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\NEUCompanion.exe"; Description: "{cm:LaunchApp}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{app}\NEUCompanion.exe"; Parameters: "--uninstall-cleanup"; RunOnceId: "RemoveOwnIntegration"; Flags: runhidden waituntilterminated skipifdoesntexist

; SQLite and personal settings live outside {app}; uninstall never removes them.
