@echo off
setlocal
set "SCRIPT_DIR=%~dp0"
rem The patcher's own files sit in this folder, beside this file.
set "VF1_FILES=%SCRIPT_DIR%Virtual Families 1 Fun Patcher Files\"
if not exist "%VF1_FILES%vf1_patcher.py" (
  echo Could not find the "Virtual Families 1 Fun Patcher Files" folder next to this file.
  echo Unzip the whole patcher download and keep that folder beside this file.
  pause
  exit /b 1
)
echo.
echo Virtual Families 1 Fun Patcher - {VERSION}
echo This creates a separate modded game folder next to the vanilla folder
echo (or in your Games folder if the game is installed under Program Files).
echo Enter or drag the original "Virtual Families.exe" here.
set /p VF1_EXE=EXE path:
set "VF1_EXE=%VF1_EXE:"=%"
if not exist "%VF1_EXE%" (
  echo File not found: "%VF1_EXE%"
  pause
  exit /b 1
)
rem Finds Python, and offers to install it when there is none (VF_PY: the command that runs it).
call "%VF1_FILES%find_python.bat" apply
if not defined VF_PY exit /b 1
%VF_PY% "%VF1_FILES%vf1_patcher.py" apply --exe "%VF1_EXE%" --manifest "%VF1_FILES%manifest.json"
echo.
pause
