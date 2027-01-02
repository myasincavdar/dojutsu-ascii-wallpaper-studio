# Contributing

Bug reports, new eyes, fixes and documentation changes are welcome. Please read the
[code of conduct](./CODE_OF_CONDUCT.md) first. Report security problems privately as described in
[SECURITY.md](./SECURITY.md), not in a public issue.

## Language

Please write code, comments, commit messages, issues and pull requests in English, so that everyone can follow
them. Simple English is fine.

Keep comments and documentation plain and factual: say what the code does and why, without marketing words,
exclamation marks or capitals for emphasis.

## How the project is built

`dojutsu-studio/index.html` is the single source: the eyes, shaders, themes, presets, the Studio panel and the
handling of Lively and Wallpaper Engine properties are all in this file. These files are generated from it by
`scripts/build.py`, so don't edit them by hand:

- `dojutsu-studio/config.json`, `LivelyInfo.json` and `LivelyProperties.json`
- everything in `wallpaper-engine/` except `preview.gif` (project.json and copies of index.html, config.json,
  LICENSE, NOTICE.md)
- the eye data in `gallery.html` (between `EYES_DATA_START` and `EYES_DATA_END`)
- the three ZIP packages

Lively and Wallpaper Engine property labels and options live in `scripts/build.py`.

## Setup

The build and the quick checks run on any OS with Python 3.14 (the version CI uses). The full test suite needs
Windows and Google Chrome (or Playwright's Chromium: `python -m playwright install chromium`).

```bash
pip install -r requirements-test.txt
python scripts/build.py                     # regenerate every generated file and the 3 ZIPs
python scripts/verify_all.py                # full suite: static checks + real Chrome (WebGL2) runtime tests, 4 groups at once
python scripts/verify_all.py --parts studio,phone   # only parts of the tests in Chrome (--help lists them)
python scripts/verify_all.py --static-only  # quick checks without a browser
python scripts/verify_all.py --engines firefox,webkit   # every eye and jutsu in other browsers, on any system
```

Open `dojutsu-studio/index.html` in Chrome or Edge to try your change; press C for the Studio panel.
To test in a real host, import `DOJUTSU-STUDIO-Lively.zip` in Lively, or open the `wallpaper-engine` folder with the
Wallpaper Engine editor. The screen saver is built with `windows-standalone\build-scr.bat`.

## Before you open a pull request

1. Run `python scripts/build.py` and commit the generated files too. CI fails if they are out of date.
2. Run `python scripts/verify_all.py` (or at least `--static-only` if you have no GPU) and make sure it ends with
   `ALL CHECKS PASSED`.
3. Keep one topic per pull request and describe how you tested it. For visual changes, add a screenshot or a short GIF.

## Rules the page and the test suite enforce

- No `innerHTML`, `eval` or `alert` / `prompt` / `confirm`: the page runs under a strict Content-Security-Policy, and
  native dialogs are invisible inside wallpaper hosts.
- No network access except the optional RGB bridge on `127.0.0.1` / `localhost`. No analytics, CDNs or web fonts.
- New features are off by default, so the wallpaper stays light for people who don't use them.
- Every new Lively / Wallpaper Engine property needs a `case '<name>':` handler in `index.html`.
- GLSL must be portable: no `pow(x, 2.0)` (undefined for negative `x`), and `smoothstep(a, b, x)` needs `a < b`.
- Windows `.bat` files keep CRLF line endings (`.gitattributes` handles this).

## Adding a new eye

1. Write its fragment shader as a new `#elif EYE_ID == <n>` block in the scene shader (`<script id="fs-scene">`).
2. Add an entry to `const EYES = [...]` with a unique `id`, the `shader` number, category, titles and theme.
3. Add the `id` to the end of `LIVELY_EYE_ORDER` and `LIVELY_SECOND_EYES` (the "Lock a single eye" and "Right eye" lists
   in Lively and Wallpaper Engine, which store the position in the list) and, if it fits, to a preset in
   `DEFAULT_PRESETS`.
4. Optionally give it a shorter dropdown label in `EYE_DROPDOWN_LABELS` in `scripts/build.py`.
5. Draw its picture for the gallery: `python scripts/render_previews.py --gallery <id>`.
6. Run the build and the full test suite: every eye must compile and render without errors.

## Adding a jutsu

1. Write the effect as a new block before the main script:
   `<script id="fsj-<name>" type="x-shader/x-jutsu" data-jutsu="<id>">`. The code is added to the compositing shader
   and defines `jutsuWarp()` (moves the cell that is read, before the glyphs are drawn) and `jutsuOverlay()` (paints
   over the finished image). The existing blocks show the uniforms (`uJutsuT`, `uJutsuTarget`, `uJutsuCol` and so on)
   and the helpers (`jIn`, `jOut`, `jInk` for drawing in characters, `jLoop` for noise around a circle, which has no
   seam where the angle jumps). Each jutsu is compiled into its own program, the first time an eye that can cast it is
   shown.
   Two options make a jutsu faster. When costly values depend only on the character cell, work them out in
   `jutsuCells()` below a `#define JUTSU_CELLS` and read them with `jCells()`: they are then computed once per cell
   instead of once per pixel (see `fsj-byakugan`). `data-noise-table` on the script tag lets `n2()` read a table; it
   repeats after 512 cells and does not help every jutsu, so measure it (`n2h()` never uses the table).
   Shapes that are too costly for a shader can come from a picture: `data-sprite="<id>"` names a script element with a gray
   WebP in base64, which the shader reads as `uSprite`; the cast waits until it is decoded. The figures of Arise are 3D
   models in `scripts/sprites/`, drawn by `scripts/bake_sprites.py`.
   Use `px` for the position, never `gl_FragCoord`: `px` counts screen pixels also when the picture is drawn at a lower
   resolution. Look at the jutsu at *Resolution* 50 % too.
2. Add the id to the `JUTSU` catalog (name, length, `'eye'` or `'gaze'` for where it happens, shake and flash) and to
   the lists of the eyes that cast it in `EYE_JUTSUS`.
3. Append the id to `LIVELY_JUTSU_OVERRIDES` (only at the end: the hosts store the position in that list), add an
   option with the same label to the `sel-jutsu-type` select in the Studio panel and to `JUTSU_LABELS` in
   `scripts/build.py`.
4. Run the build and the full test suite. It checks that every jutsu has shader code and compiles, shows on screen
   while it runs and ends cleanly.

Options in the Lively and Wallpaper Engine dropdowns (atmospheres, character sets, jutsu, combo presets and so on)
come from the `LIVELY_*` tables near the end of `index.html`. Each entry needs a label in the matching table in
`scripts/build.py`; the build stops with an error if one is missing.

## Releasing

1. Set `VERSION` in `scripts/build.py` and the version in `windows-standalone/DojutsuStudio.cs`,
   `lively-rename-fix/LivelyRenameFix.cs`, `lively-rename-fix/LivelyRenameFix.manifest` and
   `.github/ISSUE_TEMPLATE/bug_report.yml`, add the changes to `CHANGELOG.md`, run the build and the tests, and commit.
2. Push a tag `v<VERSION>` (for example `v12`). The release workflow builds every package, the checksums and the
   provenance attestation, and creates a draft release. Running it again updates the files of that draft.
3. Build the Android app with the project's own signing key, which is not in git: `python scripts/build_android.py
   --keystore KEY.jks --version 11.7`. Attach `DOJUTSU-STUDIO-Android.apk` to the draft and add its checksum to
   `SHA256SUMS.txt`. Phones only accept an update that is signed with the same key.
4. Attach the large files that are not in git:
   `gh release upload v<VERSION> DOJUTSU-STUDIO-demo.mp4 DOJUTSU-STUDIO-stills.zip`, then publish the draft.
5. Wallpaper Engine: open `wallpaper-engine/project.json` in the Wallpaper Engine editor and share it to the
   Workshop. After the first upload, copy the `workshopid` the editor writes into `project.json` to `WE_WORKSHOP_ID`
   in `scripts/build.py`, so later builds keep it and updates go to the same Workshop item.
6. GitHub Pages (once): *Settings → Pages → Deploy from a branch → `main` / root*. The site root redirects to the
   gallery that the README links to.

## Fan art and copyright

This is a non-commercial fan project. Every eye is drawn by shader code. Please don't add images,
screenshots, scans, sprites, audio, fonts or logos taken from anime, games or other copyrighted works. Character and
series names are used only to identify what an eye is inspired by.

## License

By contributing you agree that your contribution is released under the project's license, the
[GNU General Public License v3.0](./LICENSE) or any later version.
