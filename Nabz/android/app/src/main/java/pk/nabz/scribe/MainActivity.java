package pk.nabz.scribe;

import android.Manifest;
import android.app.Activity;
import android.content.pm.PackageManager;
import android.content.res.AssetFileDescriptor;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import androidx.webkit.WebViewAssetLoader;

import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Nabz Scribe: the screens are web pages in a WebView (assets/web, built from the design canvas); this class does
 * what a page cannot: unpack the models, keep the note writer (llama-server) loaded, record 16 kHz audio, and run the
 * Python pipeline. Everything stays on the phone; the only sockets are to 127.0.0.1.
 */
public class MainActivity extends Activity {
    private static final String[] MODELS = {"asr_primary.bin", "asr_witness.bin", "note_writer.gguf", "lexicon.txt"};
    private static final int RATE = 16000;
    private static final int MAX_SECONDS = 180;
    private static final int LLAMA_PORT = 8081;
    private static final int THREADS = 4;

    private WebView web;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ExecutorService prep = Executors.newSingleThreadExecutor();
    private final ExecutorService work = Executors.newSingleThreadExecutor();
    private Process llama;
    private volatile String state = "starting";   // starting -> unpacking -> loading -> ready | error
    private volatile String detail = "";
    private volatile int progress = 0;
    private volatile boolean recording = false;
    private volatile boolean busy = false;
    private volatile boolean paused = false;
    private Thread recThread;
    private ByteArrayOutputStream pcm;

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        if (Build.VERSION.SDK_INT >= 30) getWindow().setDecorFitsSystemWindows(true);
        getWindow().setStatusBarColor(0xFF2F4FD8);

        final WebViewAssetLoader assets = new WebViewAssetLoader.Builder()
                .addPathHandler("/assets/", new WebViewAssetLoader.AssetsPathHandler(this)).build();
        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);          // History lives in this app's private storage
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setMediaPlaybackRequiresUserGesture(true);
        web.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                return assets.shouldInterceptRequest(r.getUrl());
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                return !"appassets.androidplatform.net".equals(r.getUrl().getHost());  // no outside pages
            }
        });
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);
        web.addJavascriptInterface(new Bridge(), "NabzNative");
        setContentView(web);
        web.loadUrl("https://appassets.androidplatform.net/assets/web/index.html");

        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED)
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, 1);
        if (!Python.isStarted()) Python.start(new AndroidPlatform(this));
        prep.execute(this::prepare);
    }

    @Override
    public void onBackPressed() {
        web.evaluateJavascript("window.nabzBack ? window.nabzBack() : false", v -> {
            if (!"true".equals(v)) MainActivity.super.onBackPressed();
        });
    }

    @Override
    protected void onDestroy() {
        recording = false;
        if (llama != null) llama.destroy();
        super.onDestroy();
    }

    // ---- start-up: unpack models, start Python, load the note writer --------------------------------------------

    private File modelDir() {
        return new File(getFilesDir(), "models");
    }

    private void prepare() {
        try {
            state = "unpacking";
            File dir = modelDir();
            dir.mkdirs();
            long total = 0, done = 0;
            for (String m : MODELS) total += assetLength(m);
            for (String m : MODELS) {
                File out = new File(dir, m);
                long len = assetLength(m);
                if (out.length() == len) { done += len; continue; }
                detail = m;
                try (InputStream in = getAssets().open("models/" + m);
                     OutputStream o = new FileOutputStream(out)) {
                    byte[] buf = new byte[1 << 20];
                    int n;
                    while ((n = in.read(buf)) > 0) {
                        o.write(buf, 0, n);
                        done += n;
                        progress = (int) (100 * done / Math.max(1, total));
                    }
                }
            }
            progress = 100;

            state = "loading";
            detail = "note writer";
            String bin = getApplicationInfo().nativeLibraryDir;
            if (!llamaHealthy()) {   // one may still be running from an earlier screen of this app
            ProcessBuilder pb = new ProcessBuilder(bin + "/libllama_server.so",
                    "-m", new File(dir, "note_writer.gguf").getPath(), "-t", String.valueOf(THREADS),
                    "-c", "2048", "--port", String.valueOf(LLAMA_PORT), "--host", "127.0.0.1", "--no-webui");
            pb.redirectErrorStream(true);
            pb.redirectOutput(new File(getCacheDir(), "llama.log"));   // timings only; prompts are not logged
            llama = pb.start();
            }

            JSONObject cfg = new JSONObject();
            cfg.put("root", dir.getPath());
            cfg.put("whisper_cli", bin + "/libwhisper_cli.so");
            cfg.put("asr_primary", new File(dir, "asr_primary.bin").getPath());
            cfg.put("asr_witness", new File(dir, "asr_witness.bin").getPath());
            cfg.put("lexicon", new File(dir, "lexicon.txt").getPath());
            cfg.put("llama_url", "http://127.0.0.1:" + LLAMA_PORT);
            cfg.put("threads", THREADS);
            cfg.put("note_input", "dual");
            cfg.put("lex_grammar", false);
            Python.getInstance().getModule("nabz_android").callAttr("init", cfg.toString());

            long t0 = System.currentTimeMillis();
            while (!llamaHealthy()) {
                if (llama != null && !llama.isAlive()) throw new RuntimeException("note writer stopped (exit " + llama.exitValue() + ")");
                if (System.currentTimeMillis() - t0 > 180_000) throw new RuntimeException("note writer did not start");
                Thread.sleep(300);
            }
            state = "ready";
            detail = "";
        } catch (Exception e) {
            state = "error";
            detail = e.getClass().getSimpleName() + ": " + e.getMessage();
        }
        push("status", statusJson());
    }

    private long assetLength(String name) throws Exception {
        try (AssetFileDescriptor fd = getAssets().openFd("models/" + name)) {   // works because stored, not deflated
            return fd.getLength();
        }
    }

    private boolean llamaHealthy() {
        try {
            HttpURLConnection c = (HttpURLConnection) new URL("http://127.0.0.1:" + LLAMA_PORT + "/health").openConnection();
            c.setConnectTimeout(500);
            c.setReadTimeout(1000);
            int code = c.getResponseCode();
            c.disconnect();
            return code == 200;
        } catch (Exception e) {
            return false;
        }
    }

    private String statusJson() {
        try {
            JSONObject j = new JSONObject();
            j.put("state", state);
            j.put("detail", detail);
            j.put("progress", progress);
            j.put("recording", recording);
            j.put("busy", busy);
            j.put("mic", checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED);
            return j.toString();
        } catch (Exception e) {
            return "{}";
        }
    }

    /** Calls window.nabzEvent(kind, data) in the page; data is JSON text. */
    private void push(String kind, String json) {
        ui.post(() -> web.evaluateJavascript("window.nabzEvent && window.nabzEvent(" + JSONObject.quote(kind) + "," + json + ")", null));
    }

    // ---- recording: 16 kHz mono 16-bit, the format both Whisper models were evaluated on -------------------------

    private boolean startRecording() {
        if (recording || busy) return false;
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            ui.post(() -> requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, 1));
            return false;
        }
        int min = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
        final AudioRecord rec;
        try {
            rec = new AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, RATE, AudioFormat.CHANNEL_IN_MONO,
                    AudioFormat.ENCODING_PCM_16BIT, Math.max(min, RATE));
            if (rec.getState() != AudioRecord.STATE_INITIALIZED) return false;
        } catch (SecurityException e) {
            return false;
        }
        pcm = new ByteArrayOutputStream(RATE * 2 * 60);
        paused = false;
        recording = true;
        recThread = new Thread(() -> {
            byte[] buf = new byte[RATE / 10 * 2];   // 100 ms
            rec.startRecording();
            long limit = (long) RATE * 2 * MAX_SECONDS;
            while (recording) {
                int n = rec.read(buf, 0, buf.length);
                if (n <= 0 || paused) continue;   // paused: keep the mic open, drop the audio
                pcm.write(buf, 0, n);
                push("level", String.valueOf(rms(buf, n)));
                if (pcm.size() >= limit) {
                    recording = false;
                    push("limit", "true");
                }
            }
            rec.stop();
            rec.release();
        }, "nabz-rec");
        recThread.start();
        return true;
    }

    private static double rms(byte[] b, int n) {
        ByteBuffer bb = ByteBuffer.wrap(b, 0, n).order(ByteOrder.LITTLE_ENDIAN);
        double sum = 0;
        int k = n / 2;
        for (int i = 0; i < k; i++) {
            double v = bb.getShort() / 32768.0;
            sum += v * v;
        }
        return Math.round(Math.sqrt(sum / Math.max(1, k)) * 1000) / 1000.0;
    }

    private byte[] stopAndCollect() {
        recording = false;
        try {
            if (recThread != null) recThread.join(2000);
        } catch (InterruptedException ignored) {
        }
        return pcm == null ? new byte[0] : pcm.toByteArray();
    }

    private void process(byte[] data) {
        if (data.length < RATE * 2) {   // under a second
            push("result", "{\"error\":\"The recording was under a second. Hold and speak, then tap the square.\"}");
            return;
        }
        busy = true;
        work.execute(() -> {
            String out;
            try {
                File wav = new File(getCacheDir(), "dictation.wav");
                writeWav(wav, data);
                out = Python.getInstance().getModule("nabz_android").callAttr("run", wav.getPath()).toString();
            } catch (Exception e) {
                out = "{\"error\":" + JSONObject.quote(e.getClass().getSimpleName() + ": " + e.getMessage()) + "}";
            }
            busy = false;
            push("result", out);
        });
    }

    private static void writeWav(File f, byte[] data) throws Exception {
        ByteBuffer h = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN);
        h.put("RIFF".getBytes()).putInt(36 + data.length).put("WAVE".getBytes()).put("fmt ".getBytes())
                .putInt(16).putShort((short) 1).putShort((short) 1).putInt(RATE).putInt(RATE * 2)
                .putShort((short) 2).putShort((short) 16).put("data".getBytes()).putInt(data.length);
        try (OutputStream o = new FileOutputStream(f)) {
            o.write(h.array());
            o.write(data);
        }
    }

    // ---- what the page can call -----------------------------------------------------------------------------------

    private class Bridge {
        @JavascriptInterface
        public String status() {
            return statusJson();
        }

        @JavascriptInterface
        public boolean start() {
            return "ready".equals(state) && startRecording();
        }

        /** Stops the recording and writes the note; the result arrives as nabzEvent("result", ...). */
        @JavascriptInterface
        public void finish() {
            process(stopAndCollect());
        }

        @JavascriptInterface
        public void pause(boolean on) {
            paused = on;
        }

        @JavascriptInterface
        public void cancel() {
            stopAndCollect();
            pcm = null;
        }
    }
}
