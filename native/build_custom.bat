@echo off
rem Build vf1custom.dll (32-bit, static CRT) into build\: Custom Stuff: Your Own Names (native\vf1custom,
rem native\shared\custom_names.h). With "harness" it also builds custom_names_harness.exe, a stand-in game that runs
rem the naming routine, driven by tests\test_custom_stuff_dll.py.
rem
rem Set VF1_BUILD_DIR to build somewhere other than build\ (the tests give each run its own folder).
setlocal
set ROOT=%~dp0..
set "BUILD=%ROOT%\build"
if not "%VF1_BUILD_DIR%"=="" set "BUILD=%VF1_BUILD_DIR%"
if not exist "%BUILD%" mkdir "%BUILD%"
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat" >nul || exit /b 1
cl /nologo /O2 /MT /W4 /WX /LD /GS "%ROOT%\native\vf1custom\vf1custom.c" /Fo"%BUILD%\vf1custom.obj" /Fe"%BUILD%\vf1custom.dll" /link kernel32.lib /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%BUILD%\vf1custom.dll" exit /b 1
if /i not "%~1"=="harness" exit /b 0
cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /W4 /WX /GS /D_CRT_SECURE_NO_WARNINGS "%ROOT%\native\shared\custom_names_harness.c" /Fo"%BUILD%\custom_names_harness.obj" /Fe"%BUILD%\custom_names_harness.exe" /link kernel32.lib /BASE:0x400000 /FIXED /DYNAMICBASE:NO || exit /b 1
if not exist "%BUILD%\custom_names_harness.exe" exit /b 1
