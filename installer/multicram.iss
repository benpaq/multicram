; Multicram installer (Inno Setup 6). Built by .github/workflows/build.yml:
;   iscc installer\multicram.iss /DAppBuild=<run number>
; Installs per-user (no admin prompt) to %LOCALAPPDATA%\Programs\Multicram.
; The in-app updater runs this silently, and it reopens Multicram when it's done.

#ifndef AppBuild
  #define AppBuild "0"
#endif

[Setup]
AppId={{6E3C2B7A-9D41-4F2E-B0C8-5A1D7F3E9C21}
AppName=Multicram
AppVersion=build {#AppBuild}
AppVerName=Multicram build {#AppBuild}
AppPublisher=armeniabot
AppPublisherURL=https://downloads.armeniabot.com
DefaultDirName={localappdata}\Programs\Multicram
DisableDirPage=yes
DisableProgramGroupPage=yes
DefaultGroupName=Multicram
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Multicram-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no
UninstallDisplayIcon={app}\Multicram.exe

[Tasks]
Name: "desktopicon"; Description: "Make a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\Multicram\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; the OBS plugin; Multicram copies it into OBS's plugin folder itself (and keeps it up to date)
Source: "..\obs-plugin-pkg\multicram-obs\*"; DestDir: "{app}\obs-plugin\multicram-obs"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist

[InstallDelete]
; old program files from the previous build (your settings .json files are kept)
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\Multicram"; Filename: "{app}\Multicram.exe"
Name: "{autodesktop}\Multicram"; Filename: "{app}\Multicram.exe"; Tasks: desktopicon

[Run]
; also runs after a silent in-app update, so Multicram reopens by itself
Filename: "{app}\Multicram.exe"; Parameters: "--after-update"; Description: "Open Multicram"; Flags: nowait postinstall
