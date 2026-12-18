@echo off
rem Build vf1fsmouse.dll (32-bit, static CRT) into build\: Fix Vanilla Game Bugs' full screen mouse fix. With
rem "harness" it also builds vf1fsmouse.test.dll (the same source with VF1_TEST, which adds two exports for the
rem tests: the mapped copy of the game to look at, and the two conversions) and fullscreen_mouse_harness.exe, driven
rem by tests\test_fullscreen_mouse.py. The harness is linked at 0x30000000, clear of the game's own 0x400000.
rem
rem Set VF1_BUILD_DIR to build somewhere other than build\ (the tests give each run its own folder).
setlocal
set ROOT=%~dp0..
set "BUILD=%ROOT%\build"
if not "%VF1_BUILD_DIR%"=="" set "BUILD=%VF1_BUILD_DIR%"
if not exist "%BUILD%" mkdir "%BUILD%"
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat" >nul || exit /b 1
cl /nologo /O2 /MT /W4 /WX /LD /GS "%ROOT%\native\vf1fsmouse\vf1fsmouse.c" /Fo"%BUILD%\vf1fsmouse.obj" /Fe"%BUILD%\vf1fsmouse.dll" /link kernel32.lib /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%BUILD%\vf1fsmouse.dll" exit /b 1
if /i not "%~1"=="harness" exit /b 0
cl /nologo /O2 /MT /W4 /WX /LD /GS /DVF1_TEST "%ROOT%\native\vf1fsmouse\vf1fsmouse.c" /Fo"%BUILD%\vf1fsmouse_test.obj" /Fe"%BUILD%\vf1fsmouse.test.dll" /link kernel32.lib /NXCOMPAT /SAFESEH:NO || exit /b 1
cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /W4 /GS /D_CRT_SECURE_NO_WARNINGS "%ROOT%\native\vf1fsmouse\fullscreen_mouse_harness.c" /Fo"%BUILD%\fullscreen_mouse_harness.obj" /Fe"%BUILD%\fullscreen_mouse_harness.exe" /link user32.lib kernel32.lib /BASE:0x30000000 /DYNAMICBASE:NO || exit /b 1
if not exist "%BUILD%\fullscreen_mouse_harness.exe" exit /b 1
