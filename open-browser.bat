@echo off
setlocal
rem Opens the browser Never Ending Stuff Buying Robot works in: your own
rem Edge or Chrome (your default browser, if it's one of those), started with
rem a remote-debugging port so the app can find and drive it, and with its
rem own profile folder (Chrome/Edge ignore that port on your everyday
rem profile). Run with --make-shortcut to instead put a "Restock Watcher
rem Browser" shortcut that does the same on your desktop.

cd /d "%~dp0"

set "EDGE="
for %%P in ("%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" "%LocalAppData%\Microsoft\Edge\Application\msedge.exe") do (
    if not defined EDGE if exist %%P set "EDGE=%%~P"
)
set "CHROME="
for %%P in ("%ProgramFiles%\Google\Chrome\Application\chrome.exe" "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" "%LocalAppData%\Google\Chrome\Application\chrome.exe") do (
    if not defined CHROME if exist %%P set "CHROME=%%~P"
)

set "PREFER=edge"
reg query "HKCU\Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice" /v ProgId 2>nul | findstr /i "Chrome" >nul && set "PREFER=chrome"

set "EXE="
if "%PREFER%"=="chrome" if defined CHROME (
    set "EXE=%CHROME%"
    set "NAME=chrome"
)
if not defined EXE if defined EDGE (
    set "EXE=%EDGE%"
    set "NAME=msedge"
)
if not defined EXE if defined CHROME (
    set "EXE=%CHROME%"
    set "NAME=chrome"
)
if not defined EXE (
    echo Could not find Microsoft Edge or Google Chrome.
    echo Install one of them, then try again.
    pause
    exit /b 1
)

if /i "%~1"=="--make-shortcut" goto make_shortcut

rem Port 9222 must match DEBUG_PORT in app\browser_manager.py.
start "" "%EXE%" --remote-debugging-port=9222 --user-data-dir="%~dp0data\browser_profiles\shared-%NAME%" --no-first-run --no-default-browser-check --start-maximized "http://127.0.0.1:8000"
exit /b 0

:make_shortcut
rem Paths go to PowerShell through environment variables, so spaces or
rem quotes in them never need escaping on its command line.
set "SC_TARGET=%~f0"
set "SC_DIR=%~dp0"
set "SC_ICON=%EXE%"
powershell -NoProfile -Command "$s = (New-Object -ComObject WScript.Shell).CreateShortcut([IO.Path]::Combine([Environment]::GetFolderPath('Desktop'), 'Restock Watcher Browser.lnk')); $s.TargetPath = $env:SC_TARGET; $s.WorkingDirectory = $env:SC_DIR; $s.IconLocation = $env:SC_ICON + ',0'; $s.WindowStyle = 7; $s.Description = 'Opens the browser Never Ending Stuff Buying Robot works in'; $s.Save()"
exit /b %errorlevel%
