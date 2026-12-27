// Dojutsu ASCII Wallpaper Studio - Windows Screen Saver host (.scr)
// Build (no SDK needed, uses the C# compiler that ships with Windows' .NET Framework 4.x):
//   windows-standalone\build-scr.bat
//
// Screen saver arguments (sent by Windows):
//   /s        run full-screen
//   /c[:hwnd] configure: a small settings window (graphics card, monitors) with a button that opens the Studio in an
//             app window
//   /p <hwnd> small preview in Settings (not supported: exits cleanly)
//
// The page runs in Chrome or Edge in kiosk mode with a dedicated, persistent browser profile
// (%LOCALAPPDATA%\DojutsuStudio\BrowserProfile), so settings saved in the Studio panel (/c or the
// launcher) are also used by the screen saver.
//
// By default the eye is on the primary monitor and the others are black. With "Show the eye on every monitor" each other
// monitor gets a browser of its own: a second window of the same browser would open on the primary monitor again. Those
// browsers have profiles of their own (MonitorProfile-02, ...) that get a copy of the Studio settings at every start.
//
// Security: a password-protected screen saver only locks the session when it ends, and every window the browser
// opens appears on the screen saver's desktop with the user's rights. Browser shortcuts (Ctrl+N new window, Ctrl+O
// file dialog, ...) would therefore get past the lock screen. So the browser never receives input: top-most "input
// shield" windows cover every monitor (practically invisible over a monitor that shows the eye, black over the others)
// and keep the keyboard focus and the mouse, and the first key, click, wheel or touch on them ends the
// screen saver by terminating the browser at once. Mouse travel
// beyond MoveThresholdPx (physical pixels, DPI-aware) ends it too, so small jitter never does. No global keyboard or
// mouse hooks are used.
using System;
using System.Diagnostics;
using System.IO;
using System.Management;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Drawing;
using System.Collections.Generic;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Dojutsu ASCII Wallpaper Studio Screen Saver")]
[assembly: AssemblyDescription("Runs the Dojutsu ASCII Wallpaper Studio page full-screen as a Windows screen saver.")]
[assembly: AssemblyProduct("Dojutsu ASCII Wallpaper Studio")]
[assembly: AssemblyCopyright("Copyright (C) 2026 myasincavdar. GPL-3.0-or-later")]
[assembly: AssemblyVersion("11.0.0.0")]
[assembly: AssemblyFileVersion("11.0.0.0")]

static class DojutsuScreenSaver {
    [StructLayout(LayoutKind.Sequential)]
    struct POINT { public int X; public int Y; }

    [DllImport("user32.dll")] static extern bool GetCursorPos(out POINT lpPoint);
    [DllImport("user32.dll")] static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr value);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int MessageBoxW(IntPtr hWnd, string text, string caption, uint type);
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] static extern bool BringWindowToTop(IntPtr hWnd);
    [DllImport("user32.dll")] static extern bool LockSetForegroundWindow(uint uLockCode);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hWnd, IntPtr lpdwProcessId);
    [DllImport("user32.dll")] static extern bool AttachThreadInput(uint idAttach, uint idAttachTo, bool fAttach);
    [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
    [StructLayout(LayoutKind.Sequential)]
    struct RECT { public int Left; public int Top; public int Right; public int Bottom; }
    [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr hWnd, IntPtr after, int x, int y, int cx, int cy, uint flags);
    const uint SWP_NOZORDER = 0x4, SWP_NOACTIVATE = 0x10;
    const uint LSFW_LOCK = 1;

    const int MoveThresholdPx = 24;   // cursor travel (physical px) that ends the screen saver
    const string ExitTitle = "DOJUTSU_SCR_EXIT";
    const int GraceMs = 1500;         // ignore mouse travel while the full-screen window is appearing
    const string Title = "Dojutsu ASCII Wallpaper Studio";

    static string FindStudioHtml() {
        string baseDir = AppDomain.CurrentDomain.BaseDirectory;
        string pathHint = Path.Combine(baseDir, "dojutsu-path.txt");
        try {
            if (File.Exists(pathHint)) {
                string custom = File.ReadAllText(pathHint).Trim().Trim('"');
                if (custom.Length > 0 && File.Exists(custom)) return custom;
            }
        } catch {}
        string[] candidates = {
            Path.GetFullPath(Path.Combine(baseDir, "..", "dojutsu-studio", "index.html")),
            Path.Combine(baseDir, "dojutsu-studio", "index.html"),
            Path.Combine(baseDir, "index.html")
        };
        foreach (string c in candidates) if (File.Exists(c)) return c;
        return null;
    }

    // The path Windows registers for an executable ("App Paths"), current user first
    static string AppPath(string exe) {
        foreach (RegistryKey root in new[] { Registry.CurrentUser, Registry.LocalMachine }) {
            try {
                using (RegistryKey k = root.OpenSubKey(@"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\" + exe)) {
                    string p = k == null ? null : k.GetValue(null) as string;
                    if (!string.IsNullOrEmpty(p)) {
                        p = p.Trim().Trim('"');
                        if (File.Exists(p)) return p;
                    }
                }
            } catch {}
        }
        return null;
    }

    static string FindBrowser() {
        string pf = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles);
        string pf86 = Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86);
        string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        string[] paths = {
            Path.Combine(pf, "Google", "Chrome", "Application", "chrome.exe"),
            Path.Combine(pf86, "Google", "Chrome", "Application", "chrome.exe"),
            Path.Combine(local, "Google", "Chrome", "Application", "chrome.exe"),   // per-user Chrome install
            AppPath("chrome.exe"),                                                    // Beta / Dev / Canary, other folders
            Path.Combine(pf86, "Microsoft", "Edge", "Application", "msedge.exe"),
            Path.Combine(pf, "Microsoft", "Edge", "Application", "msedge.exe"),
            AppPath("msedge.exe")
        };
        foreach (string p in paths) if (!string.IsNullOrEmpty(p) && File.Exists(p)) return p;
        return null;
    }

    static string ProfileDir() {
        return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "DojutsuStudio", "BrowserProfile");
    }

    // Chromium keeps "lockfile" open exclusively while a browser uses the profile.
    static bool ProfileInUse(string dir) {
        string lockFile = Path.Combine(dir, "lockfile");
        if (!File.Exists(lockFile)) return false;
        try { using (new FileStream(lockFile, FileMode.Open, FileAccess.ReadWrite, FileShare.None)) {} return false; }
        catch (IOException) { return true; }
        catch { return false; }
    }

    static string Quote(string s) { return "\"" + s.Replace("\"", "") + "\""; }

    // While a Studio window holds the profile, the screen saver uses a temporary one: give it a copy of the saved
    // settings (Chromium's Local Storage files; all but LOCK can be read while the other browser runs).
    static void CopyLocalStorage(string fromProfile, string toProfile) {
        try {
            string src = Path.Combine(fromProfile, "Default", "Local Storage", "leveldb");
            string dst = Path.Combine(toProfile, "Default", "Local Storage", "leveldb");
            if (Directory.Exists(dst)) Directory.Delete(dst, true);   // an older copy: its files must not mix with the new ones
            if (!Directory.Exists(src)) return;
            Directory.CreateDirectory(dst);
            foreach (string f in Directory.GetFiles(src)) {
                string name = Path.GetFileName(f);
                if (name.Equals("LOCK", StringComparison.OrdinalIgnoreCase)) continue;
                try { File.Copy(f, Path.Combine(dst, name), true); } catch {}
            }
        } catch {}
    }

    // Temporary profiles are removed at the next start, not at exit: deleting them would delay the lock screen
    // of a password-protected screen saver, which Windows shows only when this process has exited.
    static void DeleteOldTempProfiles() {
        try {
            foreach (string d in Directory.GetDirectories(Path.GetTempPath(), "DojutsuStudio_SCR_*")) {
                try { Directory.Delete(d, true); } catch {}   // still in use: tried again next time
            }
        } catch {}
    }

    static string CommonArgs(string profile) {
        // --allow-file-access-from-files: lets the page read its own config.json over file:// (this dedicated
        // profile only ever opens the local studio page).
        return "--user-data-dir=" + Quote(profile) +
               " --no-first-run --no-default-browser-check --hide-crash-restore-bubble --disable-session-crashed-bubble" +
               " --noerrdialogs --disable-features=Translate --autoplay-policy=no-user-gesture-required --allow-file-access-from-files" +
               GpuArgs();
    }

    // Graphics card: HKCU\Software\DojutsuStudio, value GpuPreference = auto, low or high (set in the /c window, also
    // read by Launch-Dojutsu-Studio.bat). On computers with two graphics cards Windows usually gives browsers the
    // integrated one, and a web page cannot ask for another (Chrome and Edge ignore WebGL's powerPreference on
    // Windows). These switches choose the card for the whole browser process; a per-app choice for the browser in
    // Windows Settings > Display > Graphics overrides them (tested with Chrome on Windows 11).
    const string SettingsKey = @"Software\DojutsuStudio";

    internal static string ReadGpuPreference() {
        try {
            using (RegistryKey k = Registry.CurrentUser.OpenSubKey(SettingsKey)) {
                string v = k == null ? null : k.GetValue("GpuPreference") as string;
                if (v == "low" || v == "high") return v;
            }
        } catch {}
        return "auto";
    }

    // Value AllMonitors (DWORD): 1 = the eye on every monitor, otherwise only on the primary one
    internal static bool ReadAllMonitors() {
        try {
            using (RegistryKey k = Registry.CurrentUser.OpenSubKey(SettingsKey)) {
                object v = k == null ? null : k.GetValue("AllMonitors");
                return v is int && (int)v == 1;
            }
        } catch { return false; }
    }

    static void WriteSettings(string gpu, bool allMonitors) {
        using (RegistryKey k = Registry.CurrentUser.CreateSubKey(SettingsKey)) {
            k.SetValue("GpuPreference", gpu, RegistryValueKind.String);
            k.SetValue("AllMonitors", allMonitors ? 1 : 0, RegistryValueKind.DWord);
        }
    }

    static string GpuArgs() {
        switch (ReadGpuPreference()) {
            case "high": return " --force_high_performance_gpu";
            case "low": return " --force_low_power_gpu";
            default: return "";
        }
    }

    // The Screen Saver Settings window passes its handle as /c:hwnd (or /c hwnd); the settings window is shown over it
    static IntPtr ConfigureParent(string[] args) {
        string s = args.Length > 0 && args[0].Length > 3 && args[0][2] == ':' ? args[0].Substring(3) : (args.Length > 1 ? args[1] : null);
        long v;
        return s != null && long.TryParse(s.Trim(), out v) ? new IntPtr(v) : IntPtr.Zero;
    }

    sealed class WindowHandle : IWin32Window {
        readonly IntPtr h;
        public WindowHandle(IntPtr h) { this.h = h; }
        public IntPtr Handle { get { return h; } }
    }

    // The browser process that owns a profile: its command line names the (unique) --user-data-dir and has no --type=.
    static Process FindBrowserProcess(string browserExe, string profile) {
        try {
            string query = "SELECT ProcessId, CommandLine FROM Win32_Process WHERE Name='" + Path.GetFileName(browserExe).Replace("'", "") + "'";
            using (var searcher = new ManagementObjectSearcher(query)) {
                searcher.Options.Timeout = TimeSpan.FromSeconds(2);   // a broken WMI service must not hang the screen saver
                foreach (ManagementObject mo in searcher.Get()) {
                    using (mo) {
                        string cl = mo["CommandLine"] as string;
                        if (cl == null || cl.IndexOf("--type=", StringComparison.OrdinalIgnoreCase) >= 0) continue;
                        if (cl.IndexOf(profile, StringComparison.OrdinalIgnoreCase) < 0) continue;
                        try { return Process.GetProcessById(Convert.ToInt32(mo["ProcessId"])); } catch {}
                    }
                }
            }
        } catch {}
        return null;
    }

    // The shield hides the pointer, but Windows only asks a window for its cursor on the next mouse move - and a screen
    // saver starts while the mouse is still. Move it 1 px and back (far below MoveThresholdPx).
    static void NudgeCursor(POINT at) {
        SetCursorPos(at.X + 1, at.Y);
        Thread.Sleep(20);
        SetCursorPos(at.X, at.Y);
    }

    // Fallback: the page (opened with ?screensaver=1) also sets its title to DOJUTSU_SCR_EXIT on input.
    static bool PageRequestedExit(Process proc) {
        try { proc.Refresh(); return (proc.MainWindowTitle ?? "").IndexOf(ExitTitle, StringComparison.Ordinal) >= 0; }
        catch { return false; }
    }

    static void ForceForeground(IntPtr hwnd) {
        IntPtr fg = GetForegroundWindow();
        if (fg == hwnd) return;
        uint me = GetCurrentThreadId();
        uint other = fg == IntPtr.Zero ? 0 : GetWindowThreadProcessId(fg, IntPtr.Zero);
        bool attached = other != 0 && other != me && AttachThreadInput(me, other, true);
        BringWindowToTop(hwnd);
        SetForegroundWindow(hwnd);
        if (attached) AttachThreadInput(me, other, false);
    }

    // Terminate at once, without a graceful close, so the browsers can't act on anything in between: first all of them,
    // then wait for each one.
    static void KillBrowsers(string browser, params Eye[] eyes) {
        // One that is restarting itself without elevation at this moment has no process yet: it is looked for below
        var restarting = new List<Eye>();
        foreach (Eye eye in eyes) if (!eye.Tracked && eye.Gone) restarting.Add(eye);
        foreach (Eye eye in eyes) try { if (!eye.Gone) eye.Proc.Kill(); } catch {}
        foreach (Eye eye in eyes) try { if (!eye.Gone) eye.Proc.WaitForExit(3000); } catch {}
        var wait = Stopwatch.StartNew();
        while (restarting.Count > 0 && wait.ElapsedMilliseconds < 3000) {
            foreach (Eye eye in restarting.ToArray()) {
                Process again = FindBrowserProcess(browser, eye.Profile);
                if (again == null) continue;
                try { again.Kill(); again.WaitForExit(3000); } catch {}
                again.Dispose();
                restarting.Remove(eye);
            }
            if (restarting.Count > 0) Thread.Sleep(150);
        }
    }

    // The browser that shows the eye on one monitor
    sealed class Eye {
        public Rectangle Bounds;
        public string Profile;
        public Process Proc;
        public bool Tracked;      // Proc is the browser that stays (it can relaunch itself, see Follow)
        public bool Placed;       // its window covers the monitor

        public void Start(string browser, string url) {
            Proc = Process.Start(new ProcessStartInfo {
                FileName = browser,
                Arguments = "--kiosk --window-position=" + Bounds.X + "," + Bounds.Y + " " + Quote(url + "?screensaver=1") + " " + CommonArgs(Profile),
                UseShellExecute = false
            });
        }

        // Started from an elevated process (UAC off, or an admin console), Chrome / Edge relaunch themselves
        // un-elevated and the process we started exits at once: follow the relaunched browser instead.
        public void Follow(string browser, long ms) {
            if (Tracked) return;
            if (Proc == null || Proc.HasExited) {
                Process relaunched = FindBrowserProcess(browser, Profile);
                if (relaunched != null) { if (Proc != null) Proc.Dispose(); Proc = relaunched; Tracked = true; }
            } else if (ms >= GraceMs) {
                Tracked = true;
            }
        }

        public bool Gone { get { try { return Proc == null || Proc.HasExited; } catch { return true; } } }

        // --window-position counts in scaled pixels, so with a scaled display the window can open on another monitor:
        // move it over its own one
        public void Place() {
            if (Placed || Gone) return;
            try {
                Proc.Refresh();
                IntPtr h = Proc.MainWindowHandle;
                RECT r;
                if (h == IntPtr.Zero || !GetWindowRect(h, out r)) return;
                if (Rectangle.FromLTRB(r.Left, r.Top, r.Right, r.Bottom) == Bounds) Placed = true;
                else SetWindowPos(h, IntPtr.Zero, Bounds.X, Bounds.Y, Bounds.Width, Bounds.Height, SWP_NOZORDER | SWP_NOACTIVATE);
            } catch {}
        }
    }

    // Profiles for the eyes on the other monitors, with the settings of `profile` (null: still used by another browser)
    static string MonitorProfile(string profile, int number) {
        string dir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "DojutsuStudio", "MonitorProfile-" + number.ToString("00"));
        if (ProfileInUse(dir)) return null;
        CopyLocalStorage(profile, dir);
        return dir;
    }

    static void RunScreenSaver(string browser, string url, string profile, bool allMonitors) {
        // A monitor that shows the eye gets a practically invisible shield, the others get black ones
        using (var shield = new InputShield(Screen.PrimaryScreen.Bounds, true, true))
        using (var timer = new System.Windows.Forms.Timer { Interval = 50 }) {
            var main = new Eye { Bounds = Screen.PrimaryScreen.Bounds, Profile = profile };
            string mainName = Screen.PrimaryScreen.DeviceName;
            var eyes = new List<Eye>();      // on the other monitors
            bool ending = false, baselineSet = false;
            POINT startPt = new POINT();
            int tick = 0, looks = 0;
            var sw = Stopwatch.StartNew();
            var others = new List<InputShield>();

            Action closeOthers = () => { foreach (InputShield o in others) { try { o.Close(); o.Dispose(); } catch {} } others.Clear(); };
            Action end = null;
            Action fitShields = () => {
                closeOthers();
                shield.Bounds = Screen.PrimaryScreen.Bounds;
                // When the monitor with the eye is gone, another one is the primary: it gets a black cover, not a see-through one
                shield.Opacity = Screen.PrimaryScreen.DeviceName == mainName ? 1.0 / 255 : 1.0;
                // An eye whose monitor was removed, moved or became the primary one ends; that monitor stays black
                foreach (Eye eye in eyes.ToArray()) {
                    bool there = false;
                    foreach (Screen sc in Screen.AllScreens) if (!sc.Primary && sc.Bounds == eye.Bounds) there = true;
                    if (!there) { eyes.Remove(eye); KillBrowsers(browser, eye); }
                }
                foreach (Screen sc in Screen.AllScreens) {
                    if (sc.Primary) continue;
                    bool showsEye = eyes.Exists(x => x.Bounds == sc.Bounds);
                    var o = new InputShield(sc.Bounds, showsEye, false);
                    o.UserInput += (s2, e2) => end();
                    o.Show(shield);   // owned by the primary shield: stays above it, never takes the keyboard for long
                    others.Add(o);
                }
            };
            end = () => {
                if (ending) return;
                ending = true;
                timer.Stop();
                KillBrowsers(browser, new List<Eye>(eyes) { main }.ToArray());
                closeOthers();
                shield.Close();
            };
            // An unexpected error ends the screen saver (and the browser) instead of showing a .NET error dialog
            ThreadExceptionEventHandler onError = (s, e) => end();
            Application.ThreadException += onError;
            shield.UserInput += (s, e) => end();   // keys, clicks, wheel and touch count from the start
            shield.DisplayChanged += (s, e) => { if (!ending) fitShields(); };
            shield.Shown += (s, e) => {
                if (allMonitors) {
                    foreach (Screen sc in Screen.AllScreens) {
                        if (sc.Primary) continue;
                        string p = MonitorProfile(profile, eyes.Count + 2);
                        if (p != null) eyes.Add(new Eye { Bounds = sc.Bounds, Profile = p });
                    }
                }
                fitShields();
                ForceForeground(shield.Handle);
                LockSetForegroundWindow(LSFW_LOCK);    // the browser windows can't take the foreground (and keyboard) away
                try { main.Start(browser, url); } catch { end(); return; }
                foreach (Eye eye in eyes) try { eye.Start(browser, url); } catch {}
                timer.Start();
            };
            timer.Tick += (s, e) => {
                if (ending) return;
                long ms = sw.ElapsedMilliseconds;
                main.Follow(browser, ms);
                if (!main.Tracked && ms > 6000) { end(); return; }
                bool eyeLost = false, look = ++looks % 10 == 0;   // looking for a relaunched browser takes a while
                foreach (Eye eye in eyes.ToArray()) {
                    if (!eye.Gone || look) eye.Follow(browser, ms);
                    if (eye.Gone && (eye.Tracked || ms > 9000)) { eyes.Remove(eye); eyeLost = true; }   // its monitor turns black
                    else eye.Place();
                }
                if (eyeLost) fitShields();
                if (!main.Tracked || ms < GraceMs) {
                    // While the full-screen window appears: mouse travel is ignored, the shield stays in front
                    if (GetForegroundWindow() != shield.Handle) ForceForeground(shield.Handle);
                    return;
                }
                if (!baselineSet) {
                    if (GetForegroundWindow() != shield.Handle) ForceForeground(shield.Handle);
                    GetCursorPos(out startPt);
                    NudgeCursor(startPt);
                    baselineSet = true;
                    return;
                }
                if (main.Gone) { end(); return; }
                IntPtr fg = GetForegroundWindow();
                bool ours = fg == shield.Handle;
                foreach (InputShield o in others) if (fg == o.Handle) ours = true;
                if (!ours) { end(); return; }   // something took the keyboard: stop now
                POINT cur;
                GetCursorPos(out cur);
                if (Math.Abs(cur.X - startPt.X) > MoveThresholdPx || Math.Abs(cur.Y - startPt.Y) > MoveThresholdPx) { end(); return; }
                if (++tick % 4 == 0 && PageRequestedExit(main.Proc)) end();
            };
            try {
                Application.Run(shield);
            } finally {
                end();
                Application.ThreadException -= onError;
                foreach (Eye eye in eyes) if (eye.Proc != null) eye.Proc.Dispose();
                if (main.Proc != null) main.Proc.Dispose();
            }
        }
    }

    [STAThread]
    static int Main(string[] args) {
        // Physical pixels on every monitor (shield bounds, cursor distances); per-monitor awareness needs Windows 10 1703+
        try { if (!SetProcessDpiAwarenessContext(new IntPtr(-4))) SetProcessDPIAware(); }
        catch { try { SetProcessDPIAware(); } catch {} }
        Application.SetUnhandledExceptionMode(UnhandledExceptionMode.CatchException);
        string mode = args.Length > 0 ? args[0].Trim().ToLowerInvariant() : "/c";
        if (mode.StartsWith("/p")) return 0; // preview thumbnail in Screen Saver Settings: not supported

        string html = FindStudioHtml();
        if (html == null) {
            if (!mode.StartsWith("/s"))
                MessageBoxW(IntPtr.Zero, "dojutsu-studio\\index.html was not found.\n\nKeep DojutsuStudio.scr inside the windows-standalone folder of the project, or run Install-ScreenSaver.bat again.", Title, 0x10);
            return 1;
        }
        string url = new Uri(html).AbsoluteUri;
        string browser = FindBrowser();
        if (browser == null) {
            if (!mode.StartsWith("/s")) {
                try { Process.Start(new ProcessStartInfo { FileName = url, UseShellExecute = true }); } catch {}
            }
            return 1;
        }

        string profile = ProfileDir();
        try { Directory.CreateDirectory(profile); } catch {}

        if (!mode.StartsWith("/s")) {
            // /c (configure) or no argument (double-click): the settings window; "Open Studio" opens the Studio in an
            // app window with the same profile as the screen saver
            Application.EnableVisualStyles();
            bool openStudio;
            using (var dlg = new SettingsDialog(ReadGpuPreference(), ReadAllMonitors())) {
                IntPtr parent = ConfigureParent(args);
                DialogResult r = parent != IntPtr.Zero ? dlg.ShowDialog(new WindowHandle(parent)) : dlg.ShowDialog();
                if (r != DialogResult.OK) return 0;
                try { WriteSettings(dlg.Choice, dlg.AllMonitors); }
                catch (Exception ex) { MessageBoxW(IntPtr.Zero, "The setting could not be saved:\n" + ex.Message, Title, 0x10); }
                openStudio = dlg.OpenStudio;
            }
            if (!openStudio) return 0;
            try {
                Process.Start(new ProcessStartInfo {
                    FileName = browser,
                    Arguments = "--app=" + Quote(url) + " --window-size=1280,720 " + CommonArgs(profile),
                    UseShellExecute = false
                });
            } catch (Exception ex) {
                MessageBoxW(IntPtr.Zero, "The browser could not be started:\n" + browser + "\n\n" + ex.Message, Title, 0x10);
                return 1;
            }
            return 0;
        }

        bool createdNew;
        using (var singleInstance = new Mutex(true, "Local\\DojutsuStudioScreenSaverMutex", out createdNew)) {
            if (!createdNew) return 0;

            // If the profile is already open (launcher / configure window), Chromium would hand the kiosk window to that
            // process and our process would exit at once, leaving a kiosk window nobody closes: use a throwaway profile.
            DeleteOldTempProfiles();
            if (ProfileInUse(profile)) {
                string tempProfile = Path.Combine(Path.GetTempPath(), "DojutsuStudio_SCR_" + Process.GetCurrentProcess().Id);
                CopyLocalStorage(profile, tempProfile);
                profile = tempProfile;
            }
            RunScreenSaver(browser, url, profile, ReadAllMonitors());
        }
        return 0;
    }
}

// The /c window: graphics card choice, the eye on every monitor, and a button that opens the Studio. Sized by its contents, so it follows
// the system font size and DPI.
sealed class SettingsDialog : Form {
    readonly RadioButton auto, low, high;
    readonly CheckBox monitors;
    public bool OpenStudio;

    public SettingsDialog(string current, bool allMonitors) {
        Text = "Dojutsu ASCII Wallpaper Studio";
        Font = SystemFonts.MessageBoxFont;
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
        MinimizeBox = false;
        StartPosition = FormStartPosition.CenterScreen;
        AutoSize = true;
        AutoSizeMode = AutoSizeMode.GrowAndShrink;
        int em = Font.Height;

        var root = new FlowLayoutPanel { FlowDirection = FlowDirection.TopDown, WrapContents = false, AutoSize = true,
                                         AutoSizeMode = AutoSizeMode.GrowAndShrink, Padding = new Padding(em / 2) };
        var group = new GroupBox { Text = "Graphics card", AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink,
                                   Padding = new Padding(em / 2) };
        var list = new FlowLayoutPanel { FlowDirection = FlowDirection.TopDown, WrapContents = false, AutoSize = true,
                                         AutoSizeMode = AutoSizeMode.GrowAndShrink, Dock = DockStyle.Fill };
        auto = new RadioButton { Text = "Automatic: Windows chooses (on most laptops the integrated graphics)", AutoSize = true };
        low = new RadioButton { Text = "Power saving: integrated graphics", AutoSize = true };
        high = new RadioButton { Text = "High performance: dedicated graphics card (NVIDIA, AMD)", AutoSize = true };
        auto.Checked = current != "low" && current != "high";
        low.Checked = current == "low";
        high.Checked = current == "high";
        list.Controls.AddRange(new Control[] { auto, low, high });
        group.Controls.Add(list);

        var note = new Label { AutoSize = true, MaximumSize = new Size(em * 30, 0), Margin = new Padding(3, em / 2, 3, em / 2),
            Text = "Used by the screen saver and by the Studio window. If Chrome or Edge has its own choice under " +
                   "Windows Settings > System > Display > Graphics, Windows uses that one instead. A Studio window that " +
                   "is already open keeps its graphics card until you close it." };

        monitors = new CheckBox { AutoSize = true, Checked = allMonitors, Margin = new Padding(em / 2, em / 2, 3, 0),
            Text = "Show the eye on every monitor" };
        var monitorsNote = new Label { AutoSize = true, MaximumSize = new Size(em * 30, 0), Margin = new Padding(3, 3, 3, em / 2),
            Text = "Screen saver only. Off: the eye is on the main monitor and the others are black. On: one browser runs for " +
                   "each monitor, which needs more memory and graphics power." };

        var buttons = new FlowLayoutPanel { FlowDirection = FlowDirection.LeftToRight, WrapContents = false, AutoSize = true,
                                            AutoSizeMode = AutoSizeMode.GrowAndShrink, Anchor = AnchorStyles.Right };
        var open = new Button { Text = "Open Studio", AutoSize = true, DialogResult = DialogResult.OK };
        var ok = new Button { Text = "OK", AutoSize = true, MinimumSize = new Size(em * 5, 0), DialogResult = DialogResult.OK };
        var cancel = new Button { Text = "Cancel", AutoSize = true, MinimumSize = new Size(em * 5, 0), DialogResult = DialogResult.Cancel };
        open.Click += (s, e) => { OpenStudio = true; };
        buttons.Controls.AddRange(new Control[] { open, ok, cancel });
        AcceptButton = ok;
        CancelButton = cancel;

        root.Controls.AddRange(new Control[] { group, note, monitors, monitorsNote, buttons });
        Controls.Add(root);
    }

    public bool AllMonitors { get { return monitors.Checked; } }

    public string Choice { get { return high.Checked ? "high" : (low.Checked ? "low" : "auto"); } }
}

// A top-most window over one monitor. Over a monitor that shows the eye it is practically invisible (1/255 opacity: still
// hit-tested, and browsers do not treat such a window as covering them, so the animation keeps running), otherwise it is
// black. The one over the primary monitor holds the keyboard focus, the others never take it. It hides the pointer, and every key,
// click, wheel or touch is swallowed and reported once through UserInput.
sealed class InputShield : Form {
    [DllImport("user32.dll")] static extern IntPtr SetCursor(IntPtr hCursor);
    public event EventHandler UserInput;
    public event EventHandler DisplayChanged;
    bool fired;

    readonly bool passive;

    // seeThrough: 1/255 opacity over a monitor that shows the eye; otherwise an opaque black cover
    public InputShield(Rectangle bounds, bool seeThrough, bool takesFocus) {
        passive = !takesFocus;
        FormBorderStyle = FormBorderStyle.None;
        ShowInTaskbar = false;
        TopMost = true;
        StartPosition = FormStartPosition.Manual;
        Bounds = bounds;
        BackColor = Color.Black;
        if (seeThrough) Opacity = 1.0 / 255;
        Text = "Dojutsu ASCII Wallpaper Studio";
    }

    protected override CreateParams CreateParams {
        get {
            CreateParams cp = base.CreateParams;
            cp.ExStyle |= 0x00000080;   // WS_EX_TOOLWINDOW: not listed in Alt+Tab
            if (passive) cp.ExStyle |= 0x08000000;   // WS_EX_NOACTIVATE: a click on another monitor doesn't move the focus
            return cp;
        }
    }

    protected override bool ShowWithoutActivation { get { return passive; } }

    void Fire() {
        if (fired) return;
        fired = true;
        EventHandler h = UserInput;
        if (h != null) h(this, EventArgs.Empty);
    }

    // Keys are seen here before WinForms could treat them as dialog keys (Tab, Enter, Esc, Alt+F4...)
    protected override bool ProcessCmdKey(ref Message msg, Keys keyData) {
        Fire();
        return true;
    }

    protected override void WndProc(ref Message m) {
        switch (m.Msg) {
            case 0x0020:                                  // WM_SETCURSOR: no pointer over the screen saver
                SetCursor(IntPtr.Zero);
                m.Result = (IntPtr)1;
                return;
            case 0x0100: case 0x0104:                     // WM_KEYDOWN, WM_SYSKEYDOWN
            case 0x0201: case 0x0203: case 0x0204: case 0x0206:   // left / right button down & double click
            case 0x0207: case 0x0209: case 0x020B: case 0x020D:   // middle / X button down & double click
            case 0x020A: case 0x020E:                     // WM_MOUSEWHEEL, WM_MOUSEHWHEEL
            case 0x0246:                                  // WM_POINTERDOWN (touch, pen)
                Fire();
                return;
            case 0x0101: case 0x0105: case 0x0102: case 0x0106:   // key up & character messages: swallowed
                return;
            case 0x007E:                                  // WM_DISPLAYCHANGE: monitors added, removed or resized
                EventHandler d = DisplayChanged;
                if (d != null) d(this, EventArgs.Empty);
                break;
        }
        base.WndProc(ref m);
    }
}
