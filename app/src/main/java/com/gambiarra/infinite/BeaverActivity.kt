package com.gambiarra.infinite

import android.annotation.SuppressLint
import android.graphics.Color
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.webkit.JavascriptInterface
import android.webkit.WebChromeClient
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import java.io.File

/**
 * Cadastro do BeaverNet dentro do app.
 *
 * O site usa turnstile + proof-of-work em WebAssembly (cap/hashwx). O
 * WebView roda o JS oficial, resolve os dois desafios e guarda a key em
 * localStorage. A gente só observa e copia para dados/beaver_key.txt;
 * o bridge importa, valida e salva no pool de keys do hub.
 */
class BeaverActivity : AppCompatActivity() {

    private lateinit var web: WebView
    private lateinit var info: TextView
    private val handler = Handler(Looper.getMainLooper())
    private var done = false
    private var tentativas = 0

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val root = FrameLayout(this).apply { setBackgroundColor(Color.parseColor("#0B0B12")) }
        web = WebView(this).apply {
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.databaseEnabled = true
            settings.cacheMode = WebSettings.LOAD_DEFAULT
            settings.userAgentString = ("Mozilla/5.0 (Linux; Android 13; Mobile) " +
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Mobile Safari/537.36")
            webViewClient = object : WebViewClient() {
                override fun onPageFinished(view: WebView?, url: String?) {
                    super.onPageFinished(view, url)
                    info.text = "Página carregada — conclua o cadastro no site"
                }
            }
            webChromeClient = WebChromeClient()
            addJavascriptInterface(object {
                @JavascriptInterface
                fun entrou() {
                    handler.post { capturar() }
                }
            }, "GambiarraHook")
        }

        info = TextView(this).apply {
            text = "Abrindo BeaverNet…"
            setTextColor(Color.parseColor("#22D3A6"))
            textSize = 13f
            setPadding(20, 12, 20, 12)
        }

        val holder = android.widget.LinearLayout(this).apply {
            orientation = android.widget.LinearLayout.VERTICAL
            addView(info)
            addView(web, android.widget.LinearLayout.LayoutParams(
                android.view.ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        }
        root.addView(holder)
        setContentView(root)
        title = "BeaverNet — cadastro"

        web.loadUrl("https://net.beaverai.org/signup")
        handler.postDelayed(poller, 1500)
    }

    private val poller = object : Runnable {
        override fun run() {
            if (!done) {
                capturar()
                tentativas++
                if (tentativas < 600) handler.postDelayed(this, 1500)
            }
        }
    }

    private fun capturar() {
        if (done) return
        val js = """(function(){
            try {
                var k = localStorage.getItem('beaver-net.apiKey');
                if (!k) k = localStorage.getItem('beaver-dam.apiKey');
                if (k && typeof GambiarraHook !== 'undefined') GambiarraHook.entrou();
                return k || '';
            } catch(e) { return ''; }
        })()"""
        web.evaluateJavascript(js) { value ->
            if (done) return@evaluateJavascript
            val key = value?.trim('"')?.trim().orEmpty()
            if (key.startsWith("bn-") || key.startsWith("bd-")) {
                done = true
                salvar(key)
            }
        }
    }

    private fun salvar(key: String) {
        try {
            val dir = File(filesDir, "dados")
            dir.mkdirs()
            File(dir, "beaver_key.txt").writeText(key)
            info.text = "Key capturada — voltando ao app"
            setResult(RESULT_OK)
            handler.postDelayed({ finish() }, 500)
        } catch (e: Exception) {
            info.text = "Falha ao salvar: ${e.message}"
            done = false
        }
    }

    override fun onDestroy() {
        handler.removeCallbacks(poller)
        super.onDestroy()
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        setResult(RESULT_CANCELED)
        finish()
    }
}
