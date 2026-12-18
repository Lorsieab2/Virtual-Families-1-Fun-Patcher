@echo off
rem Build vf1gamelog.dll (32-bit, static CRT) into build\: the Keep the Game's Own Log (ldwLog.txt) setting's
rem companion DLL. With "harness" it also builds game_log_harness.exe (the same source, driven by
rem tests\test_game_log.py).
rem
rem Set VF1_BUILD_DIR to build somewhere other than build\ (the tests give each run its own folder).
setlocal
set ROOT=%~dp0..
set "BUILD=%ROOT%\build"
if not "%VF1_BUILD_DIR%"=="" set "BUILD=%VF1_BUILD_DIR%"
if not exist "%BUILD%" mkdir "%BUILD%"
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat" >nul || exit /b 1
cl /nologo /O2 /MT /W4 /WX /LD /GS "%ROOT%\native\vf1gamelog\vf1gamelog.c" /Fo"%BUILD%\vf1gamelog.obj" /Fe"%BUILD%\vf1gamelog.dll" /link kernel32.lib shell32.lib /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%BUILD%\vf1gamelog.dll" exit /b 1
if /i not "%~1"=="harness" exit /b 0
cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /W4 /WX /GS "%ROOT%\native\vf1gamelog\game_log_harness.c" /Fo"%BUILD%\game_log_harness.obj" /Fe"%BUILD%\game_log_harness.exe" /link kernel32.lib shell32.lib || exit /b 1
if not exist "%BUILD%\game_log_harness.exe" exit /b 1
