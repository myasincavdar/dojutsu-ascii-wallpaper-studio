#define STEP 0.55
// Winged insect commander: lean muscle under plates of chitin, a crowned mask with mandibles, four wings, long claws
bool far(vec3 q, float R){ float l = length(q); if(l < R + 0.26) return false; U(l - R, CHITIN); return true; }
float mus(vec3 p, vec3 a, vec3 b, float ra, float rm, float rb){          // a muscle: thin at both ends
  vec3 pa = p - a, ba = b - a; float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0), s = sin(h * PI); return length(pa - ba * h) - mix(ra, rb, h) - (rm - 0.5 * (ra + rb)) * s;
}
// Plates of chitin that follow the shape below them: s = distance to it, k = 0..1 along the limb, n = number of plates; the lower edge of each stands out
void shell(float s, float k, float n, float cut, float lift){
  float x = k * n, u = fract(x), e = s - 0.006 - lift * u * u;
  U(smax(e, max(cut, max(-k, k - 1.0) * 0.4), 0.010) * 0.7, CHITIN);
}
void claw(vec3 p, vec3 wr, vec3 dir, vec3 back, float spread){
  vec3 q = limb(p, wr, wr + dir, back); if(far(q - vec3(0, 0.14, 0), 0.26)) return;
  U(smin(box(q - vec3(0, 0.045, 0.0), vec3(0.034, 0.050, 0.014), 0.012), ell(q - vec3(0, 0.03, 0.010), vec3(0.036, 0.055, 0.018)), 0.02), CHITIN);
  for(int i = 0; i < 4; i++){
    float x = (float(i) - 1.5), l = 1.0 - 0.07 * abs(x); vec3 a = vec3(x * 0.021, 0.090, 0.002), b = a + l * vec3(x * 0.012 * spread, 0.062, 0.010), c = b + l * vec3(x * 0.012 * spread, 0.048, -0.016), e = c + l * vec3(x * 0.016 * spread, 0.150, -0.060);
    U(cap(q, a, b, 0.0130, 0.0110), CHITIN); U(cap(q, b, c, 0.0125, 0.0105), CHITIN); U(length(q - b) - 0.0140, CHITIN);
    vec3 m = 0.5 * (c + e) + vec3(0, 0.012, 0.022); U(cap(q, c, m, 0.0120, 0.0075), BONE); U(cap(q, m, e, 0.0075, 0.0006), BONE);
  }
  vec3 a = vec3(0.034, 0.020, -0.004), b = vec3(0.070, 0.066, -0.016), e = vec3(0.080, 0.180, -0.060); U(cap(q, a, b, 0.0145, 0.0115), CHITIN); U(cap(q, b, 0.5 * (b + e) + vec3(0.014, 0, 0.01), 0.0115, 0.0070), BONE); U(cap(q, 0.5 * (b + e) + vec3(0.014, 0, 0.01), e, 0.0070, 0.0006), BONE);
}
void wing(vec3 p, vec3 root, float ang, float lean, float len, float wid, float sd){
  vec3 q = p - root; q.x *= sd; q.xz = R2(lean) * q.xz; q.xy = R2(ang) * q.xy;              // x along the wing
  float k = clamp(q.x / len, 0.0, 1.0), y = q.y + 0.09 * len * (k * k - 0.35 * k), w = wid * (0.10 + 1.05 * pow(k, 0.62)) * sqrt(max(1.0 - pow(k, 3.2), 0.0));
  float e = max(abs(y) - w, max(-q.x, q.x - len)), z = q.z + 0.03 * sin(k * 5.0) + 0.35 * y * y;
  float lead = abs(y - w * 0.80), v = 0.0;
  for(int i = 0; i < 5; i++){ float f = float(i), t = (f - 1.2) / 4.0; v = max(v, 1.0 - smoothstep(0.0018, 0.0042, abs(y - w * (0.80 - 0.36 * f * pow(k, 0.9 + 0.12 * f) * 1.02)))); }
  float cells = vn(vec3(q.x * 34.0, y * 55.0, sd)); vec2 ip = vec2(q.x * 30.0 + 2.0 * vn(vec3(q.xy * 20.0, 1.0)), y * 46.0 + 2.0 * vn(vec3(q.xy * 20.0, 5.0)));
  v = max(v, 0.75 * (1.0 - smoothstep(0.03, 0.10, min(abs(fract(ip.x + 0.5 * floor(ip.y)) - 0.5), abs(fract(ip.y) - 0.5)))));
  v = max(v, 1.0 - smoothstep(0.0, 0.008, -e));
  UX(max(abs(z) * 0.6 - 0.0016, e), WING, v);
  U(length(vec2(lead * 1.0, z)) - 0.0060 * (1.0 - 0.8 * k) + max(max(-q.x, q.x - len), 0.0), CHITIN);
}
void leg(vec3 p, vec3 hip, vec3 kn, vec3 an, vec3 toe, vec3 f){
  vec3 q = limb(p, hip, kn, f), w = limb(p, kn, an, f); float L = length(kn - hip), M = length(an - kn);
  float th = smin(ell(q - vec3(0.010, 0.17, 0.012), vec3(0.074, 0.230, 0.080)), ell(q - vec3(-0.018, 0.23, 0.006), vec3(0.060, 0.220, 0.066)), 0.02); th = smin(th, ell(q - vec3(0, 0.20, -0.030), vec3(0.060, 0.230, 0.058)), 0.03); th = smin(th, cap(p, hip, kn, 0.058, 0.044), 0.03);
  float cf = smin(cap(p, kn, an, 0.040, 0.025), ell(w - vec3(0.010, 0.135, -0.026), vec3(0.046, 0.140, 0.052)), 0.025); cf = smin(cf, ell(w - vec3(0, 0.17, 0.010), vec3(0.030, 0.200, 0.036)), 0.02);
  U(smin(th, cf, 0.03), SKIN);
  shell(th, (q.y - 0.07) / (L - 0.13), 3.0, -q.z + 0.010 + 0.10 * abs(q.x), 0.012); shell(cf, (w.y - 0.05) / (M - 0.07), 4.0, -w.z - 0.006 + 0.3 * abs(w.x), 0.010);
  vec3 g = limb(p, kn, kn + normalize(an - hip), f); U(smax(ell(g - vec3(0, 0, 0.014), vec3(0.050, 0.070, 0.052)), -g.z, 0.01), CHITIN); float k, h = capk(g, vec3(0, -0.015, 0.050), vec3(0, -0.110, 0.115), k); U(h - 0.026 * (1.0 - k), CHITIN);
  for(int i = 0; i < 3; i++){ float s = float(i) - 1.0; vec3 d = normalize(toe - an), sx = normalize(cross(vec3(0, 1, 0), d)), a = an + vec3(0, -0.020, 0), b = an + d * 0.080 + sx * s * 0.034 - vec3(0, 0.040, 0), c = an + d * 0.165 + sx * s * 0.066 - vec3(0, 0.080, 0); U(smin(cap(p, a, b, 0.031, 0.021), cap(p, b, c, 0.021, 0.015), 0.012), CHITIN); vec3 e = c + d * 0.062 + vec3(0, -0.012, 0); U(cap(p, c + vec3(0, 0.004, 0), e, 0.0140, 0.0008), BONE); }
  { vec3 a = an + vec3(0, 0.0, -0.02), e = an + vec3(0, -0.075, -0.115); U(capk(p, a, e, k) - 0.020 * (1.0 - 0.9 * k), CHITIN); }
}
void arm(vec3 p, vec3 sh, vec3 el, vec3 wr, vec3 f){
  vec3 o = normalize(vec3(sign(sh.x), 0.0, 0.25)), q = limb(p, sh, el, o), w = limb(p, el, wr, o); float L = length(el - sh), M = length(wr - el);
  float up = smin(cap(p, sh, el, 0.043, 0.033), ell(limb(p, sh, el, f) - vec3(0, 0.150, 0.020), vec3(0.042, 0.105, 0.042)), 0.02); up = smin(up, ell(limb(p, sh, el, f) - vec3(0, 0.130, -0.020), vec3(0.042, 0.120, 0.040)), 0.02); up = smin(up, ell(p - sh - vec3(0, -0.005, 0), vec3(0.076, 0.086, 0.074)), 0.025);
  float lo = smin(cap(p, el, wr, 0.034, 0.024), ell(w - vec3(0.0, 0.085, 0.006), vec3(0.046, 0.110, 0.046)), 0.02);
  U(smin(up, lo, 0.02), SKIN);
  shell(up, (q.y - 0.09) / (L - 0.12), 3.0, -q.z - 0.004 + 0.2 * abs(q.x), 0.010); shell(lo, (w.y - 0.02) / (M - 0.02), 4.0, -w.z - 0.012 + 0.2 * abs(w.x), 0.010);
  vec3 d = normalize(sh - wr); float k; for(int i = 0; i < 3; i++){ float t = float(i); vec3 a = mix(el, wr, 0.06 + 0.25 * t), b = normalize(vec3(sign(sh.x), 0.10, -0.40)), e = a + b * (0.165 - 0.036 * t) + d * 0.125, n = 0.5 * (a + e) + b * 0.020; vec3 z = normalize(cross(b, d)); float h = min(capk(p, a + b * 0.02, n, k) - mix(0.026, 0.017, k), 9.0); h = min(h, capk(p, n, e, k) - 0.017 * (1.0 - k)); U(smax(h, abs(dot(p - a, z)) - 0.0075, 0.005), BONE); }   // blades on the forearm
}
void figure(vec3 p){
  vec3 hA = vec3(-0.085, 1.040, 0.0), kA = vec3(-0.150, 0.600, 0.085), aA = vec3(-0.150, 0.110, -0.045), tA = vec3(-0.200, 0.05, 0.16);
  vec3 hB = vec3(0.085, 1.040, 0.0), kB = vec3(0.185, 0.605, 0.075), aB = vec3(0.235, 0.110, -0.030), tB = vec3(0.330, 0.05, 0.14);
  vec3 sA = vec3(-0.225, 1.600, -0.02), eA = vec3(-0.375, 1.345, -0.065), wA = vec3(-0.425, 1.095, 0.075);
  vec3 sB = vec3(0.225, 1.600, -0.02), eB = vec3(0.385, 1.380, -0.02), wB = vec3(0.395, 1.170, 0.175);
  leg(p, hA, kA, aA, tA, normalize(vec3(-0.25, 0, 1))); leg(p, hB, kB, aB, tB, normalize(vec3(0.45, 0, 1)));
  arm(p, sA, eA, wA, vec3(0, 0, 1)); arm(p, sB, eB, wB, vec3(0, 0, 1));
  claw(p, wA, normalize(vec3(-0.06, -0.90, 0.30)), normalize(vec3(-0.80, 0.20, 0.55)), 1.3); claw(p, wB, normalize(vec3(0.10, -0.75, 0.55)), normalize(vec3(0.55, 0.45, 0.65)), 1.8);
  // Torso: rib cage, narrow segmented waist, chest plates like a beetle's
  float ax = abs(p.x); vec3 m = vec3(ax, p.yz);
  float b = smin(ell(p - vec3(0, 1.475, -0.015), vec3(0.178, 0.190, 0.120)), ell(p - vec3(0, 1.225, 0.0), vec3(0.098, 0.190, 0.080)), 0.07); b = smin(b, ell(p - vec3(0, 1.055, -0.005), vec3(0.128, 0.100, 0.096)), 0.05);
  b = smin(b, mus(m, vec3(0.035, 1.690, -0.03), vec3(0.215, 1.625, -0.035), 0.050, 0.058, 0.040), 0.05); U(b, SKIN);
  // Chest: two broad flat plates with a straight lower edge, ridges run to the shoulders, a keel of small plates between them
  { vec3 c = m - vec3(0.088, 1.520, 0.040); c.xy = R2(-0.16) * c.xy; float e = ell(c, vec3(0.122, 0.092, 0.070)); e = smax(e, -c.y - 0.052 + 0.25 * c.x, 0.014); e = smax(e, 0.012 - ax, 0.006); e = smax(e, c.z * 0.92 + c.x * 0.38 - 0.052, 0.018);
    float gr = abs(fract((c.y - 0.30 * c.x) * 21.0) - 0.5); U(e - 0.0040 * smoothstep(0.44, 0.16, gr) * smoothstep(-0.10, 0.02, c.x), CHITIN); }
  for(int i = 0; i < 4; i++){ float f = float(i); vec3 c = p - vec3(0, 1.575 - 0.042 * f, 0.092 + 0.004 * f); U(smax(ell(c, vec3(0.030 - 0.003 * f, 0.034, 0.026)), -c.y - 0.020, 0.005), CHITIN); }
  shell(b, (1.415 + 0.10 * ax - p.y) / 0.300, 6.0, max(-p.z - 0.01, ax - 0.075 - 0.10 * abs(p.y - 1.25)), 0.012);                                       // belly
  { float rb = (1.450 - 0.35 * ax - p.y) / 0.250, u = abs(fract(rb * 5.0) - 0.5) * 2.0; U(smax(b - 0.012 * (1.0 - u * u), max(max(-rb, rb - 1.0) * 0.2, max(0.080 - ax, -p.z - 0.06)), 0.008) * 0.6, CHITIN); }   // ribs
  { vec3 g = p - vec3(0, 1.440, 0.118); U(max(abs(g.x) * 1.5 + abs(g.y) * 0.75 - 0.026, abs(g.z) - 0.020), GEM); }
  // Hips: plates that hang like a skirt
  for(int i = 0; i < 3; i++){ float f = float(i), k; vec3 a = vec3(0.045 + 0.050 * f, 1.085 - 0.004 * f, 0.090 - 0.045 * f), e = a + vec3(0.022 + 0.030 * f, -0.250 + 0.045 * f, 0.028 - 0.02 * f); float h = capk(m, a, e, k); vec3 o = normalize(vec3(0.25 + 0.5 * f, 0, 1.0 - 0.35 * f)), c = m - mix(a, e, k); U(smax(h - 0.050 * pow(1.0 - k, 0.55) * (1.0 + 0.3 * k), abs(dot(c, o)) - 0.007, 0.008) * 0.85, CHITIN); }
  // Shoulders: three horned shells
  for(int i = 0; i < 3; i++){ float f = float(i), k; vec3 c = m - vec3(0.235 + 0.026 * f, 1.640 - 0.044 * f, -0.02); c.xy = R2(-0.55 - 0.22 * f) * c.xy; float e = ell(c, vec3(0.118 - 0.010 * f, 0.078, 0.104)); U(smax(abs(e) - 0.006, -c.y - 0.012, 0.006), CHITIN); vec3 a = vec3(0.285 + 0.030 * f, 1.672 - 0.062 * f, -0.03), d = a + vec3(0.110 - 0.012 * f, 0.170 - 0.085 * f, -0.055), n = 0.5 * (a + d) + vec3(0.030, -0.012, 0); float h = min(capk(m, a, n, k) - mix(0.030, 0.018, k), 9.0); U(h, CHITIN); h = capk(m, n, d, k) - 0.018 * (1.0 - k); U(h, CHITIN); }
  wing(p, vec3(0.055, 1.600, -0.125), 0.66, 0.22, 1.02, 0.150, 1.0); wing(p, vec3(-0.055, 1.600, -0.125), 0.66, 0.22, 1.02, 0.150, -1.0);
  wing(p, vec3(0.055, 1.480, -0.135), -0.30, 0.26, 0.86, 0.125, 1.0); wing(p, vec3(-0.055, 1.480, -0.135), -0.30, 0.26, 0.86, 0.125, -1.0);
  // Neck and head
  U(cap(p, vec3(0, 1.63, -0.02), vec3(0, 1.80, 0.02), 0.056, 0.044), SKIN); for(int i = 0; i < 4; i++){ float f = float(i); vec3 c = p - vec3(0, 1.690 + 0.028 * f, -0.005 + 0.006 * f); U(smax(abs(length(c.xz) - 0.058 + 0.002 * f + 0.4 * c.y) - 0.004, abs(c.y) - 0.015, 0.004), CHITIN); }
  vec3 h = p - vec3(0.0, 1.875, 0.045); h.xz = R2(0.12) * h.xz; h.yz = R2(-0.16) * h.yz; if(far(h, 0.42)) return; float hx = abs(h.x); vec3 q = vec3(hx, h.yz);
  float sk = ell(h - vec3(0, 0.040, -0.020), vec3(0.078, 0.092, 0.104)); vec3 g = h - vec3(0, -0.030, 0.018); g.x /= mix(0.42, 1.0, smoothstep(-0.115, 0.045, g.y)); float fc = ell(g, vec3(0.076, 0.120, 0.082)) * 0.62; fc = smax(fc, hx * 0.72 + h.z * 0.69 - 0.069 + 0.10 * max(-h.y, 0.0), 0.008);
  float d = smin(sk, fc, 0.020); d = smax(d, -(length(vec2(hx - 0.080, h.y + 0.058)) - 0.036), 0.020);                                 // hollow cheeks
  vec2 er = R2(0.50) * vec2(hx - 0.037, h.y - 0.004); float eo = max(length(er * vec2(0.30, 1.0)) - 0.0100, er.y - 0.0055), socket = max(eo - 0.004, -h.z); d = smax(d, -socket, 0.004); U(d, CHITIN);
  U(max(max(eo, -h.z), abs(min(sk, fc) + 0.004) - 0.004), EYE);
  U(length(vec2(min(sk, fc) - 0.001, eo - 0.004)) - 0.0040 + step(h.z, 0.0), CHITIN);                                                                    // rim of the eyes
  // Forehead: a crown of plates that sweeps back into horns
  for(int i = 0; i < 3; i++){ float f = float(i), k; vec3 a = vec3(0.028 + 0.022 * f, 0.090 - 0.030 * f, 0.040 - 0.030 * f), e = vec3(0.075 + 0.075 * f, 0.360 - 0.115 * f, -0.120 - 0.020 * f), n = mix(a, e, 0.42) + vec3(0.046 + 0.006 * f, -0.012, 0.026), o = mix(a, e, 0.75) + vec3(0.030, 0.004, 0.018);
    float h1 = capk(q, a, n, k) - mix(0.030, 0.021, k) - 0.0018 * sin(k * 40.0), h2 = capk(q, n, o, k) - mix(0.021, 0.012, k), h3 = capk(q, o, e, k) - 0.012 * (1.0 - k); U(smin(h1, smin(h2, h3, 0.006), 0.006), CHITIN); }
  { float k, h1 = capk(h, vec3(0, 0.095, 0.060), vec3(0, 0.215, 0.040), k); U(smax(h1 - 0.026 * (1.0 - k), hx - 0.009 * (1.0 - 0.6 * k), 0.004), CHITIN); }
  U(smax(ell(h - vec3(0, 0.075, 0.030), vec3(0.030, 0.062, 0.050)), hx * 0.8 + h.z * 0.6 - 0.064, 0.006), CHITIN);
  // Mandibles and jaw
  { float k; vec3 a = vec3(0.046, -0.070, 0.040), n = vec3(0.066, -0.125, 0.078), e = vec3(0.012, -0.190, 0.100); U(capk(q, a, n, k) - mix(0.017, 0.013, k), CHITIN); U(capk(q, n, e, k) - 0.013 * (1.0 - k), BONE); a = vec3(0.030, -0.095, 0.050); n = vec3(0.036, -0.130, 0.078); e = vec3(0.008, -0.160, 0.088); U(capk(q, a, n, k) - 0.010, CHITIN); U(capk(q, n, e, k) - 0.009 * (1.0 - k), BONE); }
  for(int i = 0; i < 4; i++) U(cap(q, vec3(0.006 + 0.009 * float(i), -0.088 + 0.004 * float(i), 0.082 - 0.007 * float(i)), vec3(0.006 + 0.008 * float(i), -0.110 + 0.005 * float(i), 0.080 - 0.007 * float(i)), 0.0042, 0.0008), BONE);
  // Long feelers
  { float k; vec3 a = vec3(0.026, 0.110, 0.040), n = vec3(0.110, 0.300, 0.050), e = vec3(0.330, 0.360, -0.020); U(capk(q, a, n, k) - 0.0048, CHITIN); U(capk(q, n, e, k) - 0.0046 * (1.0 - 0.8 * k), CHITIN); }
}
