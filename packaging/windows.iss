; Makes the Windows installer from dist\VoiceTools:  iscc packaging\windows.iss
[Setup]
AppId={{6E0B6C1D-6C0E-4C5B-9B8B-3E6C2F7B51A4}
AppName=Voice Tools
AppVersion=1.0.0
AppPublisher=LOSSPECTRE
AppPublisherURL=https://github.com/LOSSPECTRE/voice-tools
DefaultDirName={autopf}\Voice Tools
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=VoiceTools-Windows
UninstallDisplayIcon={app}\VoiceTools.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Files]
Source: "..\dist\VoiceTools\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Voice Tools"; Filename: "{app}\VoiceTools.exe"

[Run]
Filename: "{app}\VoiceTools.exe"; Description: "Start Voice Tools"; Flags: nowait postinstall skipifsilent
