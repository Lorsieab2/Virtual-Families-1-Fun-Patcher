// Upscaled Art: the 3200x2400 picture fitted to the window (native/common/upscaled_art.h), shader model 3.
// Two passes, each a plain Catmull-Rom resampling along one axis, widened when the picture is made smaller
// (so it does not shimmer): rows (the picture -> window width x 2400), then columns (-> the window).
// Outside the picture's rectangle: black (the bars).
//
// c0 = (offset, out size, in size, -) along the pass's axis; c1 = (stretch, support, taps, -).

sampler2D picture : register(s0);
float4 c_axis : register(c0);
float4 c_kernel : register(c1);

float4 vs_quad(float4 pos : POSITION) : POSITION
{
    return pos;
}

float catmull_rom(float x)
{
    x = abs(x);
    if (x < 1.0)
        return (1.5 * x - 2.5) * x * x + 1.0;
    if (x < 2.0)
        return ((-0.5 * x + 2.5) * x - 4.0) * x + 2.0;
    return 0.0;
}

// The resampled value at window coordinate `at` (pixel centre) along the axis; `other` is the texture coordinate
// across it; `along_x` chooses the axis.
float4 resample(float at, float other, float in_size, float other_size, bool along_x)
{
    float local = at - c_axis.x;
    if (local < 0.0 || local > c_axis.y)
        return float4(0.0, 0.0, 0.0, 1.0);
    float centre = local * in_size / c_axis.y - 0.5;
    float first = floor(centre - c_kernel.y) + 1.0;
    float4 sum = 0.0;
    float total = 0.0;
    [loop] for (float i = 0.0; i < c_kernel.z; i += 1.0)
    {
        float t = first + i;
        float w = catmull_rom((t - centre) * c_kernel.x);
        float tc = (clamp(t, 0.0, in_size - 1.0) + 0.5) / in_size;
        float4 uv = along_x ? float4(tc, other, 0.0, 0.0) : float4(other, tc, 0.0, 0.0);
        sum += w * tex2Dlod(picture, uv);
        total += w;
    }
    return float4(saturate(sum.rgb / total), 1.0);
}

float4 fit_rows(float2 vpos : VPOS) : COLOR
{
    // the target is (window width) x (picture height): rows are the picture's own
    return resample(vpos.x + 0.5, (vpos.y + 0.5) / 2400.0, c_axis.z, 2400.0, true);
}

float4 fit_columns(float2 vpos : VPOS) : COLOR
{
    // the source is (window width) x (picture height): columns are the window's own
    return resample(vpos.y + 0.5, (vpos.x + 0.5) / c_kernel.w, c_axis.z, c_kernel.w, false);
}
