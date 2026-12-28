@echo off
setlocal
rem Optional: uninstalls the Python and the add-on numpy that this patcher installed, asking about each. A Python or
rem numpy that you had before is left alone.
if not exist "%~dp0Virtual Families 1 Fun Patcher Files\find_python.bat" (
  echo The "Virtual Families 1 Fun Patcher Files" folder is missing from beside this file.
  echo Unzip the whole download again and keep that folder next to Uninstall_Python.bat.
  pause
  exit /b 1
)
echo Close the patcher before you go on.
call "%~dp0Virtual Families 1 Fun Patcher Files\find_python.bat" remove
