// Upscaled Art: the 4x picture (3200x2400, or 4096x3072 for a 1024x768 game) on the GPU (native/common/upscaled_art.h), shader model 3.
//
//   draw_blend, draw_copy  one picture's 4x art into the shadow (a quad a draw; bilinear on premultiplied texels,
//                          clamped to the drawn rectangle; blend: premultiplied "over" times the draw's alpha;
//                          copy: the art's own color); the tint is the colored text's color
//   center                 the screen made 4x by the AI 4K style's edge-directed 2x, twice (sharp_picture.hlsl's
//                          ed_step1 / ed_step2), moved a pixel and a half so each 4x4 block is centered on its pixel
//   decide                 per screen pixel: does the shadow's 4x4 block fit it (its average within the tolerance of
//                          the pixel's 3x3 neighborhood), or else what to put there (see upscaled_art.h, NEVER WRONG)
//   apply                  the decision, into the next shadow
//   fit_rows, fit_columns  the shadow fitted to the window: Catmull-Rom along each axis, widened when the picture is
//                          made smaller (so it does not shimmer); outside the picture's rectangle black (the bars)
//
// Every pass but draw_* draws one quad over its target (scissored to the parts that changed); VPOS gives the pixel.

sampler2D picture : register(s0);       // all POINT, CLAMP
sampler2D shadow : register(s1);
sampler2D smooth : register(s2);
sampler2D decision : register(s3);
float4 c_axis : register(c0);           // fit_*: (offset, out size, in size, the picture's height) along the pass's axis
float4 c_kernel : register(c1);         // fit_*: (stretch, support, taps, rows picture's width)
float4 c_small : register(c2);          // 1/w, 1/h, w, h of the screen-sized textures (draw_*: of the art)
float4 c_big : register(c3);            // 1/w, 1/h, w, h of the 4x textures

static const float TOL = 23.9 / 255.0;      // UA_TOL, a hair inside (the CPU rounds the average)
static const float SHIFT = 12.0 / 255.0;    // UA_SHIFT
static const float ZERO = 128.0 / 255.0;    // a decision's move of 0

float4 vs_quad(float4 pos : POSITION) : POSITION
{
    return pos;
}

float4 at(sampler2D s, float2 p, float4 size)
{
    return tex2Dlod(s, float4((p + 0.5) * size.xy, 0.0, 0.0));
}

// ------------------------------------------------------------------------------------------------ the draws

struct draw_vertex
{
    float4 pos : POSITION;
    float4 uv : TEXCOORD0;      // art texel position (x, y), the draw's alpha, -
    float4 clip : TEXCOORD1;    // the drawn rectangle's first and last texels (x0, y0, x1, y1)
    float4 tint : TEXCOORD2;
};

struct draw_pixel
{
    float4 uv : TEXCOORD0;
    float4 clip : TEXCOORD1;
    float4 tint : TEXCOORD2;
};

draw_vertex vs_draw(draw_vertex v)
{
    return v;
}

float4 premul(float2 t)
{
    float4 c = at(picture, t, c_small);
    return float4(c.rgb * c.a, c.a);
}

float4 art(draw_pixel p)
{
    float2 t = clamp(p.uv.xy - 0.5, p.clip.xy, p.clip.zw);
    float2 t0 = floor(t);
    float2 f = t - t0;
    float2 t1 = min(t0 + 1.0, p.clip.zw);
    float4 top = lerp(premul(t0), premul(float2(t1.x, t0.y)), f.x);
    float4 bottom = lerp(premul(float2(t0.x, t1.y)), premul(t1), f.x);
    return lerp(top, bottom, f.y);
}

float4 draw_blend(draw_pixel p) : COLOR
{
    float4 c = art(p);
    return float4(c.rgb * p.tint.rgb, c.a) * p.uv.z;
}

float4 draw_copy(draw_pixel p) : COLOR
{
    float4 c = art(p);
    float3 rgb = c.a > 0.0 ? c.rgb / c.a : 0.0;
    return float4(rgb * p.tint.rgb, 1.0);
}

// ------------------------------------------------------------------------------------- the screen made 4x

float4 center(float2 vpos : VPOS) : COLOR
{
    float2 p = floor(vpos + 0.25);
    float2 a = clamp(p - 2.0, 0.0, c_big.zw - 1.0), b = clamp(p - 1.0, 0.0, c_big.zw - 1.0);
    float3 s = at(picture, a, c_big).rgb + at(picture, float2(b.x, a.y), c_big).rgb +
               at(picture, float2(a.x, b.y), c_big).rgb + at(picture, b, c_big).rgb;
    return float4(s * 0.25, 1.0);
}

// ------------------------------------------------------------------------------------------- never wrong

float3 block_average(sampler2D s, float2 b)
{
    float3 sum = 0.0;
    [unroll] for (int j = 0; j < 4; ++j)
    {
        [unroll] for (int i = 0; i < 4; ++i)
        {
            sum += at(s, b * 4.0 + float2(i, j), c_big).rgb;
        }
    }
    return sum / 16.0;
}

bool fits(float3 a, float3 lo, float3 hi)
{
    return all(a >= lo - TOL) && all(a <= hi + TOL);
}

// The screen (picture) holds each pixel and, in alpha, whether its block must be made again from the screen
// (something drew it that the shadow did not follow).  Out: alpha the choice (0 keep, 0.25 keep moved, 0.5 the
// smooth 4x, 0.75 the smooth 4x moved, 1 the pixel itself), rgb the move (ZERO + d).
float4 decide(float2 vpos : VPOS) : COLOR
{
    float2 b = floor(vpos + 0.25);
    float4 t = at(picture, b, c_small);
    float3 lo = t.rgb, hi = t.rgb;
    [unroll] for (int j = -1; j <= 1; ++j)
    {
        [unroll] for (int i = -1; i <= 1; ++i)
        {
            float3 n = at(picture, clamp(b + float2(i, j), 0.0, c_small.zw - 1.0), c_small).rgb;
            lo = min(lo, n);
            hi = max(hi, n);
        }
    }
    bool redo = t.a > 0.5;
    float3 a = block_average(shadow, b);
    if (!redo && fits(a, lo, hi))
        return float4(ZERO, ZERO, ZERO, 0.0);
    float3 d = t.rgb - a;
    if (!redo && all(abs(d) <= SHIFT))
        return float4(ZERO + d, 0.25);
    a = block_average(smooth, b);
    if (fits(a, lo, hi))
        return float4(ZERO, ZERO, ZERO, 0.5);
    d = t.rgb - a;
    if (all(abs(d) <= SHIFT))
        return float4(ZERO + d, 0.75);
    return float4(ZERO, ZERO, ZERO, 1.0);
}

float4 apply(float2 vpos : VPOS) : COLOR
{
    float2 p = floor(vpos + 0.25);
    float2 b = floor(p * 0.25);
    float4 m = at(decision, b, c_small);
    float3 d = m.rgb - ZERO;
    if (m.a < 0.125)
        return float4(at(shadow, p, c_big).rgb, 1.0);
    if (m.a < 0.375)
        return float4(saturate(at(shadow, p, c_big).rgb + d), 1.0);
    if (m.a < 0.625)
        return float4(at(smooth, p, c_big).rgb, 1.0);
    if (m.a < 0.875)
        return float4(saturate(at(smooth, p, c_big).rgb + d), 1.0);
    return float4(at(picture, b, c_small).rgb, 1.0);
}

// ----------------------------------------------------------------------------------------- the window

float catmull_rom(float x)
{
    x = abs(x);
    if (x < 1.0)
        return (1.5 * x - 2.5) * x * x + 1.0;
    if (x < 2.0)
        return ((-0.5 * x + 2.5) * x - 4.0) * x + 2.0;
    return 0.0;
}

// The resampled value at window coordinate `at_` (pixel center) along the axis; `other` is the texture
// coordinate across it; `along_x` chooses the axis.
float4 resample(float at_, float other, float in_size, float other_size, bool along_x)
{
    float local = at_ - c_axis.x;
    if (local < 0.0 || local > c_axis.y)
        return float4(0.0, 0.0, 0.0, 1.0);
    float middle = local * in_size / c_axis.y - 0.5;
    float first = floor(middle - c_kernel.y) + 1.0;
    float4 sum = 0.0;
    float total = 0.0;
    [loop] for (float i = 0.0; i < c_kernel.z; i += 1.0)
    {
        float t = first + i;
        float w = catmull_rom((t - middle) * c_kernel.x);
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
    return resample(vpos.x + 0.5, (vpos.y + 0.5) / c_axis.w, c_axis.z, c_axis.w, true);
}

float4 fit_columns(float2 vpos : VPOS) : COLOR
{
    // the source is (window width) x (picture height): columns are the window's own
    return resample(vpos.y + 0.5, (vpos.x + 0.5) / c_kernel.w, c_axis.z, c_kernel.w, false);
}
