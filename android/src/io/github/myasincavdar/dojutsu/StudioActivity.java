package io.github.myasincavdar.dojutsu;

import android.app.Activity;
import android.app.WallpaperManager;
import android.content.ActivityNotFoundException;
import android.content.ComponentName;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.util.Log;
import android.view.Gravity;
import android.view.ViewGroup;
import android.webkit.WebView;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.Toast;
import android.window.OnBackInvokedDispatcher;

/** The Studio: the same page with its buttons, and a button that sets the wallpaper. */
public final class StudioActivity extends Activity {
    private FrameLayout root;
    private WebView page;
    private boolean resumed, gone;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        root = new FrameLayout(this);
        root.setFitsSystemWindows(true);
        Button set = new Button(this, null, 0);
        set.setText(R.string.set_wallpaper);
        set.setTextSize(10);
        set.setLetterSpacing(0.18f);
        set.setTypeface(android.graphics.Typeface.MONOSPACE);
        set.setTextColor(0xffff242e);
        set.setBackgroundResource(R.drawable.button);
        set.setGravity(Gravity.CENTER);
        int dp = Math.round(getResources().getDisplayMetrics().density);
        set.setPadding(13 * dp, 0, 13 * dp, 0);
        set.setMinHeight(48 * dp);   // the frame is smaller (button.xml), a finger may miss it by 7 dp
        set.setOnClickListener(v -> chooseWallpaper());
        FrameLayout.LayoutParams place = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.TOP | Gravity.START);
        place.setMargins(16 * dp, 7 * dp, 0, 0);
        root.addView(set, place);
        setContentView(root);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::back);
        }
        openPage();
    }

    @Override
    public void onBackPressed() {   // Android 15 and older
        back();
    }

    /** Back closes the open panel of the Studio first. */
    private void back() {
        Runnable leave = () -> {
            if (!moveTaskToBack(false)) finish();
        };
        if (page == null || gone) {
            leave.run();
            return;
        }
        root.postDelayed(leave, 600);   // the page does not answer
        page.evaluateJavascript("!!window.DOJUTSU&&document.getElementById('panel').classList.contains('open')&&(DOJUTSU.openConfig(false),true)", closed -> {
            root.removeCallbacks(leave);
            if (!"true".equals(closed)) leave.run();
        });
    }

    private void openPage() {
        if (page != null) {
            root.removeView(page);
            page.destroy();
            page = null;
        }
        gone = false;
        try {
            page = Page.open(this, "?app=1", this::pageGone, this::openLink);
        } catch (RuntimeException e) {
            Log.e("Dojutsu", "The page could not be opened", e);
            Toast.makeText(this, R.string.no_webview, Toast.LENGTH_LONG).show();
            finish();
            return;
        }
        root.addView(page, 0, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    /** Android ends the page's process mostly to free memory: in the background the page waits for onResume. */
    private void pageGone() {
        gone = true;
        root.post(() -> {
            if (gone && resumed) openPage();
        });
    }

    private void openLink(Uri link) {
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, link));
        } catch (ActivityNotFoundException ignored) {
            // no browser on this device
        }
    }

    private void chooseWallpaper() {
        Intent direct = new Intent(WallpaperManager.ACTION_CHANGE_LIVE_WALLPAPER)
                .putExtra(WallpaperManager.EXTRA_LIVE_WALLPAPER_COMPONENT, new ComponentName(this, EyeWallpaper.class));
        for (Intent intent : new Intent[]{direct, new Intent(WallpaperManager.ACTION_LIVE_WALLPAPER_CHOOSER)}) {
            try {
                startActivity(intent);
                return;
            } catch (ActivityNotFoundException | SecurityException ignored) {
                // some devices have only one of the two screens
            }
        }
        Toast.makeText(this, R.string.no_live_wallpaper, Toast.LENGTH_LONG).show();
    }

    @Override
    protected void onResume() {
        super.onResume();
        resumed = true;
        if (gone) openPage();
        if (page != null) page.onResume();
    }

    @Override
    protected void onPause() {
        resumed = false;
        if (page != null) page.onPause();   // the page saves the last change
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        if (page != null) {
            root.removeView(page);
            page.destroy();
        }
        super.onDestroy();
    }
}
