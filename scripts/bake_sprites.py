"""Draws the figures of the jutsu Arise and puts the picture into dojutsu-studio/index.html.

The figures are 3D models written as distance functions (scripts/sprites/*.glsl). Drawing them takes about a minute, so the
page holds a finished picture instead: gray, three parts one below the other (light of the eye, soft light, distance to the
outline and, above 0.85, what glows). AR_BOX and AR_TILE in the shader of the jutsu hold the same numbers as FIGS here.

Needs numpy, scipy, Pillow, Playwright and Chrome.

    python scripts/bake_sprites.py             draw everything and write the page (then run scripts/build.py)
    python scripts/bake_sprites.py --look out  only save a colored preview of each figure into the folder "out"
"""
import argparse, base64, io, pathlib, re, sys
import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright
from scipy.ndimage import distance_transform_edt as edt

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC, PAGE = ROOT / "scripts/sprites", ROOT / "dojutsu-studio/index.html"
# name, file, FIG, box in units of the model (left, bottom, right, top; a man is 2 high), turn, side of the light, size and place in a part
FIGS = [("knight-commander", "knight.glsl", 0, (-0.80, -0.05, 0.70, 2.35), 0.35, 1, (610, 976), (0, 0)),
        ("insect-commander", "beast.glsl", 9, (-1.02, -0.05, 1.02, 2.51), -0.32, -1, (777, 976), (614, 0)),
        ("knight", "knight.glsl", 1, (-0.80, -0.05, 0.80, 2.35), 0.35, 1, (244, 366), (0, 980)),
        ("spearman", "knight.glsl", 2, (-0.80, -0.05, 0.80, 2.35), 0.35, 1, (244, 366), (248, 980)),
        ("mage", "knight.glsl", 3, (-0.80, -0.05, 0.80, 2.35), 0.35, 1, (244, 366), (496, 980)),
        ("brute", "knight.glsl", 4, (-0.95, -0.05, 0.80, 2.575), 0.35, 1, (244, 366), (744, 980))]
PART_W, PART_H, SAMPLES, QUALITY = 1391, 1350, 3, 70

# Draws one figure in tiles of 256 px, so that no single draw call takes long
DRAW = """async ([src, W, H, box, yaw, key]) => {
  const T = 256, cv = document.createElement('canvas'); cv.width = cv.height = T; const gl = cv.getContext('webgl2', {antialias: false});
  const shader = (type, s) => { const x = gl.createShader(type); gl.shaderSource(x, s); gl.compileShader(x); return x; };
  const p = gl.createProgram(), fs = shader(gl.FRAGMENT_SHADER, src);
  gl.attachShader(p, shader(gl.VERTEX_SHADER, '#version 300 es\\nvoid main(){ vec2 q = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); gl_Position = vec4(q * 2.0 - 1.0, 0, 1); }'));
  gl.attachShader(p, fs); gl.linkProgram(p);
  if(!gl.getProgramParameter(p, gl.LINK_STATUS)) return {error: gl.getShaderInfoLog(fs) + gl.getProgramInfoLog(p)};
  gl.bindFramebuffer(gl.FRAMEBUFFER, gl.createFramebuffer());
  for(let i = 0; i < 2; i++){ gl.bindTexture(gl.TEXTURE_2D, gl.createTexture()); gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA8, T, T);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0 + i, gl.TEXTURE_2D, gl.getParameter(gl.TEXTURE_BINDING_2D), 0); }
  gl.drawBuffers([gl.COLOR_ATTACHMENT0, gl.COLOR_ATTACHMENT1]); gl.useProgram(p); gl.bindVertexArray(gl.createVertexArray()); gl.viewport(0, 0, T, T);
  const u = (n) => gl.getUniformLocation(p, n), out = [new Uint8Array(W * H * 4), new Uint8Array(W * H * 4)], tile = new Uint8Array(T * T * 4);
  gl.uniform2f(u('uView'), W, H); gl.uniform4f(u('uBox'), ...box); gl.uniform1f(u('uYaw'), yaw); gl.uniform1f(u('uPitch'), 0.06); gl.uniform3f(u('uKey'), ...key);
  for(let y = 0; y < H; y += T) for(let x = 0; x < W; x += T){
    gl.uniform2f(u('uOrg'), x, y); gl.drawArrays(gl.TRIANGLES, 0, 3);
    for(let k = 0; k < 2; k++){ gl.readBuffer(gl.COLOR_ATTACHMENT0 + k); gl.readPixels(0, 0, T, T, gl.RGBA, gl.UNSIGNED_BYTE, tile);
      const h = Math.min(T, H - y), w = Math.min(T, W - x); for(let j = 0; j < h; j++) out[k].set(tile.subarray(j * T * 4, j * T * 4 + w * 4), ((y + j) * W + x) * 4); }
    await new Promise(r => setTimeout(r, 0)); }
  const text = (a) => { let s = ''; for(let i = 0; i < a.length; i += 32768) s += String.fromCharCode(...a.subarray(i, i + 32768)); return btoa(s); };
  return {light: text(out[0]), info: text(out[1])}; }"""


def draw(page, fig):
    name, file, number, box, yaw, side, (w, h), _ = fig
    source = "".join((SRC / f).read_text("utf-8") + (f"#define FIG {number}\n" if f == "lib.glsl" else "") for f in ("lib.glsl", file, "main.glsl"))
    r = page.evaluate(DRAW, [source, w * SAMPLES, h * SAMPLES, box, yaw, [0.82 * side, 0.30, 0.30]])
    if "error" in r:
        sys.exit(f"{name}: {r['error'][:2000]}")
    light, info = (np.frombuffer(base64.b64decode(r[k]), np.uint8).reshape(h * SAMPLES, w * SAMPLES, 4)[::-1].astype(np.float32) / 255 for k in ("light", "info"))
    light = np.concatenate([light[..., :3] ** 2 * 4, light[..., 3:]], 2)           # stored as a square root
    down = lambda x: x.reshape(h, SAMPLES, w, SAMPLES, -1).mean((1, 3))
    return down(light), down(info), light[..., 3] > 0.5


def parts(fig, light, info, solid):
    """The three parts of one figure, 0 to 1"""
    box, (w, h) = fig[3], fig[6]
    d = np.where(solid, 0.5 - edt(solid), edt(~solid) - 0.5) * (box[3] - box[1]) / solid.shape[0]
    d = d.reshape(h, SAMPLES, w, SAMPLES).mean((1, 3))
    edge = np.where(d < 0.012, np.clip(0.6 - d / 0.048, 0, 0.85), np.clip(0.35 - (d - 0.012) * 0.35 / 0.15, 0, 1))   # fine at the outline, coarse outside
    cover = np.maximum(light[..., 3], 1e-3); outside = light[..., 3] < 0.02
    near = tuple(edt(outside, return_distances=False, return_indices=True))
    fill = lambda q: np.where(d > 0.014, 0, (q / cover)[near])                      # goes on a little outside, so that the edge does not get dark
    glow = info[..., 0] / cover
    return (np.sqrt(np.clip(fill(light[..., 0]) / 2.0, 0, 1)), np.sqrt(np.clip(fill(light[..., 1] * 0.75 + light[..., 2] * 0.36) / 1.2, 0, 1)),
            np.maximum(edge, np.where(outside | (glow < 0.02), 0, 0.85 + 0.15 * np.clip(glow, 0, 1))))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--look", type=pathlib.Path); a = ap.parse_args()
    sheet = np.zeros((3, PART_H, PART_W), np.float32)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", args=["--use-gl=angle", "--use-angle=vulkan"])   # Direct3D needs minutes to compile the models
        page = browser.new_page()
        for fig in FIGS:
            light, info, solid = draw(page, fig); (w, h), (x, y) = fig[6:]
            for k, q in enumerate(parts(fig, light, info, solid)):
                sheet[k, y:y + h, x:x + w] = q
            print("drawn:", fig[0])
            if a.look:
                a.look.mkdir(parents=True, exist_ok=True); k, rim, soft, c = (light[..., i:i + 1] for i in range(4)); v = np.array([0.56, 0.16, 1.0])
                pic = v * (0.12 * (1 - c) + (1 - np.exp(-1.2 * k)) * 0.75 + rim * 0.75 + soft * 0.40) + np.clip(k - 0.55, 0, 1.2) * 0.8 + info[..., :1]
                Image.fromarray((np.clip(pic, 0, 1) * 255).astype(np.uint8)).save(a.look / f"{fig[0]}.png")
        browser.close()
    if a.look:
        return
    out = io.BytesIO(); Image.fromarray((np.concatenate(sheet) * 255 + 0.5).astype(np.uint8)).convert("RGB").save(out, "WEBP", quality=QUALITY, method=6)
    html = PAGE.read_bytes().decode("utf-8")
    html, n = re.subn(r'(<script id="sprite-arise" type="text/plain">)[^<]*', lambda m: m[1] + base64.b64encode(out.getvalue()).decode(), html)
    assert n == 1, "The page has no element for the picture"
    PAGE.write_bytes(html.encode("utf-8")); print(f"{len(out.getvalue()) // 1024} KB written to {PAGE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
