@echo off
rem Build vf1headlook.dll (32-bit, static CRT) into build\: the Head Look companion DLL (the Details screen's
rem Upgrades button's Change Appearance: Auto, Young or Old head). Its fixed addresses and pins are
rem native\vf1headlook\vf1headlook_sites.h (tests\test_details_upgrades.py checks them against the vanilla
rem Virtual Families.exe).
rem
rem Set VF1_BUILD_DIR to build somewhere other than build\ (the tests give each run its own folder,
rem so parallel test runs never write the same files).
setlocal
set ROOT=%~dp0..
set "BUILD=%ROOT%\build"
if not "%VF1_BUILD_DIR%"=="" set "BUILD=%VF1_BUILD_DIR%"
if not exist "%BUILD%" mkdir "%BUILD%"
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat" >nul || exit /b 1
cl /nologo /O2 /MT /EHsc /W4 /WX /LD /GS "%ROOT%\native\vf1headlook\vf1headlook.cpp" /Fo"%BUILD%\vf1headlook.obj" /Fe"%BUILD%\vf1headlook.dll" /link kernel32.lib user32.lib /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%BUILD%\vf1headlook.dll" exit /b 1
