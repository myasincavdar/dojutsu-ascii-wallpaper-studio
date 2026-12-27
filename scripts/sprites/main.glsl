float map(vec3 p){
  gD = 1e3; gM = 0; gX = 0.0;
  figure(p);
  return gD;
}
vec3 grad(vec3 p, float e){ vec2 k = vec2(1, -1); return normalize(k.xyy * map(p + k.xyy * e) + k.yyx * map(p + k.yyx * e) + k.yxy * map(p + k.yxy * e) + k.xxx * map(p + k.xxx * e)); }
vec3 turn(vec3 p){ p.yz = R2(uPitch) * p.yz; p.xz = R2(uYaw) * p.xz; return p; }     // picture -> figure
vec3 turnBack(vec3 p){ p.xz = R2(-uYaw) * p.xz; p.yz = R2(-uPitch) * p.yz; return p; }
float gauss(float x, float w){ x /= w; return exp(-x * x); }
// What shines on the figure: a = the great eye (a wide lens of light), b = the haze around the horizon behind it, c = a weak light in front
vec3 envi(vec3 d, float rough){
  vec3 k = normalize(uKey), u = normalize(cross(vec3(0, 1, 0), k)), v = cross(k, u);
  float w = 0.16 + rough * 0.75, f = dot(d, k);
  float eye = f > 0.0 ? smoothstep(1.0 + w, 1.0 - w, length(vec2(dot(d, u) / 0.80, dot(d, v) / 0.52))) / (1.0 + 2.2 * rough) : 0.0;
  float haze = gauss(d.y - 0.02, 0.26 + 0.5 * rough) * smoothstep(0.35, -0.55, d.z);
  float front = smoothstep(0.45 - 0.35 * rough, 1.0, dot(d, normalize(vec3(-sign(uKey.x) * 0.30, 0.45, 0.80)))) + 0.20 * smoothstep(-0.3, 1.0, d.y);
  return vec3(eye, haze, front);
}
void main(){
  vec2 uv = (gl_FragCoord.xy + uOrg) / uView, xy = mix(uBox.xy, uBox.zw, uv);
  o0 = vec4(0.0); o1 = vec4(0.0);
  vec3 ro = turn(vec3(xy, 3.0)), rd = turn(vec3(0, 0, -1));
  float t = 0.0; bool hit = false;
  for(int i = 0; i < 260; i++){ float d = map(ro + rd * t); if(d < 0.0004){ hit = true; break; } t += d * STEP; if(t > 6.0) break; }
  if(!hit) return;
  vec3 p = ro + rd * t; map(p); int m = gM; float ex = gX;
  vec3 n = grad(p, 0.0007), v = -rd;
  // Hammered metal, scratches, weave, strands
  vec3 bn = vec3(vn(p * 60.0), vn(p * 60.0 + 9.0), vn(p * 60.0 + 17.0)) - 0.5, sn = vec3(vn(p * vec3(210, 35, 210)), vn(p * vec3(210, 35, 210) + 5.0), vn(p * vec3(210, 35, 210) + 11.0)) - 0.5;
  float rough = 0.30, metal = 1.0, alb = 0.0;
  if(m == STEEL){ n = normalize(n + bn * 0.10 + sn * 0.07); rough = 0.22 + 0.22 * fbm(p * 24.0); }
  else if(m == TRIM){ n = normalize(n + bn * 0.05); rough = 0.16; metal = 1.5; }
  else if(m == BLADE){ n = normalize(n + sn * 0.05); rough = 0.10; metal = 1.6; }
  else if(m == MAIL){ vec2 q = vec2(atan(p.x, p.z + 0.4) * 34.0, p.y * 70.0); q.x += 0.5 * mod(floor(q.y), 2.0); q = fract(q) - 0.5; n = normalize(n + 0.55 * vec3(q.x, -q.y, 0.0) * smoothstep(0.62, 0.2, length(q))); rough = 0.42; metal = 0.75; }
  else if(m == CLOTH){ n = normalize(n + (vec3(vn(p * 14.0), vn(p * 14.0 + 3.0), vn(p * 14.0 + 8.0)) - 0.5) * 0.25 + sn * 0.10); rough = 1.0; metal = 0.0; alb = 0.80; }
  else if(m == HAIR){ rough = 0.45; metal = 0.55; alb = 0.45; }
  else if(m == CHITIN){ n = normalize(n + bn * 0.12); rough = 0.20 + 0.25 * fbm(p * 18.0 + 4.0); metal = 0.95; alb = 0.10; }
  else if(m == BONE){ rough = 0.26; metal = 1.0; alb = 0.5; }
  else if(m == SKIN){ n = normalize(n + bn * 0.22); rough = 0.55; metal = 0.35; alb = 0.40; }
  else if(m == WOOD){ rough = 0.6; metal = 0.3; alb = 0.3; }
  else if(m == DARK){ rough = 1.0; metal = 0.05; alb = 0.02; }
  float ao = 1.0, sc = 1.0; for(int i = 1; i <= 6; i++){ float h = 0.012 * float(i) * float(i) * 0.55 + 0.004; ao -= max(h - map(p + n * h), 0.0) * sc * 5.0; sc *= 0.62; } ao = clamp(ao, 0.0, 1.0);
  vec3 K = normalize(turn(normalize(uKey)));
  float sh = 1.0, st = 0.02; for(int i = 0; i < 44; i++){ float d = map(p + n * 0.004 + K * st); sh = min(sh, 9.0 * d / st); st += clamp(d, 0.008, 0.08); if(sh < 0.01 || st > 1.6) break; } sh = clamp(sh, 0.0, 1.0);
  vec3 vn_ = turnBack(n), vr = reflect(vec3(0, 0, -1), vn_);
  float nv = clamp(vn_.z, 0.0, 1.0), fr = pow(1.0 - nv, 4.0);
  vec3 e = envi(vr, rough), dfl = envi(vn_, 1.0);
  float nk = max(dot(vn_, normalize(uKey)), 0.0);
  float spec = metal * mix(1.35, 1.8, fr);
  float key = e.x * spec * (0.25 + 0.75 * sh) + nk * sh * (0.16 + 0.95 * alb) + 0.25 * dfl.x * (0.4 + alb);
  float rim = e.y * (metal * 0.55 + 0.25) * (0.25 + 0.75 * fr) + fr * 0.35 * dfl.y;
  float fill = e.z * spec * 0.8 + (0.16 + alb) * (0.45 * dfl.z + 0.30 * nv);
  float em = m == EYE ? 1.0 : (m == GEM ? 0.55 + 0.45 * nv : 0.0);
  if(m == WING){ float vein = ex; key = 0.10 + 0.75 * vein; rim = 0.25 + 0.5 * vein; fill = 0.30 * vein + 0.06; ao = 1.0; }
  if(m == BLADE){ float b = dot(vn_, normalize(vec3(0.8, 0.2, 0.6))); key = max(key, 0.30 + 1.5 * smoothstep(0.55, 1.0, b)); fill = max(fill, 0.35); }
  if(m == EYE){ key = rim = fill = 0.0; }
  key *= mix(0.45, 1.0, ao); rim *= ao; fill *= ao * ao;
  o0 = vec4(sqrt(clamp(vec3(key, rim, fill) / 4.0, 0.0, 1.0)), 1.0);
  o1 = vec4(em, ao, float(m) / 16.0, m == WING ? 0.5 : 1.0);
}
