@echo off
setlocal
set "SCRIPT_DIR=%~dp0"
rem The patcher's own files sit in this folder, beside this file.
set "VF1_FILES=%SCRIPT_DIR%Virtual Families 1 Fun Patcher Files\"
if not exist "%VF1_FILES%vf1_patcher_gui.py" (
  echo Could not find the "Virtual Families 1 Fun Patcher Files" folder next to this file.
  echo Unzip the whole patcher download and keep that folder beside Launch_GUI.bat.
  pause
  exit /b 1
)
rem Finds Python, and offers to install it when there is none (VF_PY: the command that runs it).
call "%VF1_FILES%find_python.bat" gui
if not defined VF_PY exit /b 1
%VF_PY% "%VF1_FILES%vf1_patcher_gui.py" "%VF1_FILES%manifest.json"
