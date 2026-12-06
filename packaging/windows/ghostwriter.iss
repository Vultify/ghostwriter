; Ghostwriter-Setup.exe: installs Ghostwriter for the current user, with no admin prompt, into
; %LOCALAPPDATA%\Programs\Ghostwriter. Build it with scripts\build_setup.ps1, which gathers the files into a staging
; folder (Python, the exact tested packages, Ghostwriter, and whisper.cpp) and passes AppVersion, Stage, and Output.
;
; My own files (settings, dictionary, history, logs) live in %APPDATA%\Ghostwriter, outside the program folder, so an
; update can replace the whole program folder. Ghostwriter knows it was installed this way from the .setup-install
; file in its folder (paths.SETUP_MARKER).
;
; Check for updates runs the new setup with /VERYSILENT, and the setup then starts Ghostwriter again in the tray.

#ifndef AppVersion
  #error Build this with scripts\build_setup.ps1
#endif

#define AppName "Ghostwriter"
#define Python "{app}\python\pythonw.exe"
#define Icon "{app}\ghostwriter\assets\ghostwriter.ico"

[Setup]
; Never change the AppId: it's how an update finds the copy it replaces, and how Installed apps knows it.
AppId={{31513E12-0280-4836-8A04-1B190AA8ABCE}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Vultify
AppPublisherURL=https://github.com/Vultify/ghostwriter
AppSupportURL=https://github.com/Vultify/ghostwriter/issues
AppUpdatesURL=https://github.com/Vultify/ghostwriter/releases
VersionInfoVersion={#AppVersion}
VersionInfoProductName={#AppName}
VersionInfoDescription={#AppName} setup
VersionInfoCopyright=Vultify
; Per user, so there's no admin prompt, and {autopf} is %LOCALAPPDATA%\Programs.
PrivilegesRequired=lowest
DefaultDirName={autopf}\{#AppName}
; No folder page: Uninstall removes the whole program folder, so it must never be one people picked, like Documents.
DisableDirPage=yes
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#Output}
OutputBaseFilename={#AppName}-Setup
SetupIconFile={#Stage}\ghostwriter\assets\ghostwriter.ico
UninstallDisplayIcon={#Icon}
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; The [Code] below closes Ghostwriter itself, since Windows' own way of closing apps doesn't reach a tray app.
CloseApplications=no
RestartApplications=no

[InstallDelete]
; The old version's program files go first, so nothing a newer version dropped is left behind to be loaded.
Type: filesandordirs; Name: "{app}\ghostwriter"
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\.whisper-cpp"

[Files]
Source: "{#Stage}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{#Python}"; Parameters: "-m ghostwriter"; WorkingDir: "{app}"; \
  IconFilename: "{#Icon}"; Comment: "Ghostwriter: local dictation"
; Start with Windows is Ghostwriter's own setting (windows/shortcuts.py). When it's on, the shortcut is made again,
; so one left by an older copy points at this one.
Name: "{userstartup}\{#AppName}"; Filename: "{#Python}"; Parameters: "-m ghostwriter --tray"; WorkingDir: "{app}"; \
  IconFilename: "{#Icon}"; Comment: "Ghostwriter: local dictation"; Check: StartsWithWindows

[Run]
Filename: "{#Python}"; Parameters: "-m ghostwriter"; WorkingDir: "{app}"; Description: "Start Ghostwriter"; \
  Flags: postinstall nowait skipifsilent
; An update from Check for updates runs silently: Ghostwriter starts again in the tray, without its window.
Filename: "{#Python}"; Parameters: "-m ghostwriter --tray"; WorkingDir: "{app}"; Flags: nowait; Check: WizardSilent

[UninstallDelete]
Type: files; Name: "{userstartup}\{#AppName}.lnk"
; Anything Ghostwriter wrote in its program folder while it ran, like Python's compiled files.
Type: filesandordirs; Name: "{app}"

[Code]
var
  StartedWithWindows: Boolean;

{ Closes every program running from this folder: Ghostwriter, its app window, and its speech engine. }
procedure CloseProgramsIn(Folder: String);
var
  Quoted, Command: String;
  ResultCode: Integer;
begin
  Quoted := AddBackslash(Folder);
  StringChangeEx(Quoted, '''', '''''', True);  { a folder like O'Brien's, for PowerShell's quotes }
  Command := '-NoProfile -NonInteractive -Command "$folder = ''' + Quoted + '''; ' +
    'Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and ' +
    '$_.ExecutablePath.StartsWith($folder, [StringComparison]::OrdinalIgnoreCase) } | ' +
    'ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"';
  Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'), Command, '', SW_HIDE,
    ewWaitUntilTerminated, ResultCode);
end;

function StartsWithWindows: Boolean;
begin
  Result := StartedWithWindows;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  { Uninstall removes the whole program folder, so it must be this one, never one picked with /DIR= like Documents. }
  if CompareText(RemoveBackslash(ExpandConstant('{app}')), ExpandConstant('{autopf}\{#AppName}')) <> 0 then
  begin
    Result := '{#AppName} installs only in ' + ExpandConstant('{autopf}\{#AppName}') + '.';
    Exit;
  end;
  StartedWithWindows := FileExists(ExpandConstant('{userstartup}\{#AppName}.lnk'));
  CloseProgramsIn(ExpandConstant('{app}'));
  { A copy from the old one-line install, unless it's someone's own git checkout. The new copy moves my files out of
    that folder when it starts. }
  if not DirExists(ExpandConstant('{%USERPROFILE}\{#AppName}\.git')) then
    CloseProgramsIn(ExpandConstant('{%USERPROFILE}\{#AppName}'));
  Result := '';
end;

function InitializeUninstall: Boolean;
begin
  CloseProgramsIn(ExpandConstant('{app}'));
  Result := True;
end;

{ Where the Hugging Face library keeps the downloaded speech models, the way it decides it. }
function ModelCache: String;
begin
  Result := GetEnv('HF_HUB_CACHE');
  if Result = '' then
  begin
    Result := GetEnv('HF_HOME');
    if Result = '' then
      Result := ExpandConstant('{%USERPROFILE}\.cache\huggingface');
    Result := AddBackslash(Result) + 'hub';
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  UserFiles: String;
begin
  if CurUninstallStep <> usPostUninstall then
    Exit;
  UserFiles := ExpandConstant('{userappdata}\{#AppName}');
  { No by default, and always no for a silent uninstall, so nothing personal is lost without a clear yes. }
  if SuppressibleMsgBox('Also remove your Ghostwriter files? That''s your settings, dictionary, and dictation ' +
      'history, plus the downloaded speech model.' + #13#10#13#10 +
      'Choose No to keep them for a later install.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
  begin
    DelTree(UserFiles, True, True, True);
    { The speech models (paths.MODELS_DIR), and ones versions before 2.0.0 left in the Hugging Face cache. }
    DelTree(ExpandConstant('{localappdata}\{#AppName}'), True, True, True);
    DelTree(AddBackslash(ModelCache) + 'models--ggerganov--whisper.cpp', True, True, True);
    DelTree(AddBackslash(ModelCache) + 'models--ggml-org--whisper-vad', True, True, True);
  end;
end;
