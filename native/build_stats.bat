@echo off
rem Build vf1stats.dll (32-bit, static CRT) into build\: the Family Statistics companion DLL.
rem It holds no game address: vf1logs.dll loads it and hands it the family at each save
rem (docs\FAMILY_STATISTICS.md). The tests run its counting through native\vf1stats\family_stats_harness.cpp,
rem which includes the very same family_stats.h.
rem
rem Set VF1_BUILD_DIR to build somewhere other than build\ (the tests give each run its own folder,
rem so parallel test runs never write the same files).
setlocal
set ROOT=%~dp0..
set "BUILD=%ROOT%\build"
if not "%VF1_BUILD_DIR%"=="" set "BUILD=%VF1_BUILD_DIR%"
if not exist "%BUILD%" mkdir "%BUILD%"
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat" >nul || exit /b 1
cl /nologo /O2 /MT /EHsc /W4 /WX /LD /GS "%ROOT%\native\vf1stats\vf1stats.cpp" /Fo"%BUILD%\vf1stats.obj" /Fe"%BUILD%\vf1stats.dll" /link kernel32.lib /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%BUILD%\vf1stats.dll" exit /b 1
if /I "%1"=="harness" (
  cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /EHsc /W4 /WX "%ROOT%\native\vf1stats\family_stats_harness.cpp" /Fo"%BUILD%\family_stats_harness.obj" /Fe"%BUILD%\family_stats_harness.exe" /link kernel32.lib || exit /b 1
  if not exist "%BUILD%\family_stats_harness.exe" exit /b 1
)
