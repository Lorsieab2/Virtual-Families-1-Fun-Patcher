@echo off
rem Build "VF1 Save Folder.dll" (32-bit, static CRT) into build\: the Virtual Villagers patcher's save folder companion,
rem native\vvfp_save_folder\ copied byte for byte (data\save_folder_source.json), with the same switches as its own
rem scripts\build_vvfp_save_folder.ps1. Only the file name differs: the DLL finds its choice ("VF1 Save Folder.txt")
rem and its log ("VF1 Save Folder Log.txt") beside itself, named after itself.
rem
rem Set VF1_BUILD_DIR to build somewhere other than build\ (the tests give each run its own folder).
setlocal
set ROOT=%~dp0..
set "BUILD=%ROOT%\build"
if not "%VF1_BUILD_DIR%"=="" set "BUILD=%VF1_BUILD_DIR%"
if not exist "%BUILD%" mkdir "%BUILD%"
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat" >nul || exit /b 1
cl /nologo /LD /O2 /MT /W4 /WX "%ROOT%\native\vvfp_save_folder\vvfp_save_folder.c" /Fo"%BUILD%\vvfp_save_folder.obj" /link /Brepro "/DEF:%ROOT%\native\vvfp_save_folder\vvfp_save_folder.def" "/OUT:%BUILD%\VF1 Save Folder.dll" "/IMPLIB:%BUILD%\vvfp_save_folder.lib" /RELEASE kernel32.lib || exit /b 1
if not exist "%BUILD%\VF1 Save Folder.dll" exit /b 1
