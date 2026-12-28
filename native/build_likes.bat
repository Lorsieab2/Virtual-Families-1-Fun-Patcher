@echo off
rem Build vf1likes.dll (32-bit, static CRT) into build\: Custom Stuff: Your Own Likes and Dislikes (native\vf1likes,
rem native\shared\custom_likes.h). With "harness" it also builds custom_likes_harness.exe, a stand-in game that rolls,
rem renames and shows people, driven by tests\test_custom_likes.py.
rem
rem Set VF1_BUILD_DIR to build somewhere other than build\ (the tests give each run its own folder).
setlocal
set ROOT=%~dp0..
set "BUILD=%ROOT%\build"
if not "%VF1_BUILD_DIR%"=="" set "BUILD=%VF1_BUILD_DIR%"
if not exist "%BUILD%" mkdir "%BUILD%"
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat" >nul || exit /b 1
cl /nologo /O2 /MT /EHsc /W4 /WX /LD /GS "%ROOT%\native\vf1likes\vf1likes.cpp" /Fo"%BUILD%\vf1likes.obj" /Fe"%BUILD%\vf1likes.dll" /link kernel32.lib user32.lib /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%BUILD%\vf1likes.dll" exit /b 1
if /i not "%~1"=="harness" exit /b 0
cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /EHsc /W4 /WX /GS /D_CRT_SECURE_NO_WARNINGS "%ROOT%\native\shared\custom_likes_harness.cpp" /Fo"%BUILD%\custom_likes_harness.obj" /Fe"%BUILD%\custom_likes_harness.exe" /link kernel32.lib user32.lib || exit /b 1
if not exist "%BUILD%\custom_likes_harness.exe" exit /b 1
