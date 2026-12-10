@echo off
rem Markdown Copy for Zotero: the install script (spec section K, ticket 19).
rem
rem Step 1 is here: it fetches Python 3.12.10, the Python team's own package
rem from NuGet, a plain zip, into the folder python\ beside this file. Nothing
rem is installed in Windows. Steps 2 to 9 are mdcopy\install.py, run with that
rem Python. Safe to run again: what is in place is kept.
rem
rem It uses Windows' own curl.exe and tar.exe, which Windows 10 has had since
rem version 1803 (build 17134).

setlocal
cd /d "%~dp0"
set "PROJECT=%CD%"
set "PYTHON=%PROJECT%\python\python.exe"
set "FETCHING=%PROJECT%\python-download"
set "PYTHON_FROM=https://api.nuget.org/v3-flatcontainer/python/3.12.10/python.3.12.10.nupkg"

echo.
echo Markdown Copy for Zotero: install
echo.
echo   Into: %PROJECT%
echo   Three questions first. Then it shows what it will download, and asks
echo   before it fetches anything large.
echo   Ctrl+C stops it at any time.
echo     To go on after a stop: run it again; it keeps what is in place

echo.
echo Step 1 of 9: Python

for /f "tokens=2 delims=[]" %%v in ('ver') do set "WINDOWS=%%v"
for /f "tokens=2,4 delims=. " %%a in ("%WINDOWS%") do (
    set "WINDOWS_MAJOR=%%a"
    set "WINDOWS_BUILD=%%b"
)
rem Where the version cannot be read, as in an unusual language, the check is
rem passed over; curl.exe and tar.exe are then tried as they are.
if not defined WINDOWS_BUILD goto :windows_checked
if %WINDOWS_MAJOR% LSS 10 goto :old_windows
if %WINDOWS_BUILD% LSS 17134 goto :old_windows
:windows_checked

if exist "%PYTHON%" (
    "%PYTHON%" -E -s -c "import venv, ensurepip" >nul 2>&1 && goto :have_python
    echo   The Python in python\ cannot be used. It will be fetched again.
)

echo   Fetching Python 3.12.10 (14.5 MB) from api.nuget.org, into this folder.
if exist "%PROJECT%\python" rmdir /s /q "%PROJECT%\python"
if exist "%FETCHING%" rmdir /s /q "%FETCHING%"
mkdir "%FETCHING%"
"%SystemRoot%\System32\curl.exe" --fail --location --silent --show-error --retry 3 --output "%FETCHING%\python.zip" "%PYTHON_FROM%"
if errorlevel 1 goto :no_python
"%SystemRoot%\System32\tar.exe" -xf "%FETCHING%\python.zip" -C "%FETCHING%" tools
if errorlevel 1 goto :no_python
move "%FETCHING%\tools" "%PROJECT%\python" >nul
if errorlevel 1 goto :no_python
rmdir /s /q "%FETCHING%"
"%PYTHON%" -E -s -c "import venv, ensurepip" >nul 2>&1
if errorlevel 1 goto :no_python
echo   Ready.
goto :steps

:have_python
echo   Already there.

:steps
"%PYTHON%" -E -s -m mdcopy.install
set "OUTCOME=%ERRORLEVEL%"
goto :end

:old_windows
echo   This needs Windows 10 version 1803 or later, or Windows 11.
echo   This is %WINDOWS%.
set "OUTCOME=1"
goto :end

:no_python
echo.
echo   Python could not be fetched or unpacked.
echo     To go on: check the internet connection, then run the install script again
set "OUTCOME=1"
goto :end

:end
rem A window opened by a double click would close before its last lines could be
rem read. The starter script runs this in the terminal the line was pasted into,
rem which stays open, and says not to wait.
if not defined MDCOPY_NO_PAUSE (
    echo.
    pause
)
exit /b %OUTCOME%
