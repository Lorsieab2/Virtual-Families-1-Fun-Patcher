@echo off
rem Build vf1numbers.dll (32-bit, static CRT) into build\: the Number Duplicate Names Automatically companion DLL.
rem It holds no game address: vf1last.dll loads it and asks it for each baby's number (docs\NUMBER_NAMES.md).
rem The tests run its numbering through native\vf1numbers\numbers_harness.cpp, which includes the very same
rem number_names.h:
rem
rem   build_numbers.bat            the shipped DLL
rem   build_numbers.bat harness    the DLL, and build\numbers_harness.exe beside it
rem
rem Set VF1_BUILD_DIR to build somewhere other than build\ (the tests give each run its own folder,
rem so parallel test runs never write the same files).
setlocal
set ROOT=%~dp0..
set "BUILD=%ROOT%\build"
if not "%VF1_BUILD_DIR%"=="" set "BUILD=%VF1_BUILD_DIR%"
if not exist "%BUILD%" mkdir "%BUILD%"
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat" >nul || exit /b 1
cl /nologo /O2 /MT /EHsc /W4 /WX /LD /GS "%ROOT%\native\vf1numbers\vf1numbers.cpp" /Fo"%BUILD%\vf1numbers.obj" /Fe"%BUILD%\vf1numbers.dll" /link kernel32.lib /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%BUILD%\vf1numbers.dll" exit /b 1
if /I "%1"=="harness" (
  cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /EHsc /W4 /WX "%ROOT%\native\vf1numbers\numbers_harness.cpp" /Fo"%BUILD%\numbers_harness.obj" /Fe"%BUILD%\numbers_harness.exe" /link kernel32.lib || exit /b 1
  if not exist "%BUILD%\numbers_harness.exe" exit /b 1
)
