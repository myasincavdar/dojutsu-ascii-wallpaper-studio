// Dojutsu ASCII Wallpaper Studio - rename fix for Lively Wallpaper
// Build (no SDK needed, uses the C# compiler that ships with Windows' .NET Framework 4.x):
//   lively-rename-fix\build.bat
//
// Arguments:
//   (none)    ask whether to turn the fix on or off
//   --run     do the work in the background, without a window (started with Windows)
//
// The problem: on recent versions of Windows 11, Lively makes a wallpaper a child window of the desktop. Windows then joins
// the input of both: they share one keyboard focus and one owner of the mouse. Lively also posts every left click on the
// desktop to the wallpaper, including the click on "Rename" in the menu of an icon. The browser in the wallpaper takes the
// focus on each press, and the name field, which closes when it loses the focus, is gone at once. A page cannot prevent
// this: the browser does not wait for the page.
//
// The fix: this program separates the input of the two again (AttachThreadInput). The wallpaper stays where it is and gets
// Lively's clicks as before, but what its browser does with the focus and the mouse no longer reaches the desktop.
// Text fields in a wallpaper need the shared input to get any keys. The Studio says in the title of the page, which Lively
// copies to its window, that one of its text fields is in use; the input is joined for that time. The click on the field
// also reaches the icon list of the desktop, which can take the keyboard back, so the program hands it to the wallpaper.
// The icon list gets every drag in the Studio as well and would draw its selection frame over it. The Studio says in the
// title that something is dragged, and the program ends the frame.
//
// Rules for changes: the program sleeps until Windows reports another window in front, and looks every two seconds in case a
// report was missed: without that look, nothing works until the user leaves the desktop and comes back. Separating and joining make Windows
// forget which keys are held, so do it once for a wallpaper and when a text field is used or left, not at each change of the
// window in front. The program touches a window only after it has checked, at that moment, that the window is on the desktop
// and belongs to Lively's web player. It never waits for a window that does not answer. It installs and injects nothing, and
// it joins the input again when it ends.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Rename fix for Lively Wallpaper")]
[assembly: AssemblyDescription("Lets you rename desktop icons while Lively shows a web wallpaper.")]
[assembly: AssemblyProduct("Dojutsu ASCII Wallpaper Studio")]
[assembly: AssemblyCopyright("Copyright (C) 2026 myasincavdar. GPL-3.0-or-later")]
[assembly: AssemblyVersion("11.0.0.0")]
[assembly: AssemblyFileVersion("11.0.0.0")]
[assembly: DefaultDllImportSearchPaths(DllImportSearchPath.System32)]   // no DLL from the folder of the program

static class LivelyRenameFix {
    const string Player = "Lively.Player.WebView2.exe";   // the program of Lively's web wallpapers
    const string PlayerClass = "WindowsForms10.";         // start of the class name of its window
    const string KeysMark = "[keys ", DragMark = "[drag "; // setMark() in dojutsu-studio/index.html adds "[keys 1]" to the title
    const string Caption = "Rename fix for Lively Wallpaper";
    const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run", RunName = "DojutsuLivelyRenameFix";
    const string RunningName = @"Local\DojutsuLivelyRenameFix.Running", StopName = @"Local\DojutsuLivelyRenameFix.Stop";

    delegate void WinEventProc(IntPtr hook, uint ev, IntPtr hwnd, int obj, int child, uint thread, uint time);
    [StructLayout(LayoutKind.Sequential)] struct MSG { public IntPtr hwnd; public uint message; public IntPtr wParam, lParam; public uint time; public int x, y; }
    [StructLayout(LayoutKind.Sequential)] struct GUITHREADINFO { public int size, flags; public IntPtr active, focus, capture, menu, move, caret; public int left, top, right, bottom; }
    [DllImport("user32.dll")] static extern IntPtr GetShellWindow();
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr FindWindowEx(IntPtr parent, IntPtr after, string className, string title);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassName(IntPtr hwnd, StringBuilder name, int size);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr hwnd, StringBuilder text, int size);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hwnd, out uint pid);
    [DllImport("user32.dll")] static extern bool AttachThreadInput(uint from, uint to, bool attach);
    [DllImport("user32.dll")] static extern IntPtr SetFocus(IntPtr hwnd);
    [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
    [DllImport("user32.dll")] static extern bool GetGUIThreadInfo(uint thread, ref GUITHREADINFO info);
    [DllImport("user32.dll")] static extern IntPtr SendMessageTimeout(IntPtr hwnd, uint msg, IntPtr wParam, IntPtr lParam, uint flags, uint milliseconds, out IntPtr result);
    [DllImport("user32.dll")] static extern IntPtr SetWinEventHook(uint first, uint last, IntPtr module, WinEventProc proc, uint pid, uint thread, uint flags);
    [DllImport("user32.dll")] static extern bool UnhookWinEvent(IntPtr hook);
    [DllImport("user32.dll")] static extern uint MsgWaitForMultipleObjects(uint count, IntPtr[] handles, bool all, uint milliseconds, uint wakeMask);
    [DllImport("user32.dll")] static extern bool PeekMessage(out MSG msg, IntPtr hwnd, uint first, uint last, uint remove);
    [DllImport("user32.dll")] static extern IntPtr DispatchMessage(ref MSG msg);
    [DllImport("kernel32.dll")] static extern IntPtr OpenProcess(uint access, bool inherit, uint pid);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern bool QueryFullProcessImageName(IntPtr process, uint flags, StringBuilder name, ref uint size);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);
    const uint EVENT_SYSTEM_FOREGROUND = 0x0003, EVENT_OBJECT_NAMECHANGE = 0x800C, WM_NULL = 0, WM_QUIT = 0x0012, WM_CANCELMODE = 0x001F;
    const uint SMTO_ABORTIFHUNG = 2, QS_ALLINPUT = 0x04FF, PM_REMOVE = 1, WAIT_TIMEOUT = 258, PROCESS_QUERY_LIMITED_INFORMATION = 0x1000;

    // A new wallpaper, or a desktop that came to the front without a report, is found within this time
    const uint LookMs = 2000;
    // While the window in front changes, Windows can name none for some milliseconds: look again after this time
    const uint SettleMs = 100;

    sealed class Wallpaper { public uint Pid, Thread, ApartFrom; public IntPtr TitleHook; public string Keys = "", Drag = ""; }   // ApartFrom: thread of the desktop, 0 while joined
    static readonly Dictionary<IntPtr, Wallpaper> known = new Dictionary<IntPtr, Wallpaper>();
    static readonly WinEventProc wake = delegate { };   // the event ends the wait in Run(), which then looks at the facts
    static readonly WinEventProc wakeFront = delegate { changed = true; };
    static bool again, changed;                         // look once more before the next wait; another window came to the front

    static string ClassOf(IntPtr hwnd) {
        var name = new StringBuilder(128);
        GetClassName(hwnd, name, name.Capacity);
        return name.ToString();
    }

    // The same test as in Lively: the desktop itself, or one of the helper windows that Explorer puts behind the icons
    static bool InFront(IntPtr desktop) {
        IntPtr front = GetForegroundWindow();
        if (desktop == IntPtr.Zero || front == IntPtr.Zero) return false;
        if (front == desktop) return true;
        uint frontPid, desktopPid;
        GetWindowThreadProcessId(front, out frontPid);
        GetWindowThreadProcessId(desktop, out desktopPid);
        return frontPid == desktopPid && ClassOf(front) == "WorkerW";
    }

    static bool IsPlayer(uint pid) {
        IntPtr process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid);
        if (process == IntPtr.Zero) return false;
        try {
            var path = new StringBuilder(1024);
            uint size = (uint)path.Capacity;
            return QueryFullProcessImageName(process, 0, path, ref size) && path.ToString().EndsWith("\\" + Player, StringComparison.OrdinalIgnoreCase);
        } finally { CloseHandle(process); }
    }

    // Windows gives the number of a closed window to a new one some day: compare the owner before every use
    static bool IsSame(IntPtr hwnd, Wallpaper w) {
        uint pid, thread = GetWindowThreadProcessId(hwnd, out pid);
        return thread != 0 && thread == w.Thread && pid == w.Pid;
    }

    static string TitleOf(IntPtr hwnd) {
        var title = new StringBuilder(512);
        GetWindowText(hwnd, title, title.Capacity);
        return title.ToString();
    }

    // "[keys 1" while a text field is in use, another number for each request, else ""
    static string MarkIn(string title, string mark) {
        int start = title.IndexOf(mark, StringComparison.Ordinal), end = start < 0 ? -1 : title.IndexOf(']', start);
        return end < 0 ? "" : title.Substring(start, end - start);
    }

    static bool InUse() {
        foreach (var w in known.Values) if (w.Keys != "") return true;
        return false;
    }

    static bool Answers(IntPtr hwnd) {
        IntPtr result;
        return SendMessageTimeout(hwnd, WM_NULL, IntPtr.Zero, IntPtr.Zero, SMTO_ABORTIFHUNG, 200, out result) != IntPtr.Zero;
    }

    // For a text field that was clicked, once for each request of the page. The browser's window lies a few levels below the window of the player.
    static void GiveKeys(IntPtr desktop, uint desktopThread, IntPtr player) {
        IntPtr browser = player;
        for (int level = 0; level < 5 && browser != IntPtr.Zero && ClassOf(browser) != "Chrome_WidgetWin_1"; level++) browser = FindWindowEx(browser, IntPtr.Zero, null, null);
        var input = new GUITHREADINFO();
        input.size = Marshal.SizeOf(input);
        if (browser == IntPtr.Zero || !GetGUIThreadInfo(desktopThread, ref input) || input.focus == browser) return;
        if (!Answers(desktop) || !Answers(browser)) return;
        uint pid, own = GetCurrentThreadId(), thread = GetWindowThreadProcessId(browser, out pid);
        if (!AttachThreadInput(own, thread, true)) return;   // SetFocus works only between threads that share their input
        try { SetFocus(browser); } finally { AttachThreadInput(own, thread, false); }
    }

    // The list holds the mouse while it draws the frame, but no longer once the drag of an icon has begun
    static void EndFrame(IntPtr desktop, uint desktopThread) {
        IntPtr view = FindWindowEx(desktop, IntPtr.Zero, "SHELLDLL_DefView", null), result;
        IntPtr list = view == IntPtr.Zero ? view : FindWindowEx(view, IntPtr.Zero, "SysListView32", null);
        var input = new GUITHREADINFO();
        input.size = Marshal.SizeOf(input);
        if (list == IntPtr.Zero || !GetGUIThreadInfo(desktopThread, ref input) || input.capture != list) return;
        SendMessageTimeout(list, WM_CANCELMODE, IntPtr.Zero, IntPtr.Zero, SMTO_ABORTIFHUNG, 200, out result);
    }

    // Windows joins the input again when Lively puts the same window on the desktop once more, so this is repeated at each
    // look. If the two are apart already, the call fails and changes nothing.
    static void Separate(Wallpaper w, uint desktopThread) {
        AttachThreadInput(w.Thread, desktopThread, false);
        w.ApartFrom = desktopThread;
    }

    // Only after Separate(): Windows counts how often two threads were joined
    static void Join(Wallpaper w) {
        if (w.ApartFrom != 0 && AttachThreadInput(w.Thread, w.ApartFrom, true)) w.ApartFrom = 0;
    }

    static void Look(IntPtr desktop, bool inFront) {
        var gone = new List<IntPtr>();
        foreach (var w in known) if (!IsSame(w.Key, w.Value)) gone.Add(w.Key);
        foreach (var hwnd in gone) Forget(hwnd);
        uint desktopPid, desktopThread = GetWindowThreadProcessId(desktop, out desktopPid);
        if (desktopThread == 0) return;
        for (IntPtr h = FindWindowEx(desktop, IntPtr.Zero, null, null); h != IntPtr.Zero; h = FindWindowEx(desktop, h, null, null)) {
            Wallpaper w;
            if (!known.TryGetValue(h, out w)) {
                if (!ClassOf(h).StartsWith(PlayerClass, StringComparison.Ordinal)) continue;
                w = new Wallpaper();
                w.Thread = GetWindowThreadProcessId(h, out w.Pid);
                if (w.Thread == 0 || !IsPlayer(w.Pid)) continue;
                w.TitleHook = SetWinEventHook(EVENT_OBJECT_NAMECHANGE, EVENT_OBJECT_NAMECHANGE, IntPtr.Zero, wake, w.Pid, w.Thread, 0);
                known[h] = w;
            }
            string title = TitleOf(h), keys = MarkIn(title, KeysMark), before = w.Keys, drag = MarkIn(title, DragMark);
            if (drag != "" && drag != w.Drag && inFront) EndFrame(desktop, desktopThread);
            w.Keys = keys;
            w.Drag = drag;
            if (keys != "") Join(w); else Separate(w, desktopThread);
            if (keys != "" && keys != before && inFront) {
                GiveKeys(desktop, desktopThread, h);
                again = true;   // Windows loses an event that happens while this thread shares its input
            }
        }
    }

    static void Forget(IntPtr hwnd) {
        if (known[hwnd].TitleHook != IntPtr.Zero) UnhookWinEvent(known[hwnd].TitleHook);
        known.Remove(hwnd);
    }

    static void Release() {
        foreach (var hwnd in new List<IntPtr>(known.Keys)) {
            if (IsSame(hwnd, known[hwnd])) Join(known[hwnd]);
            Forget(hwnd);
        }
    }

    static void Run() {
        bool first;
        using (var running = new Mutex(true, RunningName, out first))
        using (var stop = new EventWaitHandle(false, EventResetMode.AutoReset, StopName)) {
            if (!first) return;
            stop.Reset();
            var handles = new IntPtr[] { stop.SafeWaitHandle.DangerousGetHandle() };
            IntPtr front = SetWinEventHook(EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_FOREGROUND, IntPtr.Zero, wakeFront, 0, 0, 0);
            try {
                for (bool quit = false; !quit; ) {
                    bool settle = changed;
                    again = changed = false;
                    IntPtr desktop = GetShellWindow();
                    bool inFront = InFront(desktop);
                    if (inFront || InUse()) Look(desktop, inFront);   // a text field can also be left for another program
                    uint woken = MsgWaitForMultipleObjects(1, handles, false, again ? 0 : settle && !inFront ? SettleMs : LookMs, QS_ALLINPUT);
                    quit = woken != 1 && woken != WAIT_TIMEOUT;   // 0: turned off, 1: an event or a message
                    MSG msg;
                    while (PeekMessage(out msg, IntPtr.Zero, 0, 0, PM_REMOVE)) if (msg.message == WM_QUIT) quit = true; else DispatchMessage(ref msg);
                }
            } finally {
                UnhookWinEvent(front);
                Release();
            }
        }
    }

    static bool IsRunning() {
        try {
            Mutex running;
            if (!Mutex.TryOpenExisting(RunningName, out running)) return false;
            running.Dispose();
        } catch (UnauthorizedAccessException) { }   // started as administrator
        return true;
    }

    static bool WaitFor(bool running) {
        for (int i = 0; i < 50 && IsRunning() != running; i++) Thread.Sleep(100);
        return IsRunning() == running;
    }

    static DialogResult Say(string text, MessageBoxButtons buttons, MessageBoxIcon icon) {
        return MessageBox.Show(text, Caption, buttons, icon);
    }

    static void TurnOn(string exe) {
        using (var key = Registry.CurrentUser.CreateSubKey(RunKey)) key.SetValue(RunName, "\"" + exe + "\" --run");
        using (Process.Start(new ProcessStartInfo(exe, "--run") { UseShellExecute = false })) { }
        if (WaitFor(true)) Say("The rename fix is on and starts with Windows.\n\nTo turn it off, open this file again. Turn it off before you move or delete the file.", MessageBoxButtons.OK, MessageBoxIcon.Information);
        else Say("The rename fix did not start.", MessageBoxButtons.OK, MessageBoxIcon.Warning);
    }

    static void TurnOff() {
        using (var key = Registry.CurrentUser.CreateSubKey(RunKey)) key.DeleteValue(RunName, false);
        try {
            EventWaitHandle stop;
            if (EventWaitHandle.TryOpenExisting(StopName, out stop)) using (stop) stop.Set();
        } catch (UnauthorizedAccessException) { }
        if (WaitFor(false)) Say("The rename fix is off and no longer starts with Windows.", MessageBoxButtons.OK, MessageBoxIcon.Information);
        else Say("The rename fix no longer starts with Windows, but it is still running. It ends when you sign out.", MessageBoxButtons.OK, MessageBoxIcon.Warning);
    }

    [MethodImpl(MethodImplOptions.NoInlining)]   // keeps Windows Forms out of the background process
    static void Ask() {
        Application.EnableVisualStyles();
        string exe = Application.ExecutablePath;
        if (IsRunning()) {
            if (Say("The rename fix is on. Turn it off?", MessageBoxButtons.YesNo, MessageBoxIcon.Question) == DialogResult.Yes) TurnOff();
        } else if (exe.StartsWith(Path.GetTempPath(), StringComparison.OrdinalIgnoreCase)) {   // opened inside the ZIP
            Say("Extract the ZIP to a folder first, then open LivelyRenameFix.exe there.", MessageBoxButtons.OK, MessageBoxIcon.Information);
        } else if (Say("Turn on the rename fix?\n\nYou can then rename desktop icons while Lively shows a web wallpaper. It runs in the background and starts with Windows.", MessageBoxButtons.YesNo, MessageBoxIcon.Question) == DialogResult.Yes) TurnOn(exe);
    }

    [STAThread]
    static void Main(string[] args) {
        if (args.Length > 0 && args[0] == "--run") {
            try { Run(); } catch (UnauthorizedAccessException) { }   // one runs already, as administrator
        } else Ask();
    }
}
