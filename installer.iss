; Inno Setup script – tạo bộ cài DamBTCT_Setup_x.y.z.exe
#define AppName "DamBTCT"
#define AppVer "0.7.0"

[Setup]
AppId={{8F3C2A51-7B1D-4E2A-9C55-DA6B7E1C0A11}
AppName={#AppName}
AppVersion={#AppVer}
AppVerName={#AppName} {#AppVer}
AppPublisher=DamBTCT (mã nguồn mở, miễn phí)
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=Output
OutputBaseFilename=DamBTCT_Setup_{#AppVer}
SetupIconFile=assets\app.ico
UninstallDisplayIcon={app}\DamBTCT.exe
LicenseFile=DIEU_KHOAN.txt
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
ArchitecturesAllowed=x64compatible

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Tạo biểu tượng ngoài Desktop"; GroupDescription: "Biểu tượng:"

[Files]
Source: "dist\DamBTCT\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "examples\*"; DestDir: "{app}\examples"; Flags: ignoreversion skipifsourcedoesntexist

[Icons]
Name: "{group}\DamBTCT – Tính dầm, cột, sàn BTCT"; Filename: "{app}\DamBTCT.exe"
Name: "{group}\Gỡ cài đặt DamBTCT"; Filename: "{uninstallexe}"
Name: "{autodesktop}\DamBTCT"; Filename: "{app}\DamBTCT.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\DamBTCT.exe"; Description: "Mở DamBTCT"; Flags: nowait postinstall skipifsilent
