@echo off
rem Build hdart_x64.dll and hdart_x86.dll (static CRT, no runtime DLL dependency): the decoder of the HD art packs
rem (hd_art_pack.py). The patcher's Python loads the one of its own size; neither goes into the game.
rem
rem   build_hdart.bat <output folder>
rem
rem HDART_VCVARS, when set, is the folder that holds Visual Studio's vcvars64.bat and vcvarsamd64_x86.bat.
setlocal
set HERE=%~dp0
set OUT=%~1
if "%OUT%"=="" exit /b 1
if not exist "%OUT%" mkdir "%OUT%"
if "%HDART_VCVARS%"=="" (
  echo Set HDART_VCVARS to the folder of Visual Studio's vcvars64.bat 1>&2
  exit /b 1
)
call :one vcvars64.bat x64 "" || exit /b 1
call :one vcvarsamd64_x86.bat x86 /SAFESEH:NO || exit /b 1
exit /b 0

:one
setlocal
call "%HDART_VCVARS%\%1" >nul || exit /b 1
rem /wd4244 /wd4310: the two notes /W4 gives on libwebp as Google publishes it (an int kept in a byte, a constant cut to
rem its type); hdart.c turns them on again for its own lines.
set OBJ=%OUT%\hdart_%2_obj
if not exist "%OBJ%" mkdir "%OBJ%"
cl /nologo /MP6 /O2 /MT /GS /Gy /W4 /WX /wd4244 /wd4310 /D_CRT_SECURE_NO_WARNINGS /I"%HERE%third_party\libwebp" /LD "%HERE%hdart\hdart.c" "%HERE%third_party\libwebp\src\dec\*.c" "%HERE%third_party\libwebp\src\dsp\*.c" "%HERE%third_party\libwebp\src\utils\*.c" /Fo"%OBJ%\\" /Fe"%OUT%\hdart_%2.dll" /link /OPT:REF /DYNAMICBASE /NXCOMPAT %~3 /BREPRO || exit /b 1
exit /b 0
