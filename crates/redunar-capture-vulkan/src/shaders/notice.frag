#version 450
// glslc --target-env=vulkan1.0 notice.frag -o notice.frag.spv
layout(location=0) in vec2 uv;
layout(location=0) out vec4 color;
layout(set=0, binding=0, std430) readonly buffer Surface { uint pixels[]; };
layout(push_constant) uniform Notice {
    uint first;
    uint width;
    uint height;
    uint opacity;
    uint flags;
} card;

vec4 texel(uvec2 p) {
    return unpackUnorm4x8(pixels[card.first + p.y * card.width + p.x]);
}

vec4 filtered(uvec2 size) {
    // Match OpenGL linear filtering when a panel scales to the viewport.
    vec2 pos = clamp(uv * vec2(size) - 0.5, vec2(0), vec2(size - 1u));
    uvec2 a = uvec2(pos);
    uvec2 b = min(a + 1u, size - 1u);
    vec2 f = fract(pos);
    return mix(mix(texel(a), texel(uvec2(b.x, a.y)), f.x),
                 mix(texel(uvec2(a.x, b.y)), texel(b), f.x), f.y);
}

void main() {
    uvec2 size = uvec2(card.width, card.height);
    // At native size the viewport maps pixel centers directly to texels.
    vec4 c;
    if ((card.flags & 2u) != 0u)
        c = texel(min(uvec2(uv * vec2(size)), size - 1u));
    else
        c = filtered(size);
    if ((card.flags & 1u) != 0u && c.a > 0.0) {
        vec3 s = c.rgb / c.a;
        c.rgb = c.a * mix(s / 12.92, pow((s + 0.055) / 1.055, vec3(2.4)),
                          greaterThan(s, vec3(0.04045)));
    }
    color = c * (float(card.opacity) / 255.0);
}
