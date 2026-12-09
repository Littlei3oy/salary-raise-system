; ตัวติดตั้งสำหรับผู้ใช้ทั่วไป (สร้างโดย GitHub Actions: ISCC /DAppVersion=1.2.3 installer\setup.iss)
; - ติดตั้งแบบไม่ต้องใช้สิทธิ์ admin (ค่าเริ่มต้นในโฟลเดอร์ของผู้ใช้) เพื่อให้ปุ่ม "อัปเดต" ในโปรแกรมเขียนทับตัวเองได้
; - เลือกที่ติดตั้งได้ในหน้าตัวติดตั้ง · สร้างไอคอนบนหน้าจอ + Start menu
; - ถอนการติดตั้งไม่ลบข้อมูล (ข้อมูลอยู่ในโฟลเดอร์ที่ผู้ใช้เลือกตอนเปิดโปรแกรมครั้งแรก)
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6F4C2B1E-5A7D-4E3B-9C1F-2D8A0B7E9F31}
AppName=ระบบคำนวณเลื่อนค่าตอบแทนพนักงานราชการ
AppVersion={#AppVersion}
AppPublisher=Littlei3oy
DefaultDirName={localappdata}\Programs\SalaryRaiseSystem
DefaultGroupName=ระบบเลื่อนค่าตอบแทน
DisableDirPage=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=salary-raise-system-setup
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\salary-raise-system.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "สร้างไอคอนบนหน้าจอ (Desktop)"; Flags: checkedonce

[Files]
Source: "..\dist\salary-raise-system.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\ระบบเลื่อนค่าตอบแทน"; Filename: "{app}\salary-raise-system.exe"
Name: "{autodesktop}\ระบบเลื่อนค่าตอบแทน"; Filename: "{app}\salary-raise-system.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\salary-raise-system.exe"; Description: "เปิดโปรแกรมเลย"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: files; Name: "{app}\salary-raise-system.exe.old"
