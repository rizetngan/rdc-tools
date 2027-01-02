#ifndef AppVersion
  #define AppVersion "2.0.0-candidate"
#endif
[Setup]
AppId={{B7514A4D-E4C3-4518-AF38-55C19573DCF3}
AppName=RDC Tools
AppVersion={#AppVersion}
AppPublisher=rizetngan
DefaultDirName={localappdata}\Programs\RDC Tools
DefaultGroupName=RDC Tools
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=no
RestartApplications=no
OutputDir=..\release
OutputBaseFilename=RDC-Tools-{#AppVersion}-windows-x64-setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\app\RDC Tools.exe
SetupLogging=yes
SetupIconFile=..\web\assets\rdc-icon.ico

[Files]
Source: "..\dist\RDC Tools\*"; DestDir: "{app}\app"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\RDC Tools"; Filename: "{app}\app\RDC Tools.exe"; WorkingDir: "{app}\app"; IconFilename: "{app}\app\RDC Tools.exe"; IconIndex: 0

; Intentionally no Run sections, no process termination or data removal.
