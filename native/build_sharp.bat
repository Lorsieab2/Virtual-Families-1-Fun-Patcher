@echo off
rem Build vf1sharp.dll (32-bit, static CRT) into build\: Sharp Full Screen Picture (AI 4K Filter). Its shaders
rem (native\common\sharp_picture.hlsl, with sharp_picture.h the Fish and Plant Tycoon Fix Patcher's picture kit v2
rem files byte for byte: the Virtual Villagers Fun Patcher's filter and Pixel-Sharp's pixel_sharp) are compiled with
rem the Windows SDK's fxc (shader model 3, optimized) into headers the DLL includes. With "harness" it also builds
rem vf1sharp.test.dll (the same source with VF1_TEST, which adds three exports for the tests: the last picture drawn,
rem the mapped copy of the game to look at, and the step-down) and sharp_picture_harness.exe, driven by
rem tests\test_sharp_picture.py. The harness is linked at 0x30000000, clear of the game's own 0x400000.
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
set "SHADERS=%BUILD%\vf1sharp_shaders"
if not exist "%SHADERS%" mkdir "%SHADERS%"
"%FXC%" /nologo /T vs_3_0 /E vs_quad /O3 /Vn g_sp_vs_quad /Fh "%SHADERS%\sharp_picture_vs_quad.h" "%ROOT%\native\common\sharp_picture.hlsl" >nul || exit /b 1
for %%E in (ed_step1 ed_step2 fit_rows fit_columns pixel_sharp) do (
    "%FXC%" /nologo /T ps_3_0 /E %%E /O3 /Vn g_sp_%%E /Fh "%SHADERS%\sharp_picture_%%E.h" "%ROOT%\native\common\sharp_picture.hlsl" >nul || exit /b 1
)
rem HD Graphics (native\vf1sharp\hd: the Virtual Villagers Fun Patcher's HD renderer): its shaders, hd_shaders.hlsl
rem byte for byte, compiled the way VV's build compiles them.
"%FXC%" /nologo /T vs_3_0 /E vs_draw /O3 /Vn g_hd_vs_draw /Fh "%SHADERS%\hd_vs_draw.h" "%ROOT%\native\vf1sharp\hd\hd_shaders.hlsl" >nul || exit /b 1
for %%E in (ps_tex ps_color ps_box ps_tint ps_sdl ps_ex) do (
    "%FXC%" /nologo /T ps_3_0 /E %%E /O3 /Vn g_hd_%%E /Fh "%SHADERS%\hd_%%E.h" "%ROOT%\native\vf1sharp\hd\hd_shaders.hlsl" >nul || exit /b 1
)
rem ... and Virtual Families 1's own beside them (hd_vf1_shaders.hlsl: a toned row's HD art).
"%FXC%" /nologo /T ps_3_0 /E ps_derive /O3 /Vn g_hd_ps_derive /Fh "%SHADERS%\hd_ps_derive.h" "%ROOT%\native\vf1sharp\hd\hd_vf1_shaders.hlsl" >nul || exit /b 1
for %%E in (ps_soft_tex ps_soft_sdl ps_soft_ex ps_soft_tint) do (
    "%FXC%" /nologo /T ps_3_0 /E %%E /O3 /Vn g_hd_%%E /Fh "%SHADERS%\hd_%%E.h" "%ROOT%\native\vf1sharp\hd\hd_vf1_shaders.hlsl" >nul || exit /b 1
)
cl /nologo /O2 /MT /W4 /WX /LD /GS /I "%SHADERS%" /I "%ROOT%\native\common" /I "%ROOT%\native\vf1sharp\hd" "%ROOT%\native\vf1sharp\vf1sharp.c" /Fo"%BUILD%\vf1sharp.obj" /Fe"%BUILD%\vf1sharp.dll" /link user32.lib kernel32.lib /NXCOMPAT /SAFESEH:NO || exit /b 1
if not exist "%BUILD%\vf1sharp.dll" exit /b 1
if /i not "%~1"=="harness" exit /b 0
cl /nologo /O2 /MT /W4 /WX /LD /GS /DVF1_TEST /I "%SHADERS%" /I "%ROOT%\native\common" /I "%ROOT%\native\vf1sharp\hd" "%ROOT%\native\vf1sharp\vf1sharp.c" /Fo"%BUILD%\vf1sharp_test.obj" /Fe"%BUILD%\vf1sharp.test.dll" /link user32.lib kernel32.lib /NXCOMPAT /SAFESEH:NO || exit /b 1
cl /nologo /DVF1_TEST_DOCUMENTS_ROOT /O2 /MT /W4 /GS /D_CRT_SECURE_NO_WARNINGS "%ROOT%\native\vf1sharp\sharp_picture_harness.c" "%ROOT%\native\vf1sharp\vv4k_filters.c" /Fo"%BUILD%\\" /Fe"%BUILD%\sharp_picture_harness.exe" /link user32.lib gdi32.lib kernel32.lib /BASE:0x30000000 /DYNAMICBASE:NO || exit /b 1
if not exist "%BUILD%\sharp_picture_harness.exe" exit /b 1
