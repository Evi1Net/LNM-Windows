@echo off
rem Build NetMap-Setup.exe on Windows. Needs: Python 3.10+ (python.org) and Inno Setup 6 (https://jrsoftware.org/isinfo.php)
setlocal
cd /d "%~dp0"
python -m venv .venv || goto :err
call .venv\Scripts\activate.bat
python -m pip install -q --upgrade pip
pip install -q -r requirements-windows.txt || goto :err
pyinstaller --noconfirm --clean netmap.spec || goto :err
set ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe
if not exist "%ISCC%" set ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe
if not exist "%ISCC%" set ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe
if not exist "%ISCC%" (echo Inno Setup 6 not found - portable build is in dist\NetMap\NetMap.exe & goto :end)
"%ISCC%" installer.iss || goto :err
echo.
echo Done: dist\NetMap-Setup.exe
goto :end
:err
echo BUILD FAILED
exit /b 1
:end
