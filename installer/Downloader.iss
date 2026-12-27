; Instalador local de in-sesh-downloader (Inno Setup 6, gratis).
; Compilar:  .\installer\build-installer.ps1   (baja uv y ffmpeg, compila el plugin y arma el .exe)
;
; Qué instala:
;   in-sesh-downloader.vst3            -> C:\Program Files\Common Files\VST3\
;   motor (Python, sin .venv)  -> %LOCALAPPDATA%\in-sesh-downloader\engine\
;   uv.exe                     -> %LOCALAPPDATA%\in-sesh-downloader\
;   ffmpeg.exe / ffprobe.exe   -> %LOCALAPPDATA%\in-sesh-downloader\ffmpeg\bin\
;   in-sesh-downloader.exe (Standalone)-> %LOCALAPPDATA%\in-sesh-downloader\  + acceso directo
; Al desinstalar NO se tocan las descargas del usuario.

#define AppName "in-sesh-downloader"
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
#define Root ".."
; Python del motor: versión exacta (ver [Run]).
#define PythonVersion "3.14.7"
#define UvSync '""{app}\uv.exe"" sync --project ""{app}\engine"" --no-dev --frozen --managed-python --python ' + PythonVersion
#define Artefacts Root + "\plugin\build-dist\Downloader_artefacts\Release"

[Setup]
AppId={{6E3C2F5A-9B1D-4C8E-A7F2-D0E5B4C3A291}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppName}
DefaultDirName={localappdata}\{#AppName}
DisableDirPage=yes
DisableProgramGroupPage=yes
; El VST3 va en Common Files: hace falta admin. El resto queda en la carpeta del usuario.
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=output
OutputBaseFilename=in-sesh-downloader-{#AppVersion}-setup
SetupIconFile={#Root}\assets\downloader.ico
UninstallDisplayIcon={app}\in-sesh-downloader.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Acceso directo a la app Standalone en el escritorio"; Flags: unchecked

[Files]
; Plugin
Source: "{#Artefacts}\VST3\in-sesh-downloader.vst3\*"; DestDir: "{commoncf64}\VST3\in-sesh-downloader.vst3"; \
  Flags: ignoreversion recursesubdirs createallsubdirs
; App Standalone
Source: "{#Artefacts}\Standalone\in-sesh-downloader.exe"; DestDir: "{app}"; Flags: ignoreversion
; Motor (sin entorno virtual ni cachés: se arma en la PC con uv)
Source: "{#Root}\engine\pyproject.toml"; DestDir: "{app}\engine"; Flags: ignoreversion
Source: "{#Root}\engine\uv.lock"; DestDir: "{app}\engine"; Flags: ignoreversion
Source: "{#Root}\engine\README.md"; DestDir: "{app}\engine"; Flags: ignoreversion
Source: "{#Root}\engine\.env.example"; DestDir: "{app}\engine"; Flags: ignoreversion
Source: "{#Root}\engine\src\*"; DestDir: "{app}\engine\src"; \
  Excludes: "__pycache__,*.pyc"; Flags: ignoreversion recursesubdirs createallsubdirs
; Licencias
Source: "{#Root}\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion
Source: "{#Root}\docs\LICENCIAS.md"; DestDir: "{app}"; Flags: ignoreversion
; Herramientas (las baja build-installer.ps1 a installer\deps)
Source: "deps\uv.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "deps\ffmpeg\bin\ffmpeg.exe"; DestDir: "{app}\ffmpeg\bin"; Flags: ignoreversion
Source: "deps\ffmpeg\bin\ffprobe.exe"; DestDir: "{app}\ffmpeg\bin"; Flags: ignoreversion
Source: "deps\ffmpeg\LICENSE.txt"; DestDir: "{app}\ffmpeg"; Flags: ignoreversion skipifsourcedoesntexist

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\in-sesh-downloader.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\in-sesh-downloader.exe"; Tasks: desktopicon

[Run]
; Arma el entorno del motor ahora, así el plugin abre rápido la primera vez. Si falla (sin
; internet), el plugin lo vuelve a intentar solo al abrirse.
; Inno le pasa a uv su protección RedirectionGuard, que no deja seguir junctions (error 448), y uv
; crea una por cada Python. Con la versión exacta no la usa. En una PC sin Python la primera pasada
; lo baja y falla al crear la junction; la segunda ya lo encuentra. No apagar RedirectionGuard.
; Lo que diga uv queda en motor.log.
Filename: "{cmd}"; \
  Parameters: "/S /C ""({#UvSync} || {#UvSync}) > ""{app}\motor.log"" 2>&1"""; \
  WorkingDir: "{app}\engine"; StatusMsg: "Preparando el motor (la primera vez tarda unos minutos)..."; \
  Flags: runasoriginaluser runhidden waituntilterminated
Filename: "{app}\in-sesh-downloader.exe"; Description: "Abrir in-sesh-downloader"; Flags: nowait postinstall skipifsilent unchecked

[UninstallRun]
; Cierra el motor si quedó abierto (se identifica por la carpeta del motor).
Filename: "powershell.exe"; \
  Parameters: "-NoProfile -Command ""Get-CimInstance Win32_Process | Where-Object {{ $_.CommandLine -like '*{app}\engine*' } | ForEach-Object {{ Stop-Process -Id $_.ProcessId -Force }"""; \
  Flags: runhidden; RunOnceId: "StopEngine"

[UninstallDelete]
; Solo lo que crea el programa. Las descargas (Música\in-sesh-downloader u otra carpeta) quedan.
Type: filesandordirs; Name: "{app}\engine"
Type: files; Name: "{app}\engine.json"
Type: files; Name: "{app}\motor.log"
Type: dirifempty; Name: "{app}\ffmpeg\bin"
Type: dirifempty; Name: "{app}\ffmpeg"
Type: dirifempty; Name: "{app}"

[Code]
function InitializeSetup(): Boolean;
begin
  Result := True;
  // FL bloquea el .vst3 mientras lo tiene abierto.
  while Result and (FindWindowByClassName('TFruityLoopsMainForm') <> 0) do
    Result := MsgBox('FL Studio está abierto. Cerralo para poder instalar el plugin.' + #13#10 +
                     'Tocá Aceptar cuando lo hayas cerrado.', mbInformation, MB_OKCANCEL) = IDOK;
end;
