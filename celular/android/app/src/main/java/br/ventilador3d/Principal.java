package br.ventilador3d;

import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;
import android.net.Uri;
import android.os.Bundle;
import android.util.Base64;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONObject;

import java.io.IOException;
import java.io.InputStream;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.util.Collections;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;

/** Casca do app: mostra a página que vem dentro do APK e faz só a conexão TCP com o ventilador. */
public class Principal extends Activity {
    private static final String ORIGEM = "ventilador.invalid", HOST = "192.168.4.1";
    private static final int ESCOLHER = 1;

    private WebView web;
    private ValueCallback<Uri[]> escolha;
    private volatile Network wifi;
    private ConnectivityManager redes;
    private ConnectivityManager.NetworkCallback vigia;
    private final Map<Integer, Socket> canais = new ConcurrentHashMap<>();
    private final AtomicInteger numero = new AtomicInteger();
    private final ExecutorService fila = Executors.newCachedThreadPool();

    @Override
    protected void onCreate(Bundle estado) {
        super.onCreate(estado);
        vigiarWifi();
        web = new WebView(this);
        web.setBackgroundColor(0xFF14161B);
        web.setFitsSystemWindows(true);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        web.setWebViewClient(new Pagina());
        web.setWebChromeClient(new Seletor());
        web.addJavascriptInterface(new Nativo(), "Nativo");
        setContentView(web);
        web.loadUrl("https://" + ORIGEM + "/index.html");
    }

    @Override
    protected void onDestroy() {
        redes.unregisterNetworkCallback(vigia);
        for (Socket c : canais.values()) fechar(c);
        fila.shutdown();
        web.destroy();
        super.onDestroy();
    }

    @Override
    public void onBackPressed() {
        moveTaskToBack(true);       // voltar não pode matar um envio no meio
    }

    /** O WiFi do ventilador não tem internet, e o Android mandaria tudo pelo 4G. Guarda a rede WiFi para usá-la sempre. */
    private void vigiarWifi() {
        redes = (ConnectivityManager) getSystemService(Context.CONNECTIVITY_SERVICE);
        NetworkRequest pedido = new NetworkRequest.Builder().addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
                .removeCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET).build();
        vigia = new ConnectivityManager.NetworkCallback() {
            @Override
            public void onAvailable(Network n) {
                wifi = n;
            }

            @Override
            public void onLost(Network n) {
                if (n.equals(wifi)) wifi = null;
            }
        };
        redes.registerNetworkCallback(pedido, vigia);
    }

    /** Entrega os arquivos do app em um endereço que não existe na internet, e bloqueia qualquer outro. */
    private class Pagina extends WebViewClient {
        @Override
        public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
            Uri u = r.getUrl();
            if ("blob".equals(u.getScheme()) || "data".equals(u.getScheme())) return null;
            try {
                if (!ORIGEM.equals(u.getHost()) || u.getPath() == null || u.getPath().contains("..")) throw new IOException();
                String nome = u.getPath().substring(1);
                String tipo = nome.endsWith(".html") ? "text/html" : nome.endsWith(".js") ? "text/javascript"
                        : nome.endsWith(".css") ? "text/css" : "application/octet-stream";
                return new WebResourceResponse(tipo, "utf-8", getAssets().open("www/" + nome));
            } catch (IOException | RuntimeException e) {
                return new WebResourceResponse("text/plain", "utf-8", 404, "Nao existe", Collections.emptyMap(), null);
            }
        }

        @Override
        public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
            return !ORIGEM.equals(r.getUrl().getHost());
        }
    }

    private class Seletor extends WebChromeClient {
        @Override
        public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> retorno, FileChooserParams p) {
            if (escolha != null) escolha.onReceiveValue(null);
            escolha = retorno;
            try {
                startActivityForResult(new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE)
                        .setType("*/*"), ESCOLHER);
                return true;
            } catch (ActivityNotFoundException e) {
                escolha = null;
                return false;
            }
        }
    }

    @Override
    protected void onActivityResult(int pedido, int resultado, Intent dados) {
        super.onActivityResult(pedido, resultado, dados);
        if (pedido != ESCOLHER || escolha == null) return;
        Uri u = resultado == RESULT_OK && dados != null ? dados.getData() : null;
        escolha.onReceiveValue(u == null ? null : new Uri[]{u});
        escolha = null;
    }

    private static void fechar(Socket c) {
        try {
            c.close();
        } catch (IOException e) {
            // já estava fechado
        }
    }

    private class Nativo {
        @JavascriptInterface
        public void pedir(String texto) {
            fila.execute(() -> {
                int pedido = 0;
                try {
                    JSONObject p = new JSONObject(texto);
                    pedido = p.getInt("pedido");
                    responder(pedido, true, atender(p));
                } catch (Exception e) {
                    responder(pedido, false, String.valueOf(e.getMessage()));
                }
            });
        }
    }

    private void responder(int pedido, boolean ok, Object valor) {
        String v = valor instanceof Integer ? valor.toString() : JSONObject.quote(valor == null ? "" : (String) valor);
        runOnUiThread(() -> web.evaluateJavascript("respostaPonte(" + pedido + "," + ok + "," + v + ")", null));
    }

    private Object atender(JSONObject p) throws Exception {
        switch (p.getString("metodo")) {
            case "conectar": {
                int porta = p.getInt("porta");
                if (porta != 5233 && porta != 5499) throw new IOException("porta");
                Network n = wifi;
                Socket c = n == null ? new Socket() : n.getSocketFactory().createSocket();
                try {
                    c.connect(new InetSocketAddress(HOST, porta), 4000);
                    c.setTcpNoDelay(true);
                } catch (IOException e) {
                    fechar(c);
                    throw e;
                }
                int i = numero.incrementAndGet();
                canais.put(i, c);
                return i;
            }
            case "enviar":
                canal(p).getOutputStream().write(Base64.decode(p.getString("dados"), Base64.DEFAULT));
                return null;
            case "receber": {
                Socket c = canal(p);
                c.setSoTimeout(Math.max(1, p.getInt("ms")));
                byte[] b = new byte[8192];
                InputStream e = c.getInputStream();
                try {
                    int n = e.read(b);
                    if (n < 0) throw new IOException("fechada");
                    return Base64.encodeToString(b, 0, n, Base64.NO_WRAP);
                } catch (SocketTimeoutException t) {
                    return "";
                }
            }
            case "fechar": {
                Socket c = canais.remove(p.getInt("id"));
                if (c != null) fechar(c);
                return null;
            }
            case "acordado": {
                boolean sim = p.getBoolean("sim");
                runOnUiThread(() -> {
                    if (sim) getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                    else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                });
                return null;
            }
            default:
                throw new IOException("metodo");
        }
    }

    private Socket canal(JSONObject p) throws Exception {
        Socket c = canais.get(p.getInt("id"));
        if (c == null) throw new IOException("fechada");
        return c;
    }
}
