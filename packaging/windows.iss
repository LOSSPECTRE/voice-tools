; Makes the Windows installer from dist\RagnarokOS:  iscc packaging\windows.iss
[Setup]
AppId={{6E0B6C1D-6C0E-4C5B-9B8B-3E6C2F7B51A4}
AppName=Ragnarok OS
AppVersion=1.5.0
AppPublisher=LOSSPECTRE
AppPublisherURL=https://github.com/LOSSPECTRE/voice-tools
DefaultDirName={autopf}\Ragnarok OS
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=RagnarokOS-Windows
UninstallDisplayIcon={app}\RagnarokOS.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Files]
Source: "..\dist\RagnarokOS\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

; Versions before 1.4 were called Voice Tools
[InstallDelete]
Type: files; Name: "{autoprograms}\Voice Tools.lnk"
Type: files; Name: "{app}\VoiceTools.exe"

[Icons]
Name: "{autoprograms}\Ragnarok OS"; Filename: "{app}\RagnarokOS.exe"

[Run]
Filename: "{app}\RagnarokOS.exe"; Description: "Start Ragnarok OS"; Flags: nowait postinstall skipifsilent
