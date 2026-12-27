#version 300 es
precision highp float;
precision highp int;
uniform vec2 uOrg, uView;      // lower left corner of the tile and size of the whole picture (px)
uniform vec4 uBox;             // part of the figure that is shown: x0, y0, x1, y1
uniform float uYaw, uPitch; uniform vec3 uKey;  // turn of the figure, camera from below, direction to the eye (the light)
layout(location = 0) out vec4 o0; layout(location = 1) out vec4 o1;
const float PI = 3.14159265;
const int STEEL = 1, TRIM = 2, CLOTH = 3, HAIR = 4, BLADE = 5, MAIL = 6, EYE = 7, CHITIN = 8, BONE = 9, SKIN = 10, WING = 11, WOOD = 12, GEM = 13, DARK = 14;
float h11(float n){ return fract(sin(n * 127.1) * 43758.5453); }
float h13(vec3 p){ p = fract(p * 0.1031); p += dot(p, p.zyx + 31.32); return fract((p.x + p.y) * p.z); }
float vn(vec3 p){ vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(mix(h13(i), h13(i + vec3(1,0,0)), f.x), mix(h13(i + vec3(0,1,0)), h13(i + vec3(1,1,0)), f.x), f.y),
             mix(mix(h13(i + vec3(0,0,1)), h13(i + vec3(1,0,1)), f.x), mix(h13(i + vec3(0,1,1)), h13(i + vec3(1,1,1)), f.x), f.y), f.z); }
float fbm(vec3 p){ return vn(p) * 0.5 + vn(p * 2.03 + 7.1) * 0.25 + vn(p * 4.1 + 3.3) * 0.125 + vn(p * 8.3) * 0.0625; }
mat2 R2(float a){ float c = cos(a), s = sin(a); return mat2(c, -s, s, c); }
float smin(float a, float b, float k){ float h = max(k - abs(a - b), 0.0) / k; return min(a, b) - h * h * k * 0.25; }
float smax(float a, float b, float k){ return -smin(-a, -b, k); }
float ell(vec3 p, vec3 r){ float a = length(p / r), b = length(p / (r * r)); return a * (a - 1.0) / max(b, 1e-5); }
float box(vec3 p, vec3 b, float r){ vec3 q = abs(p) - b + r; return length(max(q, 0.0)) + min(max(q.x, max(q.y, q.z)), 0.0) - r; }
float cap(vec3 p, vec3 a, vec3 b, float ra, float rb){ vec3 pa = p - a, ba = b - a; float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0); return length(pa - ba * h) - mix(ra, rb, h); }
float capk(vec3 p, vec3 a, vec3 b, out float k){ vec3 pa = p - a, ba = b - a; k = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0); return length(pa - ba * k); }
// Frame of a limb: y from a to b, z towards f
vec3 limb(vec3 p, vec3 a, vec3 b, vec3 f){ vec3 y = normalize(b - a), x = normalize(cross(y, f)), z = cross(x, y); p -= a; return vec3(dot(p, x), dot(p, y), dot(p, z)); }

float gD; int gM; float gX;    // nearest part: distance, material, an extra number for the material
void U(float d, int m){ if(d < gD){ gD = d; gM = m; gX = 0.0; } }
void UX(float d, int m, float x){ if(d < gD){ gD = d; gM = m; gX = x; } }
// Plate of armor: s = distance to its surface, cut < 0 = the part that is kept; a bead runs along the edge
void plate(float s, float cut, float th, float bead){
  U(smax(abs(s) - th, cut, 0.006), STEEL);
  if(bead > 0.0) U(length(vec2(s - th * 0.5, cut)) - bead, TRIM);
}
// Tube with a ridge in front (+z): greaves, vambraces, visors
float keel(vec3 q, float r, float w){ return smax(length(q.xz) - r, abs(q.x) * w + q.z * sqrt(1.0 - w * w) - r * 0.90, 0.012); }
