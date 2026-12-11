@echo off
rem Build vf1hdart.dll (32-bit, static CRT) into build\: HD Upscaled Art (the Picture tab's Upscaled Art style). Its
rem drawing is native\common\upscaled_art.h, the Fish and Plant Tycoon Fix Patcher's picture kit byte for byte; the
rem shaders (native\common\upscaled_art.hlsl, and the AI 4K Filter's edge-directed 2x steps from sharp_picture.hlsl)
rem are compiled with the Windows SDK's fxc (shader model 3, optimized) into headers the DLL includes, as the Fish and
rem Plant patcher's scripts\build_ftfp_upscaled_art.ps1 does.
rem
rem Set VF1_BUILD_DIR to build somewhere other than build\ (the tests give each run its own folder).
setlocal
set ROOT=%~dp0..
set "BUILD=%ROOT%\build"
if not "%VF1_BUILD_DIR%"=="" set "BUILD=%VF1_BUILD_DIR%"
if not exist "%BUILD%" mkdir "%BUILD%"
call "C:\Program Files\Microsoft Visual Studio\18\Community\VC\Auxiliary\Build\vcvars32.bat" >nul || exit /b 1
set "FXC=%WindowsSdkVerBinPath%x86\fxc.exe"
if not exist "%FXC%" exit /b 1
set "SHADERS=%BUILD%\vf1hdart_shaders"
if not exist "%SHADERS%" mkdir "%SHADERS%"
"%FXC%" /nologo /T vs_3_0 /E vs_quad /O3 /Vn g_ua_vs_quad /Fh "%SHADERS%\upscaled_art_vs.h" "%ROOT%\native\common\upscaled_art.hlsl" >nul || exit /b 1
"%FXC%" /nologo /T vs_3_0 /E vs_draw /O3 /Vn g_ua_vs_draw /Fh "%SHADERS%\upscaled_art_vs_draw.h" "%ROOT%\native\common\upscaled_art.hlsl" >nul || exit /b 1
"%FXC%" /nologo /T ps_3_0 /E fit_rows /O3 /Vn g_ua_fit_rows /Fh "%SHADERS%\upscaled_art_rows.h" "%ROOT%\native\common\upscaled_art.hlsl" >nul || exit /b 1
"%FXC%" /nologo /T ps_3_0 /E fit_columns /O3 /Vn g_ua_fit_columns /Fh "%SHADERS%\upscaled_art_columns.h" "%ROOT%\native\common\upscaled_art.hlsl" >nul || exit /b 1
for %%E in (draw_blend draw_copy center decide apply) do (
    "%FXC%" /nologo /T ps_3_0 /E %%E /O3 /Vn g_ua_%%E /Fh "%SHADERS%\upscaled_art_%%E.h" "%ROOT%\native\common\upscaled_art.hlsl" >nul || exit /b 1
)
for %%E in (ed_step1 ed_step2) do (
    "%FXC%" /nologo /T ps_3_0 /E %%E /O3 /Vn g_ua_%%E /Fh "%SHADERS%\upscaled_art_%%E.h" "%ROOT%\native\common\sharp_picture.hlsl" >nul || exit /b 1
)
cl /nologo /O2 /MT /W4 /WX /LD /GS /I "%SHADERS%" /I "%ROOT%\native\common" "%ROOT%\native\vf1hdart\vf1hdart.c" /Fo"%BUILD%\vf1hdart.obj" /Fe"%BUILD%\vf1hdart.dll" /link user32.lib kernel32.lib /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%BUILD%\vf1hdart.dll" exit /b 1
