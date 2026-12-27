// The commander in full armor (FIG 0) and the soldiers: knight with a sword (1), with spear and shield (2), mage (3), brute (4)
#define STEP 0.62
// Skips a part that is far away; its bounding sphere stands in for it
bool far(vec3 q, float R){ float l = length(q); if(l < R + 0.26) return false; U(l - R, STEEL); return true; }
// ---------- parts of a plate armor; each works in the frame of its joint
void greave(vec3 p, vec3 knee, vec3 ankle, vec3 f){
  vec3 q = limb(p, knee, ankle, f); float L = length(ankle - knee), k = clamp(q.y / L, 0.0, 1.0);
  if(far(vec3(q.x, q.y - L * 0.5, q.z), 0.36)) return;
  float r = mix(0.064, 0.044, k) + 0.014 * sin(clamp(k * 1.35, 0.0, 1.0) * PI) * smoothstep(0.02, -0.03, q.z) + 0.006 * sin(k * PI);
  float d = keel(q - vec3(0.0, 0.0, 0.004), r, 0.74);
  U(length(q.xz) - r * 0.86 + step(L, q.y) * 1.0 + step(q.y, -0.02), MAIL);
  plate(d, max(-q.y + 0.055 + 0.05 * abs(q.x) / r * 0.5, q.y - L + 0.035 - 0.25 * max(-q.z, 0.0)), 0.004, 0.0052);
  U(length(vec2(d, abs(abs(q.x) - 0.026 * (1.0 - 0.3 * k)))) - 0.0022 + step(L - 0.05, q.y) + step(q.y, 0.07), TRIM);
}
void poleyn(vec3 p, vec3 hip, vec3 knee, vec3 ankle, vec3 f){                       // knee
  vec3 y = normalize(ankle - hip), q = limb(p, knee, knee + y, f); if(far(q, 0.17)) return;
  float s = keel(vec3(q.x, 0.0, q.z - 0.006), 0.077 - 3.4 * q.y * q.y, 0.66);
  plate(s, abs(q.y) - 0.045 + 0.35 * max(-q.z, 0.0), 0.0045, 0.0050);
  for(int i = 0; i < 2; i++){ float sg = i == 0 ? 1.0 : -1.0; vec3 w = q; w.y *= sg; plate(keel(vec3(w.x, 0.0, w.z), 0.068 - 0.10 * w.y, 0.72), abs(w.y - 0.058) - 0.022 + 0.4 * max(-w.z, 0.0), 0.0035, 0.0); }
  vec3 w = vec3(abs(q.x) - 0.078, q.y, q.z + 0.012); w.xz = R2(0.35) * w.xz;             // fan at the side
  float fan = max(abs(w.y) * 0.80 + (w.z + 0.010) * -0.62 - 0.046, length(w.yz) - 0.062);
  U(smax(abs(w.x + 0.12 * w.z) - 0.0035, fan, 0.004), STEEL); U(length(vec2(w.x + 0.12 * w.z, fan)) - 0.0036, TRIM);
}
void cuisse(vec3 p, vec3 hip, vec3 knee, vec3 f){
  vec3 q = limb(p, hip, knee, f); float L = length(knee - hip), k = clamp(q.y / L, 0.0, 1.0);
  float r = mix(0.098, 0.066, k); vec3 e = vec3(q.x, 0.0, q.z);
  U(max(length(q.xz) - r * 0.92, abs(q.y - L * 0.5) - L * 0.5), MAIL);
  float s = keel(e - vec3(0.0, 0.0, 0.006), r * 1.04, 0.80);
  plate(s, max(0.12 - q.y, q.y - L + 0.055), 0.0045, 0.0048);
}
void sabaton(vec3 p, vec3 a, vec3 toe){
  vec3 q = limb(p, a, toe, vec3(0, 1, 0)); float L = length(toe - a); if(far(q - vec3(0, L * 0.4, 0), 0.25)) return;
  float k = clamp(q.y / L, 0.0, 1.0), w = mix(0.043, 0.008, k * k) + 0.007 * sin(k * PI), hgt = mix(0.058, 0.008, pow(k, 0.7));
  float d = smax(length(vec2(q.x / w, (q.z + 0.030) / (hgt + 0.030))) * min(w, hgt + 0.03) - min(w, hgt + 0.03), max(-q.y - 0.055, q.y - L), 0.02);
  float lam = abs(fract(k * 6.0) - 0.5);                                               // plates over the toes
  U(d * 0.8 + 0.0022 * smoothstep(0.38, 0.5, lam), STEEL);
  U(cap(q, vec3(0, -0.055, 0.02), vec3(0, -0.150, 0.045), 0.006, 0.002), TRIM);        // spur
}
void hand(vec3 p, vec3 wrist, vec3 dir, vec3 back, float grip){                         // back = the way the back of the hand looks
  vec3 q = limb(p, wrist, wrist + dir, back); if(far(q - vec3(0, 0.05, 0), 0.14)) return;
  U(box(q - vec3(0, 0.045, 0.0), vec3(0.037, 0.044, 0.016), 0.012), MAIL);
  plate(ell(q - vec3(0, 0.035, 0.002), vec3(0.046, 0.066, 0.028)), max(-q.z + 0.002, q.y - 0.076), 0.0030, 0.0034);
  for(int i = 0; i < 4; i++){
    float x = -0.030 + 0.020 * float(i), l = i == 1 || i == 2 ? 1.0 : 0.86; vec3 a = vec3(x, 0.080, 0.004), b = a + l * vec3(0.0, mix(0.036, 0.020, grip), mix(-0.010, -0.034, grip)), c = b + l * vec3(0.0, mix(0.014, -0.020, grip), mix(-0.028, -0.024, grip));
    vec3 e = c + l * vec3(0.0, mix(-0.006, -0.024, grip), mix(-0.022, 0.010, grip));
    U(cap(q, a, b, 0.0125, 0.0112), STEEL); U(cap(q, b, c, 0.0112, 0.0100), STEEL); U(cap(q, c, e, 0.0100, 0.0070), STEEL); U(length(q - a - vec3(0, 0.002, 0.007)) - 0.0095, TRIM);
  }
  U(min(cap(q, vec3(0.036, 0.020, -0.006), vec3(0.046, 0.055, -0.026), 0.014, 0.012), cap(q, vec3(0.046, 0.055, -0.026), vec3(0.022, 0.074, -0.046), 0.012, 0.008)), STEEL);
}
void arm(vec3 p, vec3 sh, vec3 el, vec3 wr, vec3 f){
  vec3 q = limb(p, sh, el, f); float L = length(el - sh);
  U(cap(p, sh, el, 0.050, 0.042), MAIL);
  float s = length(q.xz) - mix(0.060, 0.050, q.y / L); plate(s, max(0.10 - q.y, q.y - L + 0.045), 0.0040, 0.0046);
  // elbow: cup with a pointed fan
  vec3 y = normalize(wr - sh), e = limb(p, el, el + y, normalize(el - 0.5 * (sh + wr) + 1e-4));
  float c = ell(e, vec3(0.056, 0.064, 0.060)); plate(c, max(-e.z - 0.006, abs(e.y) - 0.052), 0.0045, 0.0046);
  U(smax(ell(e - vec3(0, 0.0, 0.050), vec3(0.010, 0.045, 0.062)), -e.z, 0.01), STEEL);
  { vec3 g = e; g.z -= 0.014; float fw = max(abs(g.y) * 0.85 + abs(g.z - 0.012) * 0.62 - 0.052, -g.z - 0.030); float gx = abs(g.x) - 0.050 - 0.25 * max(g.z, 0.0); U(smax(abs(gx) - 0.0034, fw, 0.004), STEEL); U(length(vec2(gx, fw)) - 0.0040, TRIM); }
  // forearm: flared at the wrist, a ridge outside
  vec3 w = limb(p, el, wr, f); float M = length(wr - el), k = clamp(w.y / M, 0.0, 1.0);
  U(cap(p, el, wr, 0.042, 0.030), MAIL);
  float r = mix(0.057, 0.040, k) + 0.030 * smoothstep(0.72, 1.0, k);
  plate(keel(vec3(w.x, 0.0, w.z), r, 0.78), max(0.042 - w.y, w.y - M + 0.002), 0.0040, 0.0050);
  U(length(vec2(length(w.xz) - r * 0.985, abs(w.y - M * 0.66) - 0.004)) - 0.0040, TRIM);
}
// Shoulder: big curved plate with a raised neck guard and a spike, and three narrow ones below it. o = outwards
void pauldron(vec3 p, vec3 c, float sd, float size, float spike){
  vec3 q = (p - c) / size; q.x *= sd; if(far(q, 0.42)) return;
  vec3 a = normalize(vec3(0.62, -0.78, 0.0)), up = normalize(vec3(0.78, 0.62, 0.0));
  for(int i = 3; i >= 1; i--){
    float f = float(i); vec3 s = q - a * (0.030 + 0.040 * f) - vec3(0.004 * f, 0, 0); float along = dot(s, a);
    float sf = length(vec3(dot(s, up) * 1.02, along * 0.55, s.z * 0.93)) - (0.112 - 0.010 * f); gD /= size;
    plate(sf, max(max(along - 0.036, -along - 0.050), -dot(s, up) - 0.030), 0.0042, 0.0048); gD *= size;
  }
  gD /= size;
  float along = dot(q, a), s0 = ell(q - vec3(-0.004, 0.0, 0.0), vec3(0.142, 0.122, 0.142));
  s0 = smax(s0, -(abs(q.z) * 0.55 + dot(q, up) * 0.83 - 0.128) * -1.0, 0.012);              // a ridge over the top
  plate(s0, max(along - 0.055 + 0.20 * abs(q.z), -dot(q, up) - 0.020), 0.0052, 0.0064);
  U(length(vec2(s0, along - 0.022 + 0.20 * abs(q.z))) - 0.0030 + step(dot(q, up), -0.01), TRIM);
  // Neck guard
  vec3 g = q - vec3(-0.060, 0.085, 0.0); float gs = length(vec2(g.x + 0.10, g.z * 0.85)) - 0.125 + 0.10 * g.y; plate(gs, max(max(-g.y - 0.02, g.y - 0.052 + 1.6 * g.z * g.z), -g.x - 0.02), 0.0045, 0.0056);
  if(spike > 0.0) for(int i = 0; i < 3; i++){
    float f = float(i), k; vec3 a0 = i == 0 ? vec3(0.030, 0.085, -0.010) : (i == 1 ? vec3(0.080, 0.070, -0.006) : vec3(0.112, 0.030, -0.004)), dv = i == 0 ? vec3(0.110, 0.215, -0.060) : (i == 1 ? vec3(0.165, 0.130, -0.045) : vec3(0.140, 0.035, -0.030));
    vec3 b = q - a0; float kk = clamp(dot(b, dv) / dot(dv, dv), 0.0, 1.0); b.y -= (i == 0 ? -0.030 : -0.022) * sin(kk * PI) * spike;
    float dd = capk(b, vec3(0), dv * spike, k), wd = (0.044 - 0.007 * f) * pow(1.0 - k, 0.85) * (1.0 + 0.35 * sin(k * PI));
    float h = smax(dd - wd, (abs(b.z - dv.z * k * spike) - 0.020 * (1.0 - 0.9 * k)) * 0.9, 0.008); U(h * 0.85, STEEL);
    U(max(abs(b.z - dv.z * k * spike) - 0.0225 * (1.0 - 0.9 * k), length(cross(b, normalize(dv))) - 0.004 * (1.0 - k)) * 0.8, TRIM);
  }
  gD *= size;
}
void torso(vec3 p){
  U(ell(p - vec3(0, 1.36, 0), vec3(0.150, 0.300, 0.110)), MAIL);
  // Breastplate: wide above, narrow at the waist, a ridge in the middle
  vec3 c = p - vec3(0, 1.455, -0.005); float tp = mix(0.70, 1.0, smoothstep(-0.20, 0.05, c.y)); vec3 cc = vec3(c.x / tp, c.y, c.z / mix(0.86, 1.0, smoothstep(-0.20, 0.02, c.y)));
  float s = ell(cc, vec3(0.212, 0.235, 0.150)) * 0.86;
  s = smax(s, abs(c.x) * 0.46 + c.z * 0.888 - 0.128 + 0.22 * max(-c.y - 0.02, 0.0) + 0.34 * max(c.y - 0.055, 0.0), 0.022);
  float br = length(vec2(abs(c.x) - 0.085, (c.y - 0.020) * 1.12)); s -= 0.004 * smoothstep(0.120, 0.040, br);
  float pec = c.y + 0.128 - 0.62 * abs(c.x) + 1.1 * c.x * c.x;
  plate(s - 0.006, max(-pec, c.y - 0.155 + 0.5 * abs(abs(c.x) - 0.10)), 0.0055, 0.0066);
  plate(s + 0.003, max(c.y, -c.y - 0.205 + 0.25 * abs(c.x)), 0.0045, 0.0054);
  float band = step(c.z, 0.0);
  U(length(vec2(s - 0.0065, pec - 0.020)) - 0.0028 + band, TRIM); U(length(vec2(s - 0.0065, pec - 0.032)) - 0.0018 + band, TRIM);
  // Engraved lines that sweep from the middle to the shoulders
  for(int i = 0; i < 3; i++) U(length(vec2(s - 0.0070, c.y - 0.020 - 0.030 * float(i) - 0.55 * abs(c.x) + 2.0 * c.x * c.x)) - 0.0034 + band + step(abs(c.x), 0.018) + step(0.150 - 0.02 * float(i), abs(c.x)), TRIM);
  // Lower plate: three grooves that meet in the middle
  for(int i = 0; i < 3; i++) U(length(vec2(s + 0.0005, c.y + 0.150 + 0.018 * float(i) - 0.45 * abs(c.x))) - 0.0030 + band, TRIM);
  // Star-shaped gem on the breast
  vec3 gq = c - vec3(0, 0.030, 0.146); U(max(abs(gq.x) * 1.6 + abs(gq.y) * 0.9 - 0.022, abs(gq.z) - 0.012), FIG == 0 ? GEM : TRIM);
  // Belly plates
  for(int i = 0; i < 6; i++){ float f = float(i) - 2.0; vec3 b = p - vec3(0, 1.275 - 0.042 * f, 0); float r = 0.121 + 0.0032 * f * f;
    float e = length(vec2(b.x, b.z * 1.28)) - r + 0.10 * (b.y); e = smax(e, abs(b.x) * 0.36 + b.z * 0.93 - 0.104 - 0.004 * f, 0.02); plate(e, abs(b.y + 0.10 * abs(b.x)) - 0.027, 0.0040, 0.0036); }
  // Belt
  vec3 bl = p - vec3(0, 1.105, 0); float be = length(vec2(bl.x, bl.z * 1.18)) - 0.152; U(smax(abs(be) - 0.010, abs(bl.y) - 0.017, 0.008), WOOD); U(box(bl - vec3(0, 0, 0.134), vec3(0.030, 0.026, 0.008), 0.006), TRIM);
}
void skirt(vec3 p, vec3 hipA, vec3 kneeA, vec3 hipB, vec3 kneeB){
  // Lames of the skirt
  for(int i = 0; i < 3; i++){ float f = float(i); vec3 b = p - vec3(0, 1.075 - 0.044 * f, 0); float e = length(vec2(b.x, b.z * 1.15)) - 0.154 - 0.017 * f + 0.35 * b.y; plate(e, max(abs(b.y - 0.18 * b.x * b.x) - 0.028, 0.030 - abs(b.x) + 1.0 * step(b.z, 0.0) * -1.0), 0.0042, 0.0046); }
  // Thigh plates that hang from it, pointed below
  for(int i = 0; i < 2; i++){
    float sd = i == 0 ? -1.0 : 1.0; vec3 h = i == 0 ? hipA : hipB, k = i == 0 ? kneeA : kneeB;
    vec3 q = limb(p, h + vec3(0.012 * sd, 0.02, 0.0), k + vec3(0.03 * sd, 0, 0.02), vec3(0.30 * sd, 0.0, 1.0));
    float s = keel(q, 0.128 + 0.05 * q.y, 0.80), a = atan(q.x, q.z), w = 0.72 - 0.4 * smoothstep(0.14, 0.33, q.y);
    float cut = max((abs(a) - w) * 0.12, q.y - 0.345 + 0.10 * abs(a)); plate(s, max(max(cut, 0.045 - q.y), -q.z), 0.0046, 0.0058);
    U(length(vec2(s, cut + 0.022)) - 0.0026 + step(q.z, 0.0) + step(q.y, 0.05), TRIM);
    vec3 o = limb(p, h + vec3(0.05 * sd, 0.03, -0.01), k + vec3(0.09 * sd, 0, -0.02), vec3(sd, 0.0, -0.1));
    float s2 = keel(o, 0.100 + 0.08 * o.y, 0.80), a2 = atan(o.x, o.z), c2 = max((abs(a2) - 0.80 + 1.0 * smoothstep(0.10, 0.27, o.y) * 0.5) * 0.10, o.y - 0.265 + 0.08 * abs(a2)); plate(s2, max(max(c2, 0.04 - o.y), -o.z), 0.0044, 0.0054);
  }
}
// Cloth that hangs: x0..x1 its width, folds along y
void tabard(vec3 p, float w, float top, float bot, float zf){
  float k = clamp((top - p.y) / (top - bot), 0.0, 1.0), hem = 0.02 * vn(vec3(p.x * 60.0, 3.0, 1.0));
  float z = zf + 0.05 * k + (0.012 + 0.012 * k) * sin(p.x * 70.0 + 2.0 * k) + 0.02 * k * sin(k * 5.0);
  U(smax(abs(p.z - z) * 0.55 - 0.004, max(abs(p.x - 0.02 * k) - w - 0.022 * k, max(p.y - top, bot + hem + 0.35 * abs(p.x) - p.y)), 0.006), CLOTH);
}
void cape(vec3 p, float wind, float seed, float bot){
  float k = clamp((1.60 - p.y) / 1.60, 0.0, 1.0), kk = k * k;
  float xc = wind * (0.10 * k + 0.30 * kk), w = 0.205 + 0.23 * pow(k, 0.8);
  float u = (p.x - xc) / w, z = -0.125 - 0.15 * k - 0.06 * kk + 0.09 * u * u * (1.0 - k) * 1.0;
  float fold = sin(u * 13.0 + 1.6 * sin(k * 3.6 + seed) + seed) * 0.6 + sin(u * 23.0 - 1.2 * k * 4.0 + seed * 2.0) * 0.4;
  z += fold * (0.010 + 0.050 * k) + 0.03 * sin(k * 6.0 + u * 2.0 + seed) * k;
  float tear = 0.10 * vn(vec3(u * 9.0, seed, 0.0)) * 1.0 + 0.05 * vn(vec3(u * 31.0, seed, 2.0));
  float edge = max((abs(u) - 1.0) * w - 0.02 * sin(k * 17.0 + seed) * k, max(p.y - 1.63 + 0.25 * abs(p.x), bot + tear - p.y));
  U(smax(abs(p.z - z) * 0.42 - 0.0035, edge * 0.8, 0.006), CLOTH);
}
void sword(vec3 p, vec3 pommel, vec3 tip, vec3 flat_, float len, float bw, float guard){   // flat_ = the way the flat of the blade looks
  vec3 q = limb(p, pommel, tip, flat_); float g = 0.235 * guard;
  U(ell(q, vec3(0.022, 0.026, 0.018)), TRIM); U(max(length(q.xz) - 0.0125 - 0.0018 * sin(q.y * 260.0), abs(q.y - g * 0.5) - g * 0.5), WOOD);
  vec3 c = q - vec3(0, g, 0); c.y += 0.9 * c.x * c.x * (guard > 1.05 ? -1.2 : 1.4);
  U(smax(box(c, vec3(0.115 * guard, 0.012, 0.013), 0.006), -1.0, 0.01), TRIM); U(ell(c - vec3(0, 0.004, 0), vec3(0.030, 0.034, 0.022)), TRIM); U(length(vec3(abs(c.x) - 0.115 * guard, c.yz)) - 0.0145, TRIM);
  float y = q.y - g, k = y / (len - g), wd = bw * (1.0 - 0.25 * k) * min(1.0, (1.0 - k) * 9.0);
  float bl = max(abs(q.x) * 0.34 + abs(q.z) * 0.94 - wd * 0.34, max(-y, y - len + g)); bl = max(bl, abs(q.x) - wd);
  bl = smax(bl, -(length(vec2(q.x, abs(q.z) - 0.0125)) - 0.0065 + step(0.62, k)), 0.002);
  U(bl * 0.8, BLADE);
}
// Closed helmet with an angry slit; look = position of the middle of the head, already in its own frame
void helmet(vec3 h, int kind){
  if(far(h, 0.30)) return;
  float ax = abs(h.x);
  float sk = ell(h - vec3(0, 0.032, -0.016), vec3(0.092, 0.126, 0.120));
  // Visor: a wedge that comes to a point below, cheeks hollow
  vec3 g = h - vec3(0, -0.030, 0.006); g.x /= mix(0.66, 1.0, smoothstep(-0.150, 0.010, g.y));
  float fc = ell(g, vec3(0.088, 0.160, 0.118)) * 0.8; fc = smax(fc, ax * 0.80 + h.z * 0.60 - 0.0745 + 0.16 * max(-h.y - 0.03, 0.0), 0.007);
  fc = smax(fc, -(length(vec2(ax - 0.092, h.y + 0.080)) - 0.040), 0.030);
  float d = smin(sk, fc, 0.012);
  float slitY = h.y - 0.006 - 0.42 * (ax - 0.040), slit = max(abs(slitY) - 0.0085 * smoothstep(0.092, 0.050, ax) - 0.0008, max(0.006 - ax, max(ax - 0.088, -h.z)));
  float inner = d + 0.012;
  d = smax(d, -slit, 0.003);
  for(int i = 0; i < 5; i++){ float x = 0.013 + 0.0105 * float(i); d = smax(d, -max(abs(ax - x) - 0.0022, max(abs(h.y + 0.078 - 0.55 * x) - 0.026 + 0.25 * x, -h.z)), 0.002); }
  float vis = h.y - 0.034 - 0.62 * ax + 0.9 * max(ax - 0.06, 0.0);                          // upper edge of the visor
  U(d - 0.0040 * smoothstep(0.004, -0.004, vis) * smoothstep(-0.04, -0.01, h.z), STEEL);
  U(length(vec2(d - 0.003, vis)) - 0.0046 + step(h.z, -0.01), TRIM);
  U(length(vec2(d - 0.003, slitY - 0.0150)) - 0.0034 + step(h.z, 0.0) + step(0.088, ax), TRIM);
  U(length(vec2(d - 0.003, slitY + 0.0135)) - 0.0022 + step(h.z, 0.0) + step(0.080, ax), TRIM);
  U(length(vec3(h.x * 1.0, 0.0, d - 0.002)) - 0.0040 + step(h.z, 0.0) + step(0.0, vis) + step(h.y, -0.165), TRIM);
  U(inner, DARK);
  vec3 e = vec3(ax - 0.043, slitY, h.z); U(max(length(e * vec3(0.20, 1.0, 0.0)) - 0.0054, abs(inner) - 0.004 + step(h.z, 0.0)), EYE);
  // Ridge over the skull, a comb of three
  float crn = ell(h - vec3(0, 0.032, -0.016), vec3(0.092, 0.126, 0.120));
  U(max(max(abs(h.x) - 0.0050, crn - 0.026 - 0.010 * smoothstep(0.0, 0.10, h.y)), -h.y + 0.055), TRIM);
  U(length(vec2(crn, ax - 0.034 - 0.10 * max(-h.z, 0.0))) - 0.0040 + step(h.y, 0.075), TRIM);
  // Hinge and wing at the temple
  vec3 t = vec3(ax, h.y, h.z) - vec3(0.092, 0.030, -0.010); U(ell(t, vec3(0.012, 0.022, 0.022)), TRIM);
  if(kind == 0) for(int i = 0; i < 3; i++){ float f = float(i), k, w = capk(t, vec3(0.004, 0.0, 0.0), vec3(0.030 + 0.014 * f, 0.170 - 0.062 * f, -0.095 - 0.022 * f), k); U(smax(w - 0.029 * (1.0 - k) * (0.55 + 0.9 * k), abs(t.x - 0.004 - (0.026 + 0.014 * f) * k) - 0.0055 * (1.1 - k), 0.004), i == 1 ? TRIM : STEEL); }
  if(kind == 1){ float k, w = capk(t, vec3(-0.01, 0.02, 0.0), vec3(0.075, 0.075, 0.0), k); U(w - mix(0.022, 0.017, k), BONE); w = capk(t, vec3(0.075, 0.075, 0.0), vec3(0.105, 0.215, 0.030), k); U(w - mix(0.017, 0.001, k), BONE); }
  if(kind == 2){ float k, w = capk(h, vec3(0, 0.12, 0.05), vec3(0, 0.235, 0.0), k); U(smax(w - 0.020 * (1.0 - k), abs(h.x) - 0.008, 0.004), TRIM); }
  // Neck: rings
  for(int i = 0; i < 3; i++){ float f = float(i); vec3 g = h - vec3(0, -0.150 - 0.030 * f, -0.020); plate(length(vec2(g.x, g.z * 1.05)) - 0.080 - 0.016 * f + 0.45 * g.y, abs(g.y) - 0.022, 0.0038, 0.0040); }
}
// Long hair-like plume: a bundle of strands along a curve
void plume(vec3 h, vec3 a, vec3 b, vec3 c, vec3 d, float rad){
  float best = 1e3, bk = 0.0; vec3 bp = a, prev = a, bt = b - a;
  for(int i = 1; i <= 14; i++){ float t = float(i) / 14.0, s = 1.0 - t; vec3 q = s * s * s * a + 3.0 * s * s * t * b + 3.0 * s * t * t * c + t * t * t * d; float k, l = capk(h, prev, q, k); if(l < best){ best = l; bk = (float(i) - 1.0 + k) / 14.0; bp = mix(prev, q, k); bt = q - prev; } prev = q; }
  if(best > 0.42){ U(best - 0.12, HAIR); return; }
  vec3 o = h - bp, tn = normalize(bt), sx = normalize(cross(tn, vec3(0, 0, 1))), sz = cross(sx, tn); float x = dot(o, sx), z = dot(o, sz), an = atan(z, x);
  float R = rad * pow(bk + 0.03, 0.42) * pow(max(1.0 - bk, 0.0), 0.62) * 1.75, wav = 0.5 + 0.5 * sin(an * 9.0 + bk * 9.0 + 2.0 * sin(bk * 11.0)), fine = 0.5 + 0.5 * sin(an * 23.0 - bk * 14.0 + 3.0 * sin(bk * 17.0));
  float split = smoothstep(0.35, 1.0, bk) * 0.55;
  U((length(vec3(x, z * 1.6, dot(o, tn))) - R * (1.0 - (0.20 + split) * wav - 0.08 * fine)) * 0.5, HAIR);
}
void shield(vec3 p, vec3 c, vec3 n, float s){
  vec3 q = limb(p, c, c + vec3(0, 1, 0), n) / s; float bend = q.z + 0.55 * q.x * q.x + 0.10 * q.y * q.y, w = 0.190 * sqrt(clamp(1.0 - pow(max(-q.y, 0.0) / 0.40, 1.8), 0.0, 1.0));
  float e = max(abs(q.x) - w, max(q.y - 0.255 + 0.35 * abs(q.x), -q.y - 0.40)); gD /= s; U(smax(abs(bend) - 0.007, e, 0.005) * 0.7, STEEL); U(length(vec2(bend, e + 0.004)) * 0.7 - 0.0085, TRIM);
  U(length(vec2(bend - 0.007, min(abs(q.x), abs(q.y - 0.05)) )) * 0.7 - 0.0055 + step(0.0, e + 0.01), TRIM); U(ell(q - vec3(0, 0.05, 0.006), vec3(0.042, 0.042, 0.034)), TRIM); gD *= s;
}
void spear(vec3 p, vec3 a, vec3 b){
  vec3 q = limb(p, a, b, vec3(0.3, 0, 1)); float L = length(b - a); U(max(length(q.xz) - 0.0125, abs(q.y - L * 0.5) - L * 0.5), WOOD); for(int i = 0; i < 3; i++) U(length(vec2(length(q.xz) - 0.0125, q.y - L + 0.03 + 0.022 * float(i))) - 0.006, TRIM);
  float k = (q.y - L) / 0.30, w = 0.036 * smoothstep(-0.02, 0.22, k) * (1.0 - k) * 1.45; U(max(max(abs(q.x) * 0.35 + abs(q.z) * 0.94 - w * 0.35, max(-k, k - 1.0) * 0.3), abs(q.x) - w) * 0.8, BLADE);
}
// Robe of a mage: a bell of cloth with deep folds, wide sleeves, a hood with darkness in it
void robe(vec3 p, vec3 eA, vec3 wA, vec3 eB, vec3 wB){
  float k = clamp((1.60 - p.y) / 1.58, 0.0, 1.0), a = atan(p.x, p.z), fold = sin(a * 9.0 + 1.5 * sin(k * 4.0)) * 0.6 + sin(a * 17.0 - k * 5.0) * 0.4;
  float R = mix(0.150, 0.340, pow(k, 1.25)) - 0.030 * exp(-pow((k - 0.32) / 0.10, 2.0)) + fold * (0.004 + 0.026 * k), hem = 0.05 * vn(vec3(a * 5.0, 1.0, 0.0));
  U(smax(length(vec2(p.x - 0.05 * k * k, (p.z + 0.03 * k) * 1.25)) - R, max(p.y - 1.62, 0.015 + hem - p.y), 0.03) * 0.55, CLOTH);
  { float am = atan(p.x, p.z), fm = sin(am * 11.0) * 0.6 + sin(am * 19.0 + 1.0) * 0.4, km = clamp((1.66 - p.y) / 0.36, 0.0, 1.0), Rm = mix(0.090, 0.318, pow(km, 0.62)) + fm * 0.014 * km, lo = 1.315 + 0.045 * abs(fract(am * 2.55) - 0.5) * 2.0; float sm = length(vec2(p.x, p.z * 1.42)) - Rm; U(smax(abs(sm) - 0.006, max(p.y - 1.665, lo - p.y), 0.006) * 0.55, CLOTH); U(length(vec2(sm, p.y - lo)) * 0.6 - 0.0070, TRIM); }
  for(int i = 0; i < 2; i++){ vec3 s = vec3(i == 0 ? -0.19 : 0.19, 1.565, 0.0), e = i == 0 ? eA : eB, w = i == 0 ? wA : wB; float h, g; g = capk(p, s, e, h); float d = g - mix(0.070, 0.062, h); g = capk(p, e, w, h); d = smin(d, g - mix(0.060, 0.090, h * h) - 0.006 * sin(h * 26.0), 0.03);
    vec3 q = limb(p, e, w, vec3(0, 1, 0.2)); float L = length(w - e); d = smax(d, -(length(q.xz) - 0.074 + 4.0 * max(L - 0.08 - q.y, 0.0)), 0.010); d = smax(d, q.y - L, 0.01); U(d * 0.7, CLOTH);
    float dr = max(abs(q.x) - 0.020, max(max(-q.z - 0.30 * smoothstep(0.02, L, q.y), q.z), max(q.y - L + 0.01, -q.y + 0.03))); U(dr * 0.6, CLOTH); }
  // Hood and collar
  vec3 h = p - vec3(0.0, 1.800, 0.020); h.yz = R2(-0.22) * h.yz; float o = ell(h - vec3(0, 0.010, -0.020), vec3(0.118, 0.158, 0.135)); o = smin(o, cap(h, vec3(0, 0.10, -0.06), vec3(0, 0.150, -0.180), 0.060, 0.012), 0.06); o = smin(o, ell(h - vec3(0, -0.165, -0.01), vec3(0.165, 0.070, 0.125)), 0.05);
  float hole = ell(h - vec3(0, -0.018, 0.100), vec3(0.076, 0.112, 0.120)); U(smax(o, -hole, 0.012), CLOTH); U(length(vec2(o, hole)) - 0.0075, TRIM); U(ell(h - vec3(0, -0.015, 0.015), vec3(0.066, 0.092, 0.050)), DARK);
  vec3 e = vec3(abs(h.x) - 0.027, h.y - 0.004 - 0.28 * (abs(h.x) - 0.027), h.z - 0.066); U(ell(e, vec3(0.0165, 0.0062, 0.008)), EYE);
  // Belt, stole with trim, necklace
  U(smax(abs(length(vec2(p.x, p.z * 1.25)) - 0.168) - 0.014, abs(p.y - 1.105) - 0.022, 0.008), TRIM); { float z = sqrt(max(R * R - p.x * p.x, 0.0)) / 1.25; float st = max(abs(abs(p.x) - 0.045) - 0.022, max(p.y - 1.10, 0.42 - p.y)); U(smax(abs(p.z + 0.03 * k - z - 0.006) - 0.004, st, 0.004) * 0.6, STEEL); }
  for(int i = 0; i < 5; i++){ float x = (float(i) - 2.0) * 0.050; U(ell(p - vec3(x, 1.520 + 4.0 * x * x, 0.150 - 1.6 * x * x), vec3(0.013, 0.019, 0.012)), i == 2 ? GEM : TRIM); }
}
void staff(vec3 p, vec3 a, vec3 b){
  vec3 q = limb(p, a, b, vec3(0.2, 0, 1)); float L = length(b - a); U(max(length(q.xz) - 0.0135 - 0.0025 * sin(q.y * 34.0), abs(q.y - L * 0.5) - L * 0.5), WOOD); q.y -= L;
  float an = atan(q.x, q.y - 0.075); U(max(length(vec2(length(q.xy - vec2(0, 0.075)) - 0.078, q.z)) - 0.0095 * (1.15 - 0.6 * smoothstep(2.4, 0.0, abs(an))), 0.20 - abs(an)), TRIM); U(ell(q - vec3(0, 0.075, 0), vec3(0.034, 0.044, 0.034)), GEM); for(int i = 0; i < 2; i++){ float s = i == 0 ? 1.0 : -1.0, k; U(capk(q, vec3(0.070 * s, 0.110, 0), vec3(0.090 * s, 0.230, 0), k) - 0.012 * (1.0 - k), TRIM); }
}
void axe(vec3 p, vec3 a, vec3 b, vec3 f){
  vec3 q = limb(p, a, b, f); float L = length(b - a); U(max(length(q.xz) - 0.0175, abs(q.y - L * 0.5) - L * 0.5), WOOD); U(smax(length(q.xz) - 0.030, abs(q.y - L + 0.13) - 0.09, 0.008), TRIM); { float k; U(capk(q, vec3(0, L - 0.03, 0), vec3(0, L + 0.17, 0), k) - 0.028 * (1.0 - k), BLADE); }
  vec2 c = vec2(abs(q.x), q.y - L + 0.13); float o = length(c - vec2(0.055, 0.0)) - 0.205, cutA = length(c - vec2(0.080, 0.232)) - 0.150, cutB = length(c - vec2(0.080, -0.232)) - 0.150, e = max(max(o, -cutA), max(-cutB, -c.x)); float th = 0.004 + 0.018 * smoothstep(0.0, -0.10, o); U(smax(abs(q.z) - th, e, 0.004) * 0.8, BLADE); U(max(abs(abs(q.z) - th) - 0.003, abs(e + 0.020) - 0.004) * 0.8, TRIM);
}
void figure(vec3 p){
#if FIG == 0
  // Commander: weight on one leg, a hand on the pommel of the long sword, the other fist hanging, head a little bowed
  vec3 hA = vec3(-0.098, 1.030, 0.0), kA = vec3(-0.120, 0.570, 0.045), aA = vec3(-0.130, 0.105, -0.030), tA = vec3(-0.170, 0.030, 0.185);
  vec3 hB = vec3(0.098, 1.010, 0.01), kB = vec3(0.180, 0.575, 0.110), aB = vec3(0.225, 0.105, 0.060), tB = vec3(0.310, 0.030, 0.255);
  vec3 sA = vec3(-0.235, 1.595, -0.015), eA = vec3(-0.345, 1.325, -0.060), wA = vec3(-0.375, 1.085, 0.060);
  vec3 sB = vec3(0.235, 1.600, -0.010), eB = vec3(0.385, 1.375, 0.075), wB = vec3(0.262, 1.235, 0.262);
  vec3 fL = vec3(0.0, 0.0, 1.0);
  sabaton(p, aA - vec3(0, 0.03, 0), tA); sabaton(p, aB - vec3(0, 0.03, 0), tB);
  greave(p, kA, aA, vec3(-0.12, 0, 1)); greave(p, kB, aB, vec3(0.30, 0, 1)); poleyn(p, hA, kA, aA, vec3(-0.12, 0, 1)); poleyn(p, hB, kB, aB, vec3(0.30, 0, 1));
  cuisse(p, hA, kA, fL); cuisse(p, hB, kB, vec3(0.2, 0, 1)); skirt(p, hA, kA, hB, kB); tabard(p, 0.050, 1.06, 0.43, 0.130);
  torso(p); arm(p, sA, eA, wA, vec3(-1, 0, 0.4)); arm(p, sB, eB, wB, vec3(1, 0.2, 0.6));
  hand(p, wA, normalize(vec3(-0.06, -1.0, 0.18)), normalize(vec3(-1, 0.0, 0.30)), 1.0); hand(p, wB, normalize(vec3(-0.42, -0.30, 0.50)), normalize(vec3(0.25, 0.95, 0.35)), 1.0);
  pauldron(p, sA + vec3(-0.012, 0.016, 0), -1.0, 1.10, 1.0); pauldron(p, sB + vec3(0.012, 0.016, 0), 1.0, 1.10, 1.0);
  sword(p, vec3(0.212, 1.245, 0.318), vec3(0.236, 0.0, 0.345), vec3(0.25, 0, 1), 1.235, 0.034, 1.0);
  vec3 h = p - vec3(0.004, 1.845, 0.020); h.xz = R2(-0.10) * h.xz; h.yz = R2(-0.13) * h.yz;
  helmet(h, 0); plume(h, vec3(0, 0.125, -0.030), vec3(-0.06, 0.40, -0.10), vec3(-0.56, 0.34, -0.16), vec3(-0.56, -0.62, -0.10), 0.098);
  cape(p, -0.65, 1.7, 0.03);
#elif FIG == 1 || FIG == 2
  // Knights of the ranks: feet apart, sword before the body in both hands, or spear and shield
  vec3 hA = vec3(-0.098, 1.010, 0.0), kA = vec3(-0.165, 0.560, 0.075), aA = vec3(-0.190, 0.105, -0.010), tA = vec3(-0.270, 0.030, 0.185);
  vec3 hB = vec3(0.098, 1.010, 0.0), kB = vec3(0.160, 0.560, 0.080), aB = vec3(0.185, 0.105, 0.0), tB = vec3(0.260, 0.030, 0.200);
  vec3 sA = vec3(-0.235, 1.590, -0.010), sB = vec3(0.235, 1.590, -0.010);
#if FIG == 1
  vec3 eA = vec3(-0.330, 1.330, 0.040), wA = vec3(-0.095, 1.225, 0.225), eB = vec3(0.330, 1.330, 0.040), wB = vec3(0.095, 1.180, 0.225);
#else
  vec3 eA = vec3(-0.360, 1.350, -0.010), wA = vec3(-0.430, 1.390, 0.230), eB = vec3(0.350, 1.330, 0.030), wB = vec3(0.250, 1.200, 0.215);
#endif
  sabaton(p, aA - vec3(0, 0.03, 0), tA); sabaton(p, aB - vec3(0, 0.03, 0), tB); greave(p, kA, aA, vec3(-0.25, 0, 1)); greave(p, kB, aB, vec3(0.25, 0, 1)); poleyn(p, hA, kA, aA, vec3(-0.25, 0, 1)); poleyn(p, hB, kB, aB, vec3(0.25, 0, 1));
  cuisse(p, hA, kA, vec3(-0.2, 0, 1)); cuisse(p, hB, kB, vec3(0.2, 0, 1)); skirt(p, hA, kA, hB, kB); tabard(p, 0.075, 1.06, 0.48, 0.130);
  torso(p); arm(p, sA, eA, wA, vec3(-1, 0, 0.4)); arm(p, sB, eB, wB, vec3(1, 0, 0.4));
  pauldron(p, sA + vec3(-0.012, 0.016, 0), -1.0, 1.05, FIG == 1 ? 0.0 : 0.6); pauldron(p, sB + vec3(0.012, 0.016, 0), 1.0, 1.05, FIG == 1 ? 0.0 : 0.6);
  vec3 h = p - vec3(0.0, 1.835, 0.020); h.yz = R2(-0.12) * h.yz; helmet(h, FIG);
#if FIG == 1
  hand(p, wA, normalize(vec3(0.80, 0.10, 0.45)), normalize(vec3(-0.3, 0.2, 1.0)), 1.0); hand(p, wB, normalize(vec3(-0.80, -0.10, 0.45)), normalize(vec3(0.3, 0.2, 1.0)), 1.0);
  sword(p, vec3(0.0, 1.300, 0.290), vec3(0.0, 0.0, 0.330), vec3(0.15, 0, 1), 1.270, 0.036, 1.1); plume(h, vec3(0, 0.125, -0.030), vec3(-0.02, 0.27, -0.09), vec3(-0.22, 0.22, -0.20), vec3(-0.22, -0.12, -0.22), 0.050);
#else
  hand(p, wA, normalize(vec3(0.10, 0.30, 0.95)), normalize(vec3(-1.0, 0.1, 0.1)), 1.0); hand(p, wB, normalize(vec3(-0.5, 0.0, 0.8)), normalize(vec3(0.6, 0.2, 0.7)), 1.0);
  spear(p, vec3(-0.440, 0.0, 0.300), vec3(-0.415, 2.02, 0.285)); shield(p, vec3(0.215, 1.150, 0.330), vec3(0.35, 0.05, 1.0), 1.12);
#endif
  cape(p, FIG == 1 ? -0.35 : -0.15, 4.0 + float(FIG), 0.25);
#elif FIG == 3
  vec3 eA = vec3(-0.330, 1.330, 0.020), wA = vec3(-0.405, 1.330, 0.260), eB = vec3(0.330, 1.300, 0.060), wB = vec3(0.330, 1.440, 0.290);
  robe(p, eA, wA, eB, wB); hand(p, wA - vec3(0, 0, 0.02), normalize(vec3(0.05, 0.05, 1.0)), normalize(vec3(-1.0, 0.1, 0.1)), 1.0); hand(p, wB - vec3(0, 0.02, 0.02), normalize(vec3(0.05, 0.80, 0.50)), normalize(vec3(0.2, -0.4, 0.9)), 0.15);
  staff(p, vec3(-0.415, 0.0, 0.330), vec3(-0.415, 2.02, 0.330)); { vec3 q = p - vec3(0.345, 1.660, 0.360); q.x += 0.012 * sin(q.y * 50.0); float k = clamp((q.y + 0.03) / 0.17, 0.0, 1.0); U((length(q.xz) - 0.034 * sqrt(k + 0.02) * (1.0 - k) * 1.9 + max(max(-q.y - 0.03, q.y - 0.14), 0.0)) * 0.6, GEM); }
#elif FIG == 4
  // Brute: twice as broad, short legs, horned helmet, axe over the ground
  vec3 hA = vec3(-0.150, 0.930, 0.0), kA = vec3(-0.235, 0.520, 0.090), aA = vec3(-0.260, 0.110, -0.01), tA = vec3(-0.360, 0.030, 0.200), hB = vec3(0.150, 0.930, 0.0), kB = vec3(0.235, 0.520, 0.090), aB = vec3(0.260, 0.110, 0.0), tB = vec3(0.360, 0.030, 0.200);
  sabaton(p, aA - vec3(0, 0.03, 0), tA); sabaton(p, aB - vec3(0, 0.03, 0), tB);
  for(int i = 0; i < 2; i++){ vec3 a = i == 0 ? aA : aB, k = i == 0 ? kA : kB, h = i == 0 ? hA : hB, f = vec3(i == 0 ? -0.3 : 0.3, 0, 1); vec3 q = limb(p, k, a, f); float L = length(a - k), x = q.y / L; plate(keel(vec3(q.x, 0, q.z), mix(0.098, 0.074, x) + 0.012 * sin(x * PI), 0.74), max(0.03 - q.y, q.y - L + 0.03), 0.006, 0.0075); U(cap(p, h, k, 0.108, 0.072), MAIL); U(cap(p, k, a, 0.066, 0.050), MAIL); q = limb(p, h, k, f); plate(keel(vec3(q.x, 0, q.z), mix(0.158, 0.116, q.y / length(k - h)), 0.80), max(0.05 - q.y, q.y - length(k - h) + 0.05), 0.006, 0.0070); { vec3 o = limb(p, h + vec3(0, 0.05, 0), k, f); float s = keel(o, 0.185 + 0.05 * o.y, 0.82), an = atan(o.x, o.z), c = max((abs(an) - 0.95) * 0.16, o.y - 0.270 + 0.10 * abs(an)); plate(s, max(max(c, 0.02 - o.y), -o.z), 0.0065, 0.0080); U(length(vec2(s, c + 0.030)) - 0.0040 + step(o.z, 0.0) + step(o.y, 0.04), TRIM); } poleyn((p - k) * 0.72 + k, h, k, a, f); }
  vec3 q = (p - vec3(0, 1.36, 0)) / vec3(1.50, 1.0, 1.55) + vec3(0, 1.40, 0); float g0 = gD; gD = 1e3; torso(q); float gt = gD; int mt = gM; gD = g0; if(gt < g0){ gD = gt; gM = mt; }
  vec3 sA = vec3(-0.370, 1.540, 0.0), eA = vec3(-0.520, 1.230, 0.020), wA = vec3(-0.520, 1.010, 0.200), sB = vec3(0.370, 1.540, 0.0), eB = vec3(0.530, 1.230, 0.0), wB = vec3(0.540, 0.960, 0.130);
  for(int i = 0; i < 2; i++){ vec3 s = i == 0 ? sA : sB, e = i == 0 ? eA : eB, w = i == 0 ? wA : wB; U(smin(cap(p, s, e, 0.100, 0.074), cap(p, e, w, 0.078, 0.058), 0.02), SKIN); vec3 l = limb(p, e, w, vec3(i == 0 ? -1.0 : 1.0, 0, 0.4)); float L = length(w - e), x = l.y / L; plate(keel(vec3(l.x, 0, l.z), mix(0.090, 0.074, x) + 0.022 * smoothstep(0.7, 1.0, x), 0.78), max(0.03 - l.y, l.y - L), 0.006, 0.0075); for(int j = 0; j < 3; j++){ float h; vec3 a = mix(e, w, 0.25 + 0.27 * float(j)), o = normalize(vec3(i == 0 ? -1.0 : 1.0, 0.25, 0.15)); U(capk(p, a + o * 0.07, a + o * 0.170, h) - 0.022 * (1.0 - h), TRIM); } }
  hand((p - wA) * 0.68 + wA, wA, normalize(vec3(0.05, -0.30, 0.95)), normalize(vec3(-1, 0.1, 0)), 1.0); hand((p - wB) * 0.68 + wB, wB, normalize(vec3(0.0, -1.0, 0.15)), normalize(vec3(1, 0, 0.3)), 1.0);
  pauldron(p, sA + vec3(-0.015, 0.030, 0), -1.0, 1.50, 0.85); pauldron(p, sB + vec3(0.015, 0.030, 0), 1.0, 1.50, 0.85);
  vec3 h = p - vec3(0.0, 1.735, 0.075); h.yz = R2(-0.12) * h.yz; gD /= 1.05; helmet(h / 1.05, 1); gD *= 1.05; axe(p, vec3(-0.530, 0.0, 0.330), vec3(-0.545, 1.86, 0.300), vec3(0.30, 0, 1)); tabard(p, 0.130, 0.98, 0.36, 0.205);
#endif
}
