# Security policy

## Supported versions

Only the latest release receives security fixes. Please check that the problem still exists in the newest release
(see the repository's Releases page) before you report it.

## Reporting a vulnerability

Please don't open a public issue for security problems. Report them privately through GitHub: open the
repository's Security tab and click *Report a vulnerability*. Only the maintainers can see the report.

Please include:

- which part is affected (see the list below) and the version you tested;
- the steps to reproduce the problem, or a proof of concept;
- what an attacker could do with it, and under which conditions (for example "any web page open in the same browser").

You will get an answer in the private report. When a fix is ready it ships in a new release, and the advisory is
published with credit to you, unless you prefer to stay anonymous.

## Verifying a download

The ZIP packages of a release are built by GitHub Actions from the tagged source. Each release includes `SHA256SUMS.txt`,
and every ZIP package has a signed build provenance attestation. With the GitHub CLI you can check that a file was built by this
repository's release workflow:

```bash
gh attestation verify DOJUTSU-STUDIO-Windows.zip --owner myasincavdar
```

On Windows you can compare a checksum with `Get-FileHash DOJUTSU-STUDIO-Windows.zip` (PowerShell).

The Android app is built from the same source, but signed outside of GitHub, so that the signing key is never stored
there. It has no attestation. `apksigner verify --print-certs DOJUTSU-STUDIO-Android.apk` (Android SDK) must show this
SHA-256 digest of the certificate:

```text
e5b2e4c49c6579fb02402d5b2e0d09f9ba7ee594ff70e0789240e8dbacf4d887
```

## Scope

Everything runs locally on the user's PC or phone. These parts are in scope:

| Part | What to look at |
|---|---|
| Studio page (`dojutsu-studio/index.html`) | Content-Security-Policy bypasses, script injection through `config.json`, URL parameters, saved settings, Now-Playing text or host properties, the `postMessage` bridge used by `gallery.html` |
| RGB bridge (`rgb-bridge/dojutsu_rgb_bridge.py`) | The local HTTP server on `127.0.0.1:17420`: requests from other web pages (CSRF), DNS rebinding, reading bridge or device data from a web page, crashes caused by a request, access tokens (Hyperion, Home Assistant) that are shown or sent anywhere but to the given address |
| Windows screen saver (`windows-standalone/DojutsuStudio.cs`) | Getting past a password-protected screen saver (the browser must never receive input), how it finds and starts Chrome / Edge, the browser profile it uses, `dojutsu-path.txt` |
| Rename fix for Lively (`lively-rename-fix/LivelyRenameFix.cs`) | Reaching windows other than Lively's web player and the desktop, its autostart entry, other programs that use its mutex or event |
| Android app (`android/`) | Links or other apps that make the app open a foreign page or read its settings |
| Scripts (`windows-standalone/*.bat`, `rgb-bridge/*.bat`, `rgb-bridge/start-rgb-bridge.sh`) | Unsafe handling of paths or registry values |
| Release packages and GitHub Actions workflows | Anything that could change what users download |

Out of scope: problems in Lively Wallpaper, Wallpaper Engine, Chrome / Edge / WebView2, OpenRGB, Razer Synapse,
SteelSeries GG, OpenRazer, WLED, Hyperion, HyperHDR or Home Assistant themselves. Please report those to their own projects.
