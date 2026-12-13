// hd_vf1_shaders.hlsl -- Virtual Families 1's own pixel shader beside the Virtual Villagers Fun Patcher's
// (hd_shaders.hlsl, byte for byte): the HD art of a row Skin Tones toned (hd_render_vf1.h, hd_derive_row).
//
// Skin Tones makes a toned copy of one row of a sheet of people while the game runs (vf1skin.dll, at 1x). Its HD art
// is made from the sheet's HD art the way the Virtual Villagers patcher makes a toned sheet's HD art at patch time
// (src/package_hd_art.py, derive): each texel takes the change its 1x pixel took. A texel whose 1x pixel and its
// eight neighbors are all unchanged is the HD art's own; one whose 1x pixel and its neighbors all changed is the
// toned 1x color there (smooth between the pixels) plus the HD art's own detail (the texel less the smooth 1x color it
// grew from, at most DETAIL a channel), scaled by how much the tone darkened or lightened that pixel. On the change's
// edge, the HD art's shapes are not the 1x pixels' squares, so each texel is judged by its own color: it changes when
// it is nearer the changed neighbors' 1x color than the unchanged visible neighbors'. Drawn once per row, into a
// texture kept with the row (never per frame).

sampler2D hd_art : register(s0);     // the sheet's HD art (the row's cells, as hd_art_draw places them)
sampler2D hd_base : register(s2);    // the sheet's row at 1x (linear: exact at a pixel's center)
sampler2D hd_toned : register(s3);   // the toned row at 1x
float4 hd_row : register(c2);        // K, the row's width and height (logical pixels), 0

static const float DETAIL = 40.0 / 255.0;

float4 px(sampler2D s, float2 p) {    // pixel p (whole numbers) at 1x
    return tex2Dlod(s, float4((p + 0.5) / hd_row.yz, 0, 0));
}

float changed(float2 p) {
    float4 d = abs(px(hd_base, p) - px(hd_toned, p));
    return max(max(d.r, d.g), max(d.b, d.a)) > 0.5 / 255.0 ? 1.0 : 0.0;
}

float luma(float3 c) {
    return dot(c, float3(0.2126, 0.7152, 0.0722));
}

float3 toned(float4 hd, float3 base, float3 tone) {
    float s = clamp(luma(tone) / max(luma(base), 1.0 / 255.0), 0.2, 3.0);
    return saturate(tone + clamp(hd.rgb - base, -DETAIL, DETAIL) * s);
}

float4 ps_derive(float2 uv : TEXCOORD0, float2 vpos : VPOS) : COLOR {
    float4 hd = tex2Dlod(hd_art, float4(uv, 0, 0));
    float k = hd_row.x;
    float2 p = floor(vpos / k);
    float3 skin = 0, tone = 0, other = 0;
    float nskin = 0, nother = 0;
    [unroll] for (int j = -1; j <= 1; ++j) {
        [unroll] for (int i = -1; i <= 1; ++i) {
            float2 q = clamp(p + float2(i, j), 0, hd_row.yz - 1);
            float4 b = px(hd_base, q);
            if (changed(q) > 0.5) {
                skin += b.rgb;
                tone += px(hd_toned, q).rgb;
                nskin += 1;
            } else if (b.a > 0) {
                other += b.rgb;
                nother += 1;
            }
        }
    }
    if (nskin < 0.5 || hd.a <= 0) return hd;
    if (nskin > 8.5) {   // inside the change: the smooth 1x colors there
        float2 lp = (vpos + 0.5) / k / hd_row.yz;
        return float4(toned(hd, tex2Dlod(hd_base, float4(lp, 0, 0)).rgb, tex2Dlod(hd_toned, float4(lp, 0, 0)).rgb), hd.a);
    }
    skin /= nskin;
    tone /= nskin;
    if (nother > 0.5) {
        float3 o = other / nother;
        if (dot(hd.rgb - skin, hd.rgb - skin) > dot(hd.rgb - o, hd.rgb - o)) return hd;
    }
    return float4(toned(hd, skin, tone), hd.a);
}
