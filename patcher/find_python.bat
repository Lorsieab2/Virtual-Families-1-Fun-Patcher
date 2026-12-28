@echo off
rem Finds a Python the patcher can use, and offers to install what is missing. Launch_GUI.bat and
rem Apply_..._Patcher.bat call it:
rem
rem   call "...\find_python.bat" gui      Python 3.9 or newer with tkinter, then the optional numpy
rem   call "...\find_python.bat" apply    Python 3.9 or newer
rem   call "...\find_python.bat" remove   offers to uninstall what the lines above installed (Uninstall_Python.bat)
rem
rem It sets VF_PY to the command that runs that Python (quoted when it is a path), or leaves it undefined after
rem saying what to do. Nothing is installed without a Yes. The same file in both Virtual Families patchers.
rem
rem What it installs, it writes down in VF_RECORD, a folder of your own Windows account, so that a newer copy of the
rem patcher can uninstall it too: python.txt, and numpy.txt with a line for each Python that got numpy. A Python or
rem numpy that was there before is never written down, and never uninstalled.
rem
rem Every Python is tried by running it: py.exe can have no Python 3 behind it, and the python.exe that Windows
rem itself puts on the PATH only opens the Microsoft Store. "call", because some Pythons (pyenv) are .bat files.
rem
rem Exit codes are compared with zero: "if errorlevel 1" misses the negative ones, which winget fails with.
set "VF_PY="
set "VF_ASKED="
set "VF_NEED=import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)"
if /i "%~1"=="gui" set "VF_NEED=import sys, tkinter; sys.exit(0 if sys.version_info >= (3, 9) else 1)"
rem Python's own install manager answers "py" by installing a Python without asking; not here.
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
set "VF_RECORD=%LOCALAPPDATA%\Virtual Families Patchers"
rem Run by the Python in question: r is numpy.txt's lines, k those answered No in this run
set "VF_LINES=import os, sys; d = os.environ['VF_RECORD']; p, q = os.path.join(d, 'numpy.txt'), os.path.join(d, 'kept.txt'); r, k = [set(open(f, encoding='utf-8').read().splitlines()) if os.path.exists(f) else set() for f in (p, q)]; me = {sys.prefix};"
if /i "%~1"=="remove" goto remove

:find
call :each :try
if defined VF_PY goto found
if defined VF_ASKED goto notfound

echo.
if /i "%~1"=="gui" echo The patcher needs Python 3.9 or newer, with tkinter. It was not found on this PC.
if /i not "%~1"=="gui" echo The patcher needs Python 3.9 or newer. It was not found on this PC.
echo Python is free, from the Python Software Foundation.
where winget >nul 2>nul
if not "%errorlevel%"=="0" goto byhand
echo.
call :ask "Install Python 3.13 now, with Windows' own installer (winget)?"
if not "%VF_ANSWER%"=="Y" goto byhand
set "VF_ASKED=1"
set "VF_NEW="
call winget list --id Python.Python.3.13 --exact --source winget >nul 2>nul
if not "%errorlevel%"=="0" set "VF_NEW=1"
echo.
call winget install --id Python.Python.3.13 --exact --source winget --scope user
if not "%errorlevel%"=="0" goto find
if not defined VF_NEW goto find
if not exist "%VF_RECORD%\" mkdir "%VF_RECORD%"
>"%VF_RECORD%\python.txt" echo Python 3.13 was installed by a Virtual Families patcher. Uninstall_Python.bat can remove it.
goto find

:notfound
echo.
echo Python still cannot be found. If it was just installed, close this window and open this file again.

:byhand
echo.
echo To install Python yourself, get it from https://www.python.org/downloads/
echo Keep "tcl/tk and IDLE" ticked in its installer. Then open this file again.
pause
exit /b 1

:found
if /i not "%~1"=="gui" exit /b 0
rem numpy: only the Upscaling tab's picture preview uses it. A No is remembered in this folder.
if exist "%~dp0numpy not wanted.txt" exit /b 0
call %VF_PY% -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('numpy') else 1)" >nul 2>nul
if "%errorlevel%"=="0" exit /b 0
echo.
echo Optional: the add-on numpy makes the picture preview on the Upscaling tab bigger and faster.
echo Everything else works without it, and it changes nothing in the game.
echo.
call :ask "Install numpy now?"
if "%VF_ANSWER%"=="N" >"%~dp0numpy not wanted.txt" echo You answered No to installing numpy. Delete this file to be asked again.
if not "%VF_ANSWER%"=="Y" exit /b 0
echo.
call %VF_PY% -m pip install --only-binary :all: numpy
if not "%errorlevel%"=="0" (
  echo numpy was not installed. The patcher opens without it.
  exit /b 0
)
if not exist "%VF_RECORD%\" mkdir "%VF_RECORD%"
call %VF_PY% -I -c "%VF_LINES% open(p, 'w', encoding='utf-8').write('\n'.join(sorted(r | me)))"
exit /b 0

rem ---- Uninstall_Python.bat
:remove
if exist "%VF_RECORD%\numpy.txt" goto removenumpy
if exist "%VF_RECORD%\python.txt" goto removepython
echo.
echo There is nothing to uninstall: the patcher has not installed Python or numpy on this PC.
echo A Python that you installed yourself is in Windows' Settings, under Apps.
goto removed

:removenumpy
set "VF_SEEN="
if exist "%VF_RECORD%\kept.txt" del "%VF_RECORD%\kept.txt"
rem First where numpy.txt says (a virtual environment has its python.exe in Scripts), then the usual places
chcp 65001 <nul >nul
for /f "usebackq delims=" %%P in ("%VF_RECORD%\numpy.txt") do (
  call :numpyfrom "%%~P\python.exe"
  call :numpyfrom "%%~P\Scripts\python.exe"
)
call :each :numpyfrom
if exist "%VF_RECORD%\kept.txt" del "%VF_RECORD%\kept.txt"
if defined VF_SEEN goto afternumpy
echo.
echo The Python that the patcher installed numpy into was not found, so numpy was left alone.

:afternumpy
if not exist "%VF_RECORD%\python.txt" goto removed

:removepython
echo.
echo The patcher installed Python 3.13. Without a Python, no patcher that needs one can open, and other
echo programs may use it too. Your games, saves and patched games stay as they are.
call :ask "Uninstall Python 3.13?"
if not "%VF_ANSWER%"=="Y" goto removed
echo.
rem numpy.txt without this Python's own line, for when it is gone; the lines of other Pythons stay
set "VF_OWN="
if not exist "%VF_RECORD%\numpy.txt" goto uninstall
call "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" -I -c "%VF_LINES% open(os.path.join(d, 'numpy.new'), 'w', encoding='utf-8').write('\n'.join(sorted(r - me)))" >nul 2>nul
if "%errorlevel%"=="0" set "VF_OWN=1"

:uninstall
call winget uninstall --id Python.Python.3.13 --exact --source winget
if not "%errorlevel%"=="0" (
  echo Python was not uninstalled. You can also uninstall it in Windows' Settings, under Apps.
  if defined VF_OWN del "%VF_RECORD%\numpy.new"
  goto removed
)
del "%VF_RECORD%\python.txt"
if defined VF_OWN move /y "%VF_RECORD%\numpy.new" "%VF_RECORD%\numpy.txt" >nul
echo Python 3.13 was uninstalled.

:removed
for %%F in ("%VF_RECORD%\numpy.txt") do if "%%~zF"=="0" del "%%~F"
rem Goes only when it is empty
rmdir "%VF_RECORD%" >nul 2>nul
echo.
pause
exit /b 0

rem Offers to uninstall numpy from this Python, when the patcher put it there.
:numpyfrom
call %* -I -c "%VF_LINES% sys.exit(0 if me <= r - k else 1)" >nul 2>nul
if not "%errorlevel%"=="0" exit /b 0
set "VF_SEEN=1"
echo.
echo The patcher installed the add-on numpy into this Python, which other programs may use too:
call %* -I -c "import sys; sys.stdout.reconfigure(errors='replace'); print('  ' + sys.prefix)"
call :ask "Uninstall numpy from it?"
if not "%VF_ANSWER%"=="Y" goto keepnumpy
call %* -m pip uninstall --yes numpy
if not "%errorlevel%"=="0" (
  echo numpy was not uninstalled.
  goto keepnumpy
)
call %* -I -c "%VF_LINES% open(p, 'w', encoding='utf-8').write('\n'.join(sorted(r - me)))"
echo numpy was uninstalled.
exit /b 0
:keepnumpy
call %* -I -c "%VF_LINES% open(q, 'w', encoding='utf-8').write('\n'.join(sorted(k | me)))"
exit /b 0

rem Runs "call %1 COMMAND" for every Python there may be; one just installed need not be on this window's PATH.
:each
call %1 py -3
call %1 python
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do call %1 "%%~D\python.exe"
for /d %%D in ("%LOCALAPPDATA%\Python\pythoncore-3*") do call %1 "%%~D\python.exe"
for /d %%D in ("%ProgramFiles%\Python3*") do call %1 "%%~D\python.exe"
exit /b 0

rem Sets VF_PY to this command when it runs a Python that will do, and none was found yet.
:try
if defined VF_PY exit /b 0
call %* -I -c "%VF_NEED%" >nul 2>nul
if "%errorlevel%"=="0" set VF_PY=%*
exit /b 0

rem Sets VF_ANSWER to Y, N or nothing (no answer, or another). Not choice.exe: it beeps at every other key.
:ask
set "VF_ANSWER="
set /p "VF_ANSWER=%~1 Type Y or N, then press Enter: "
if not defined VF_ANSWER echo.
if not defined VF_ANSWER exit /b 0
set "VF_ANSWER=%VF_ANSWER:"=%"
if /i "%VF_ANSWER%"=="Y" set "VF_ANSWER=Y"
if /i "%VF_ANSWER%"=="Yes" set "VF_ANSWER=Y"
if /i "%VF_ANSWER%"=="N" set "VF_ANSWER=N"
if /i "%VF_ANSWER%"=="No" set "VF_ANSWER=N"
exit /b 0
