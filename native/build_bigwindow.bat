@echo off
rem Build vf1bigwindow.dll (32-bit, static CRT) into build\: Big Game Window (1024x768). With "harness" it also builds
rem vf1bigwindow.test.dll (the same source with VF1_TEST, which only adds the export that points it at the harness's
rem mapped copy of the game) and big_window_harness.exe, driven by tests\test_big_window.py. The harness is linked at
rem 0x30000000, clear of the game's own 0x400000.
rem
rem Set VF1_BUILD_DIR to build somewhere other than build\ (the tests give each run its own folder).
setlocal
set ROOT=%~dp0..
set "BUILD=%ROOT%\build"
if not "%VF1_BUILD_DIR%"=="" set "BUILD=%VF1_BUILD_DIR%"
if not exist "%BUILD%" mkdir "%BUILD%"
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat" >nul || exit /b 1
cl /nologo /O2 /MT /W4 /WX /LD /GS "%ROOT%\native\vf1bigwindow\vf1bigwindow.c" /Fo"%BUILD%\vf1bigwindow.obj" /Fe"%BUILD%\vf1bigwindow.dll" /link user32.lib kernel32.lib /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%BUILD%\vf1bigwindow.dll" exit /b 1
if /i not "%~1"=="harness" exit /b 0
cl /nologo /O2 /MT /W4 /WX /LD /GS /DVF1_TEST "%ROOT%\native\vf1bigwindow\vf1bigwindow.c" /Fo"%BUILD%\vf1bigwindow_test.obj" /Fe"%BUILD%\vf1bigwindow.test.dll" /link user32.lib kernel32.lib /NXCOMPAT /SAFESEH:NO || exit /b 1
cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /W4 /WX /GS /D_CRT_SECURE_NO_WARNINGS "%ROOT%\native\vf1bigwindow\big_window_harness.c" /Fo"%BUILD%\big_window_harness.obj" /Fe"%BUILD%\big_window_harness.exe" /link user32.lib kernel32.lib /BASE:0x30000000 /DYNAMICBASE:NO || exit /b 1
if not exist "%BUILD%\big_window_harness.exe" exit /b 1
