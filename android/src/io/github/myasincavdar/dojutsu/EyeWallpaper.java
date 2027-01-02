package io.github.myasincavdar.dojutsu;

import android.app.Presentation;
import android.app.WallpaperColors;
import android.app.WallpaperManager;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.service.wallpaper.WallpaperService;
import android.util.Log;
import android.view.MotionEvent;
import android.view.SurfaceHolder;
import android.webkit.WebView;

/**
 * The live wallpaper. A wallpaper only gets a surface, but a web page needs a window: the window is put on a virtual
 * display that draws into the surface.
 */
public final class EyeWallpaper extends WallpaperService {
    private static final String TAG = "Dojutsu";
    private static final String STATE = "(function(){var D=window.DOJUTSU;"
            + "if(!D||!D._stats)return document.readyState==='complete'?'dead':'loading';"
            + "var g=document.getElementById('c').getContext('webgl2');"
            + "return g&&!g.isContextLost()&&D._stats().running?'ok':'dead'})()";
    /** Time for the page to load, or to recover by itself, before it is looked at. */
    private static final long CHECK_AFTER_MS = 5000;
    private static final int MAX_REBUILDS = 4;
    /**
     * Android passes every touch on the home screen to the wallpaper, also those that open an app. Most launchers report
     * taps on an empty place in addition: from the first report on, only these count as taps.
     */
    private static boolean launcherReportsTaps;
    /** The page casts a jutsu when a finger is held this long (LONG_PRESS_MS in index.html). */
    private static final long LONG_PRESS_MS = 450;

    @Override
    public Engine onCreateEngine() {
        return new EyeEngine();
    }

    private final class EyeEngine extends Engine {
        private final Handler handler = new Handler(Looper.getMainLooper());
        private VirtualDisplay display;
        private Presentation window;
        private WebView page;
        private int width, height, rebuilds;
        private long tappedAt, touchedAt, heldMs;
        private boolean severalFingers;

        @Override
        public void onCreate(SurfaceHolder holder) {
            super.onCreate(holder);
            setTouchEventsEnabled(true);
        }

        @Override
        public void onSurfaceChanged(SurfaceHolder holder, int format, int w, int h) {
            super.onSurfaceChanged(holder, format, w, h);
            boolean sameSize = w == width && h == height;
            width = w;
            height = h;
            if (page == null || !sameSize && Build.VERSION.SDK_INT < Build.VERSION_CODES.S) {
                build();   // before Android 12 the window closes when its display changes
                return;
            }
            if (!sameSize) display.resize(w, h, getResources().getConfiguration().densityDpi);
            display.setSurface(holder.getSurface());
        }

        @Override
        public void onSurfaceDestroyed(SurfaceHolder holder) {
            if (display != null) display.setSurface(null);
            super.onSurfaceDestroyed(holder);
        }

        @Override
        public void onVisibilityChanged(boolean visible) {
            handler.removeCallbacksAndMessages(null);
            if (!visible) {
                if (page != null) page.onPause();   // stops the drawing completely
                return;
            }
            rebuilds = 0;
            if (page == null) {
                build();
                return;
            }
            page.onResume();
            checkLater();
        }

        @Override
        public void onTouchEvent(MotionEvent event) {
            int action = event.getActionMasked();
            boolean up = action == MotionEvent.ACTION_UP;
            if (action == MotionEvent.ACTION_DOWN) {
                touchedAt = event.getEventTime();
                heldMs = -1;
                severalFingers = false;
            } else if (action == MotionEvent.ACTION_POINTER_DOWN) {
                severalFingers = true;
            } else if (up) {
                heldMs = event.getEventTime() - event.getDownTime();
            }
            if (page == null) return;
            if (up && launcherReportsTaps && !isPreview()) {
                MotionEvent end = MotionEvent.obtain(event);
                end.setAction(MotionEvent.ACTION_CANCEL);   // the end of a touch, but no tap
                page.dispatchTouchEvent(end);
                end.recycle();
                return;
            }
            if (up) tappedAt = SystemClock.uptimeMillis();
            page.dispatchTouchEvent(event);
        }

        @Override
        public Bundle onCommand(String action, int x, int y, int z, Bundle extras, boolean resultRequested) {
            if (WallpaperManager.COMMAND_TAP.equals(action) && page != null && !isPreview()) {
                boolean alreadyCounted = !launcherReportsTaps && SystemClock.uptimeMillis() - tappedAt < 1000;
                launcherReportsTaps = true;
                float density = getResources().getDisplayMetrics().density;
                if (!alreadyCounted && !severalFingers && !wasHeld()) page.evaluateJavascript("window.DOJUTSU&&DOJUTSU.homeTap(" + x / density + "," + y / density + ")", null);
            }
            return super.onCommand(action, x, y, z, extras, resultRequested);
        }

        /** Launchers also report a tap when a long press ends, some before the end of the touch arrives here. */
        private boolean wasHeld() {
            return (heldMs >= 0 ? heldMs : SystemClock.uptimeMillis() - touchedAt) >= LONG_PRESS_MS;
        }

        /** Dark colors, so the launcher writes the names of the apps in white. */
        @Override
        public WallpaperColors onComputeColors() {
            return new WallpaperColors(Color.valueOf(0xff120204), Color.valueOf(0xffff242e), null);
        }

        @Override
        public void onDestroy() {
            drop();
            super.onDestroy();
        }

        private void build() {
            drop();
            if (width <= 0 || height <= 0 || !getSurfaceHolder().getSurface().isValid()) return;
            try {
                display = getSystemService(DisplayManager.class).createVirtualDisplay("dojutsu", width, height,
                        getResources().getConfiguration().densityDpi, getSurfaceHolder().getSurface(),
                        DisplayManager.VIRTUAL_DISPLAY_FLAG_OWN_CONTENT_ONLY | DisplayManager.VIRTUAL_DISPLAY_FLAG_PRESENTATION);
                window = new Presentation(EyeWallpaper.this, display.getDisplay());
                window.getWindow().setBackgroundDrawable(new ColorDrawable(Color.BLACK));
                page = Page.open(window.getContext(), "?wallpaper=1", () -> rebuild("its process was ended"), link -> { });
                window.setContentView(page);
                window.show();
                if (isVisible()) checkLater(); else page.onPause();
            } catch (RuntimeException e) {
                Log.e(TAG, "The wallpaper could not be started", e);   // for example while the WebView is updated
                drop();
                if (isVisible() && rebuilds++ < MAX_REBUILDS) handler.postDelayed(this::build, CHECK_AFTER_MS);
            }
        }

        private void drop() {
            handler.removeCallbacksAndMessages(null);
            WebView oldPage = page;
            page = null;
            if (window != null) {
                try {
                    window.dismiss();
                } catch (RuntimeException e) {
                    Log.w(TAG, "The window was already closed", e);
                }
                window = null;
            }
            if (oldPage != null) oldPage.destroy();
            if (display != null) {
                display.release();
                display = null;
            }
        }

        private void rebuild(String why) {
            Log.w(TAG, "The page is started again: " + why);
            drop();   // built again now, or when the home screen is next shown
            if (isVisible() && rebuilds++ < MAX_REBUILDS) handler.post(this::build);
        }

        /** A picture that stopped, or a page that does not answer, is replaced by a new one. */
        private void checkLater() {
            handler.postDelayed(() -> {
                if (page == null || !isVisible()) return;
                Runnable noAnswer = () -> rebuild("no answer");
                handler.postDelayed(noAnswer, CHECK_AFTER_MS);
                WebView asked = page;
                asked.evaluateJavascript(STATE, answer -> {
                    handler.removeCallbacks(noAnswer);
                    if (asked != page || !isVisible()) return;   // a hidden page does not draw
                    if ("\"dead\"".equals(answer)) rebuild("no picture");
                    else if (!"\"ok\"".equals(answer)) checkLater();
                });
            }, CHECK_AFTER_MS);
        }
    }
}
