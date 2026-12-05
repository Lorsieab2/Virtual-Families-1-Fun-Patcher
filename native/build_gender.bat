@echo off
rem Build vf1gender.dll (32-bit, static CRT) into build\: the Change Sex and Gender Presentation companion DLL.
rem Its fixed addresses and pins are native\vf1looks\vf1looks_sites.h (tests\test_looks.py checks them against the
rem vanilla Virtual Families.exe).
rem
rem Set VF1_BUILD_DIR to build somewhere other than build\ (the tests give each run its own folder,
rem so parallel test runs never write the same files).
setlocal
set ROOT=%~dp0..
set "BUILD=%ROOT%\build"
if not "%VF1_BUILD_DIR%"=="" set "BUILD=%VF1_BUILD_DIR%"
if not exist "%BUILD%" mkdir "%BUILD%"
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat" >nul || exit /b 1
cl /nologo /O2 /MT /EHsc /W4 /WX /LD /GS "%ROOT%\native\vf1gender\vf1gender.cpp" /Fo"%BUILD%\vf1gender.obj" /Fe"%BUILD%\vf1gender.dll" /link kernel32.lib user32.lib /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%BUILD%\vf1gender.dll" exit /b 1
