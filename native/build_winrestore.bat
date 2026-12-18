@echo off
rem Build vf1winrestore.dll (32-bit, static CRT) into build\: Fix Vanilla Game Bugs' frozen-picture fix (the game
rem window coming back maximized or in full screen). With "harness" it also builds vf1winrestore.test.dll (the same
rem source with VF1_TEST, which only adds a counter for the tests) and window_restore_harness.exe, driven by
rem tests\test_window_restore.py.
rem
rem Set VF1_BUILD_DIR to build somewhere other than build\ (the tests give each run its own folder).
setlocal
set ROOT=%~dp0..
set "BUILD=%ROOT%\build"
if not "%VF1_BUILD_DIR%"=="" set "BUILD=%VF1_BUILD_DIR%"
if not exist "%BUILD%" mkdir "%BUILD%"
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat" >nul || exit /b 1
cl /nologo /O2 /MT /W4 /WX /LD /GS "%ROOT%\native\vf1winrestore\vf1winrestore.c" /Fo"%BUILD%\vf1winrestore.obj" /Fe"%BUILD%\vf1winrestore.dll" /link user32.lib kernel32.lib /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%BUILD%\vf1winrestore.dll" exit /b 1
if /i not "%~1"=="harness" exit /b 0
cl /nologo /O2 /MT /W4 /WX /LD /GS /DVF1_TEST "%ROOT%\native\vf1winrestore\vf1winrestore.c" /Fo"%BUILD%\vf1winrestore_test.obj" /Fe"%BUILD%\vf1winrestore.test.dll" /link user32.lib kernel32.lib /NXCOMPAT /SAFESEH:NO || exit /b 1
cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /W4 /WX /GS /D_CRT_SECURE_NO_WARNINGS "%ROOT%\native\vf1winrestore\window_restore_harness.c" /Fo"%BUILD%\window_restore_harness.obj" /Fe"%BUILD%\window_restore_harness.exe" /link user32.lib kernel32.lib || exit /b 1
if not exist "%BUILD%\window_restore_harness.exe" exit /b 1
