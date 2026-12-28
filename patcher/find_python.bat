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
rem patcher can uninstall it too. A Python or numpy that was there before is never written down, and never uninstalled.
rem
rem Every Python is tried by running it: py.exe can have no Python 3 behind it, and the python.exe that Windows
rem itself puts on the PATH only opens the Microsoft Store. "call", because some Pythons (pyenv) are .bat files.
set "VF_PY="
set "VF_ASKED="
set "VF_NEED=import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)"
if /i "%~1"=="gui" set "VF_NEED=import sys, tkinter; sys.exit(0 if sys.version_info >= (3, 9) else 1)"
rem Python's own install manager answers "py" by installing a Python without asking; not here.
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
set "VF_RECORD=%LOCALAPPDATA%\Virtual Families Patchers"
if /i "%~1"=="remove" goto remove

:find
call :try py -3
call :try python
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do call :try "%%~D\python.exe"
for /d %%D in ("%LOCALAPPDATA%\Python\pythoncore-3*") do call :try "%%~D\python.exe"
for /d %%D in ("%ProgramFiles%\Python3*") do call :try "%%~D\python.exe"
if defined VF_PY goto found
if defined VF_ASKED goto notfound

echo.
if /i "%~1"=="gui" echo The patcher needs Python 3.9 or newer, with tkinter. It was not found on this PC.
if /i not "%~1"=="gui" echo The patcher needs Python 3.9 or newer. It was not found on this PC.
echo Python is free, from the Python Software Foundation.
where winget >nul 2>nul
if errorlevel 1 goto byhand
echo.
choice /c YN /n /m "Install Python 3.13 now, with Windows' own installer (winget)? [Y/N] "
if errorlevel 2 goto byhand
if not errorlevel 1 goto byhand
set "VF_ASKED=1"
set "VF_NEW="
call winget list --id Python.Python.3.13 --exact --source winget >nul 2>nul
if errorlevel 1 set "VF_NEW=1"
echo.
call winget install --id Python.Python.3.13 --exact --source winget --scope user
if errorlevel 1 goto find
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
if not errorlevel 1 exit /b 0
echo.
echo Optional: the add-on numpy makes the picture preview on the Upscaling tab bigger and faster.
echo Everything else works without it, and it changes nothing in the game.
echo.
choice /c YN /n /m "Install numpy now? [Y/N] "
if errorlevel 255 exit /b 0
if errorlevel 2 goto nonumpy
if not errorlevel 1 exit /b 0
echo.
call %VF_PY% -m pip install --only-binary :all: numpy
if errorlevel 1 (
  echo numpy was not installed. The patcher opens without it.
  exit /b 0
)
rem Which Python got it, in that Python's own words
if not exist "%VF_RECORD%\" mkdir "%VF_RECORD%"
call %VF_PY% -I -c "import os, sys; open(os.path.join(os.environ['VF_RECORD'], 'numpy.txt'), 'w', encoding='utf-8').write(sys.prefix)"
exit /b 0

:nonumpy
>"%~dp0numpy not wanted.txt" echo You answered No to installing numpy. Delete this file to be asked again.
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
rem Only the Python that the patcher put numpy into
set "VF_NEED=import os, sys; sys.exit(0 if open(os.path.join(os.environ['VF_RECORD'], 'numpy.txt'), encoding='utf-8').read() == sys.prefix else 1)"
call :try py -3
call :try python
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do call :try "%%~D\python.exe"
for /d %%D in ("%LOCALAPPDATA%\Python\pythoncore-3*") do call :try "%%~D\python.exe"
for /d %%D in ("%ProgramFiles%\Python3*") do call :try "%%~D\python.exe"
echo.
if not defined VF_PY (
  echo The Python that the patcher installed numpy into was not found, so numpy was left alone.
  goto afternumpy
)
echo The patcher installed the add-on numpy. Other programs that use this Python may use it too.
choice /c YN /n /m "Uninstall numpy? [Y/N] "
if errorlevel 2 goto afternumpy
if not errorlevel 1 goto afternumpy
call %VF_PY% -m pip uninstall --yes numpy
if errorlevel 1 (
  echo numpy was not uninstalled.
  goto afternumpy
)
del "%VF_RECORD%\numpy.txt"
echo numpy was uninstalled.

:afternumpy
if not exist "%VF_RECORD%\python.txt" goto removed

:removepython
echo.
echo The patcher installed Python 3.13. Without a Python, no patcher that needs one can open, and other
echo programs may use it too. Your games, saves and patched games stay as they are.
choice /c YN /n /m "Uninstall Python 3.13? [Y/N] "
if errorlevel 2 goto removed
if not errorlevel 1 goto removed
echo.
call winget uninstall --id Python.Python.3.13 --exact --source winget
if errorlevel 1 (
  echo Python was not uninstalled. You can also uninstall it in Windows' Settings, under Apps.
  goto removed
)
del "%VF_RECORD%\python.txt"
if exist "%VF_RECORD%\numpy.txt" del "%VF_RECORD%\numpy.txt"
echo Python 3.13 was uninstalled.

:removed
rem Goes only when it is empty
rmdir "%VF_RECORD%" >nul 2>nul
echo.
pause
exit /b 0

rem Sets VF_PY to this command when it runs a Python that will do, and none was found yet.
:try
if defined VF_PY exit /b 0
call %* -I -c "%VF_NEED%" >nul 2>nul
if not errorlevel 1 set VF_PY=%*
exit /b 0
