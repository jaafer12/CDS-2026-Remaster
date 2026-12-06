; Conflict: Desert Storm 1 & 2 - 2026 Remaster installer.
; Built by build_installer.ps1, which passes AppVersion and writes whats_new.txt.
; The same AppId every release, so a new setup updates the existing install in place.

#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
#define Root ".."
#define Games "Conflict.Desert.Storm.the two part.(1+2).pc"

[Setup]
AppId={{6E1B6B0A-6C2D-4D7E-9B8E-CD5202602026}
AppName=Conflict: Desert Storm 1 & 2 - 2026
AppVersion={#AppVersion}
AppVerName=Conflict: Desert Storm 1 & 2 - 2026 v{#AppVersion}
VersionInfoVersion={#AppVersion}
AppPublisher=CDS 2026 Remaster
DefaultDirName={sd}\Games\Conflict Desert Storm 2026
DefaultGroupName=Conflict Desert Storm 2026
DisableProgramGroupPage=yes
UsePreviousAppDir=yes
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=Output
OutputBaseFilename=CDS_2026_Setup_v{#AppVersion}
SetupIconFile={#Root}\launcher_assets\cds_2026.ico
UninstallDisplayIcon={app}\CDS_Launcher.exe
InfoBeforeFile=whats_new.txt
WizardStyle=modern
Compression=lzma2/fast
SolidCompression=no
LZMANumBlockThreads=4
; The game is ~2.3 GB; one setup exe cannot hold that, so data goes into setup-N.bin files next to it.
DiskSpanning=yes
; Under 2 GB per file so each .bin can be a GitHub release attachment.
DiskSliceSize=1900000000
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "arabic"; MessagesFile: "compiler:Languages\Arabic.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "إنشاء اختصار على سطح المكتب"; GroupDescription: "اختصارات:"
Name: "lanfw"; Description: "فتح الجدار الناري للعب الجماعي على الشبكة المحلية (الجزء الأول)"; GroupDescription: "اللعب الجماعي:"
Name: "directplay"; Description: "تفعيل DirectPlay في Windows (يحتاجه اللعب الجماعي)"; GroupDescription: "اللعب الجماعي:"

[Dirs]
; The games and the launcher write configs next to themselves.
Name: "{app}"; Permissions: users-modify
Name: "{app}\launcher_assets\save_backups"; Permissions: users-modify
Name: "{app}\launcher_assets\screenshots"; Permissions: users-modify

[InstallDelete]
; Part 2 videos: the build ships the HD set live in Data\FMV and the originals in FMV_Original.
; Clear a leftover FMV_HD from an earlier install where the user had switched HD off, so no third copy stays.
Type: filesandordirs; Name: "{app}\{#Games}\Conflict Desert Storm II Back to Baghdad\Data\FMV_HD"

[Files]
Source: "build\dist\CDS_Launcher\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Root}\whats_new.json"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Root}\CDS_2026_Launcher.pyw"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Root}\launcher_assets\*"; DestDir: "{app}\launcher_assets"; \
  Excludes: "save_backups,screenshots,safe_mode_backup_*,__pycache__,launcher_config.json,*.done,cds2_stream_start.pyw"; \
  Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Root}\remake_3d\*"; DestDir: "{app}\remake_3d"; Excludes: "__pycache__"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist
Source: "{#Root}\{#Games}\*"; DestDir: "{app}\{#Games}"; \
  Excludes: "*.log,uninstall.exe,\Conflict Desert Storm II Back to Baghdad\Uninstall"; \
  Flags: ignoreversion recursesubdirs createallsubdirs

[Registry]
; Detail settings both games read (32-bit HKLM view). ResolutionIndex is left out: it indexes
; the display-mode list of the machine it was saved on.
Root: HKLM32; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Device Settings"; Flags: uninsdeletekey
Root: HKLM32; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Device Settings"; ValueType: dword; ValueName: "AdapterIndex"; ValueData: 0
Root: HKLM32; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Device Settings"; ValueType: dword; ValueName: "Shadows"; ValueData: 1
Root: HKLM32; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Device Settings"; ValueType: dword; ValueName: "VShaders"; ValueData: 1
Root: HKLM32; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Device Settings"; ValueType: dword; ValueName: "DrawDistance"; ValueData: 0
Root: HKLM32; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Device Settings"; ValueType: dword; ValueName: "TextureResolution"; ValueData: 0
Root: HKLM32; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Device Settings"; ValueType: dword; ValueName: "ShrubLevel"; ValueData: 0
Root: HKLM32; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Device Settings"; ValueType: dword; ValueName: "DetailTextures"; ValueData: 1
Root: HKLM32; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Device Settings"; ValueType: dword; ValueName: "Decals"; ValueData: 1
Root: HKLM32; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Device Settings"; ValueType: dword; ValueName: "EnvironmentMaps"; ValueData: 1
Root: HKLM32; Subkey: "SOFTWARE\SCi Games\CDS II\Device Settings"; Flags: uninsdeletekey
Root: HKLM32; Subkey: "SOFTWARE\SCi Games\CDS II\Device Settings"; ValueType: dword; ValueName: "AdapterIndex"; ValueData: 0
Root: HKLM32; Subkey: "SOFTWARE\SCi Games\CDS II\Device Settings"; ValueType: dword; ValueName: "Shadows"; ValueData: 1
Root: HKLM32; Subkey: "SOFTWARE\SCi Games\CDS II\Device Settings"; ValueType: dword; ValueName: "VShaders"; ValueData: 1
Root: HKLM32; Subkey: "SOFTWARE\SCi Games\CDS II\Device Settings"; ValueType: dword; ValueName: "DetailTextures"; ValueData: 1
Root: HKLM32; Subkey: "SOFTWARE\SCi Games\CDS II\Device Settings"; ValueType: dword; ValueName: "Decals"; ValueData: 1
Root: HKLM32; Subkey: "SOFTWARE\SCi Games\CDS II\Device Settings"; ValueType: dword; ValueName: "EnvironmentMaps"; ValueData: 1
Root: HKLM32; Subkey: "SOFTWARE\SCi Games\CDS II\Device Settings"; ValueType: dword; ValueName: "ShrubLevel"; ValueData: 0
Root: HKLM32; Subkey: "SOFTWARE\SCi Games\CDS II\Device Settings"; ValueType: dword; ValueName: "DrawDistance"; ValueData: 0
Root: HKLM32; Subkey: "SOFTWARE\SCi Games\CDS II\Device Settings"; ValueType: dword; ValueName: "TextureResolution"; ValueData: 0
; DesertStormFix 3.0 settings for part 1 (only written if absent, so updates keep the player's choices).
Root: HKCU; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Enhancements"; ValueType: dword; ValueName: "HudScaling"; ValueData: 1; Flags: createvalueifdoesntexist
Root: HKCU; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Enhancements"; ValueType: dword; ValueName: "HudScalePercent"; ValueData: 100; Flags: createvalueifdoesntexist
Root: HKCU; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Enhancements"; ValueType: dword; ValueName: "Controller"; ValueData: 1; Flags: createvalueifdoesntexist
Root: HKCU; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Enhancements"; ValueType: dword; ValueName: "PadDeadzone"; ValueData: 15; Flags: createvalueifdoesntexist
Root: HKCU; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Enhancements"; ValueType: dword; ValueName: "FpsCap"; ValueData: 60; Flags: createvalueifdoesntexist
Root: HKCU; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Enhancements"; ValueType: dword; ValueName: "FpsCapToRefresh"; ValueData: 0; Flags: createvalueifdoesntexist
Root: HKCU; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Enhancements"; ValueType: dword; ValueName: "DisplayMode"; ValueData: 2; Flags: createvalueifdoesntexist
Root: HKCU; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Enhancements"; ValueType: dword; ValueName: "SkipIntro"; ValueData: 1; Flags: createvalueifdoesntexist
Root: HKCU; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Enhancements"; ValueType: dword; ValueName: "SkipCutscenes"; ValueData: 0; Flags: createvalueifdoesntexist
Root: HKCU; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Enhancements"; ValueType: dword; ValueName: "Antialiasing"; ValueData: 2; Flags: createvalueifdoesntexist
Root: HKCU; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Enhancements"; ValueType: dword; ValueName: "Anisotropy"; ValueData: 16; Flags: createvalueifdoesntexist
Root: HKCU; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Enhancements"; ValueType: dword; ValueName: "MouseAcceleration"; ValueData: 0; Flags: createvalueifdoesntexist
Root: HKCU; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Enhancements"; ValueType: dword; ValueName: "VSync"; ValueData: 1; Flags: createvalueifdoesntexist
Root: HKCU; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Enhancements"; ValueType: dword; ValueName: "PerfOverlay"; ValueData: 0; Flags: createvalueifdoesntexist
Root: HKCU; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Enhancements"; ValueType: dword; ValueName: "DiscordPresence"; ValueData: 0; Flags: createvalueifdoesntexist
Root: HKCU; Subkey: "SOFTWARE\Pivotal Games\Conflict Desert Storm\Enhancements"; ValueType: dword; ValueName: "Widescreen"; ValueData: 1; Flags: createvalueifdoesntexist

[Icons]
Name: "{group}\Conflict Desert Storm 2026"; Filename: "{app}\CDS_Launcher.exe"; WorkingDir: "{app}"
Name: "{group}\إلغاء التثبيت"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Conflict Desert Storm 2026"; Filename: "{app}\CDS_Launcher.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\launcher_assets\cds1_lan_firewall.ps1"""; \
  StatusMsg: "فتح الجدار الناري للشبكة المحلية..."; Flags: runhidden waituntilterminated; Tasks: lanfw
Filename: "dism.exe"; Parameters: "/online /enable-feature /featurename:DirectPlay /all /norestart"; \
  StatusMsg: "تفعيل DirectPlay..."; Flags: runhidden waituntilterminated; Tasks: directplay
Filename: "{app}\CDS_Launcher.exe"; Description: "تشغيل أداة اللعبة الآن"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -Command ""Get-NetFirewallRule -DisplayName 'Conflict Desert Storm 1 - LAN Co-op*' -ErrorAction SilentlyContinue | Remove-NetFirewallRule"""; \
  Flags: runhidden; RunOnceId: "RemoveCdsFirewall"

[UninstallDelete]
Type: files; Name: "{app}\launcher_assets\cds1_lan_firewall.done"

[Code]
// The launcher window is an Edge WebView2 page; warn if the runtime is missing.
function WebView2Installed(): Boolean;
var v: String;
begin
  Result :=
    RegQueryStringValue(HKLM32, 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', v) or
    RegQueryStringValue(HKCU, 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', v);
  Result := Result and (v <> '') and (v <> '0.0.0.0');
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and not WebView2Installed() then
    MsgBox('أداة اللعبة تحتاج Microsoft Edge WebView2 Runtime، وهو غير مثبّت على هذا الجهاز.' + #13#10 +
      'نزّله مجانًا من موقع Microsoft (ابحث عن: WebView2 Runtime) ثم شغّل الأداة.', mbInformation, MB_OK);
end;
