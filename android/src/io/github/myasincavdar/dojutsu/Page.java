package io.github.myasincavdar.dojutsu;

import android.annotation.SuppressLint;
import android.content.Context;
import android.content.res.AssetManager;
import android.graphics.Color;
import android.net.Uri;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.util.Collections;
import java.util.function.Consumer;

/**
 * The Studio page from the package, shown by the system's WebView under an address of its own, so its settings are saved.
 * The Studio and the wallpaper share them: the page itself notices when the other one has changed something.
 */
final class Page {
    private static final String HOST = "dojutsu.localhost";

    private Page() { }

    /**
     * @param gone called when Android has ended the process that draws the page (for example to free memory): the view
     *             cannot be used any more
     * @param link called for a link that leads out of the page
     */
    @SuppressLint("SetJavaScriptEnabled")
    static WebView open(Context context, String query, Runnable gone, Consumer<Uri> link) {
        WebView view = new WebView(context);
        view.setBackgroundColor(Color.BLACK);
        WebSettings settings = view.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setMediaPlaybackRequiresUserGesture(false);
        settings.setTextZoom(100);
        AssetManager assets = context.getApplicationContext().getAssets();
        view.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest request) {
                String path = request.getUrl().getPath();
                if (HOST.equals(request.getUrl().getHost()) && path != null && path.length() > 1) {
                    try {
                        return new WebResourceResponse(type(path), "utf-8", assets.open(path.substring(1)));
                    } catch (IOException ignored) {
                        // not in the package: answered below
                    }
                }
                return new WebResourceResponse("text/plain", "utf-8", 404, "Not Found", Collections.emptyMap(),
                        new ByteArrayInputStream(new byte[0]));
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest request) {
                if (HOST.equals(request.getUrl().getHost())) return false;
                link.accept(request.getUrl());
                return true;
            }

            @Override
            public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail detail) {
                gone.run();
                return true;   // without this Android would end the whole app
            }
        });
        view.loadUrl("https://" + HOST + "/index.html" + query);
        return view;
    }

    private static String type(String path) {
        if (path.endsWith(".html")) return "text/html";
        if (path.endsWith(".json")) return "application/json";
        if (path.endsWith(".png")) return "image/png";
        return "application/octet-stream";
    }
}
