package com.gambiarra.infinite

import android.Manifest
import android.content.*
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.*
import android.widget.*
import androidx.appcompat.app.AppCompatActivity
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import com.google.android.material.button.MaterialButton
import com.google.android.material.card.MaterialCardView
import org.json.JSONObject

/**
 * Gambiarra Infinite - UI mobile (v2).
 *
 * Reescreve a tela inteira em cartoes Material, com botao principal unico,
 * acoes agrupadas e um painel de logs. Toda a logica pesada continua no
 * Python (android_bridge); aqui a gente so chama e mostra.
 */
class MainActivity : AppCompatActivity() {

    companion object {
        private val BG = Color.parseColor("#0B0B12")
        private val CARD = Color.parseColor("#16161F")
        private val CARD2 = Color.parseColor("#1E1E2A")
        private val ACCENT = Color.parseColor("#8B5CF6")
        private val ACCENT2 = Color.parseColor("#22D3A6")
        private val TXT = Color.parseColor("#E9E9F2")
        private val MUTED = Color.parseColor("#9A9AB5")
        private val DANGER = Color.parseColor("#F45B69")
    }

    private lateinit var baseDir: String
    private lateinit var statusDot: TextView
    private lateinit var statusTitle: TextView
    private lateinit var statusSub: TextView
    private lateinit var btnPower: MaterialButton
    private lateinit var keyValue: TextView
    private lateinit var urlValue: TextView
    private lateinit var logsView: TextView
    private lateinit var providerRow: LinearLayout
    private lateinit var presetRow: LinearLayout
    private lateinit var farmInfo: TextView
    private lateinit var cotaInfo: TextView
    private lateinit var toastRow: TextView

    private var running = false
    private var localKey = ""
    private var providersLoaded = false
    @Volatile private var autoFarm = false
    private val handler = Handler(Looper.getMainLooper())

    private val ticker = object : Runnable {
        override fun run() {
            refreshStatus()
            handler.postDelayed(this, 2000)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (Build.VERSION.SDK_INT >= 33) {
            ActivityCompat.requestPermissions(
                this, arrayOf(Manifest.permission.POST_NOTIFICATIONS), 101)
        }
        if (!Python.isStarted()) Python.start(AndroidPlatform(this))
        baseDir = GambiarraService.prepareFiles(this)
        buildUi()
        refreshStatus()
        handler.postDelayed(ticker, 1500)
    }

    override fun onDestroy() {
        handler.removeCallbacks(ticker)
        super.onDestroy()
    }

    // ------------------------------------------------------------ helpers
    private fun dp(v: Int): Int =
        (v * resources.displayMetrics.density).toInt()

    private fun card(radius: Int = 22): MaterialCardView {
        val c = MaterialCardView(this)
        c.setCardBackgroundColor(CARD)
        c.radius = dp(radius).toFloat()
        c.cardElevation = dp(1).toFloat()
        c.strokeWidth = 0
        val lp = LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            LinearLayout.LayoutParams.WRAP_CONTENT)
        lp.setMargins(0, dp(6), 0, dp(6))
        c.layoutParams = lp
        return c
    }

    private fun label(t: String, size: Float = 13f, color: Int = MUTED): TextView =
        TextView(this).apply {
            text = t
            textSize = size
            setTextColor(color)
        }

    private fun title(t: String, size: Float = 17f): TextView =
        TextView(this).apply {
            text = t
            textSize = size
            setTextColor(TXT)
            setTypeface(null, Typeface.BOLD)
        }

    private fun bigButton(text: String, color: Int = ACCENT): MaterialButton =
        MaterialButton(this).apply {
            this.text = text
            textSize = 15f
            setTextColor(Color.WHITE)
            cornerRadius = dp(18)
            insetTop = 0
            insetBottom = 0
            minHeight = dp(54)
            backgroundTintList = android.content.res.ColorStateList.valueOf(color)
            val lp = LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT)
            lp.setMargins(0, dp(6), 0, dp(6))
            layoutParams = lp
        }

    private fun smallButton(text: String, color: Int = CARD2): MaterialButton =
        MaterialButton(this).apply {
            this.text = text
            textSize = 13f
            setTextColor(TXT)
            cornerRadius = dp(14)
            insetTop = 0
            insetBottom = 0
            minHeight = dp(46)
            backgroundTintList = android.content.res.ColorStateList.valueOf(color)
            val lp = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
            lp.setMargins(dp(3), dp(3), dp(3), dp(3))
            layoutParams = lp
        }

    private fun row(vararg views: android.view.View): LinearLayout =
        LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            for (v in views) addView(v)
        }

    private fun pad(v: Int) = dp(v)

    private fun pill(t: String, color: Int): TextView =
        TextView(this).apply {
            text = t
            textSize = 11f
            setTextColor(color)
            setTypeface(null, Typeface.BOLD)
            setPadding(dp(10), dp(4), dp(10), dp(4))
            val g = GradientDrawable()
            g.cornerRadius = dp(20).toFloat()
            g.setColor(Color.parseColor("#22FFFFFF"))
            g.setStroke(dp(1), color)
            background = g
        }

    // --------------------------------------------------------------- UI
    private fun buildUi() {
        window.statusBarColor = BG
        window.navigationBarColor = BG

        val col = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(18), dp(18), dp(18), dp(28))
            setBackgroundColor(BG)
        }

        // cabecalho
        col.addView(TextView(this).apply {
            text = "Gambiarra"
            textSize = 30f
            setTextColor(TXT)
            setTypeface(null, Typeface.BOLD)
        })
        col.addView(TextView(this).apply {
            text = "Infinite · hub de IA local"
            textSize = 13f
            setTextColor(ACCENT)
            setPadding(0, dp(2), 0, dp(14))
        })

        // ---- status card
        val statusCard = card()
        val sc = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad(18), pad(16), pad(18), pad(18))
        }
        val statusHead = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        statusDot = TextView(this).apply {
            text = "●"
            textSize = 16f
            setTextColor(DANGER)
            setPadding(0, 0, dp(8), 0)
        }
        statusHead.addView(statusDot)
        statusTitle = TextView(this).apply {
            text = "Servidor parado"
            textSize = 16f
            setTextColor(TXT)
            setTypeface(null, Typeface.BOLD)
        }
        statusHead.addView(statusTitle)
        sc.addView(statusHead)
        statusSub = label("Toque em iniciar para subir o servidor local.", 12f)
        statusSub.setPadding(0, dp(4), 0, dp(12))
        sc.addView(statusSub)

        btnPower = bigButton("Iniciar servidor")
        btnPower.setOnClickListener { toggleServer() }
        sc.addView(btnPower)
        statusCard.addView(sc)
        col.addView(statusCard)

        // ---- conexao card
        val connCard = card()
        val cc = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad(18), pad(16), pad(18), pad(18))
        }
        cc.addView(title("Conexao", 15f))
        cc.addView(label("Use estes dados no cliente (OpenCode, RikkaHub, etc.)", 12f))
        cc.addView(TextView(this).apply {
            text = "\nURL"
            textSize = 11f
            setTextColor(MUTED)
        })
        urlValue = TextView(this).apply {
            text = "http://127.0.0.1:8080/v1"
            textSize = 14f
            setTextColor(ACCENT2)
            typeface = Typeface.MONOSPACE
            setTextIsSelectable(true)
        }
        cc.addView(urlValue)
        urlValue.setOnClickListener { copy("http://127.0.0.1:" + port() + "/v1") }
        cc.addView(TextView(this).apply {
            text = "\nAPI KEY LOCAL"
            textSize = 11f
            setTextColor(MUTED)
        })
        keyValue = TextView(this).apply {
            text = "…"
            textSize = 13f
            setTextColor(TXT)
            typeface = Typeface.MONOSPACE
            setTextIsSelectable(true)
        }
        cc.addView(keyValue)
        cc.addView(row(
            smallButton("Copiar URL").apply { setOnClickListener { copy("http://127.0.0.1:" + port() + "/v1") } },
            smallButton("Copiar key").apply { setOnClickListener { copy(localKey) } }
        ))
        val spaced = cc.getChildAt(cc.childCount - 1) as LinearLayout
        spaced.setPadding(0, dp(10), 0, 0)
        connCard.addView(cc)
        col.addView(connCard)

        // ---- farm card
        val farmCard = card()
        val fc = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad(18), pad(16), pad(18), pad(18))
        }
        fc.addView(title("Farm de keys", 15f))
        farmInfo = label("Sem keys novas nesta sessao.", 12f)
        farmInfo.setPadding(0, dp(4), 0, dp(8))
        fc.addView(farmInfo)
        val farm1 = bigButton("Farmar 1 key agora", ACCENT2)
        farm1.setOnClickListener { farmOne() }
        fc.addView(farm1)
        val withProxy = bigButton("Farmar 3 com proxy", Color.parseColor("#334155"))
        withProxy.setOnClickListener { farmWithProxy() }
        fc.addView(withProxy)
        fc.addView(row(
            smallButton("Ligar auto-farm").apply { setOnClickListener { toggleAuto(it as MaterialButton) } },
            smallButton("Validar keys").apply { setOnClickListener { validateKeys() } }
        ))
        val fr = fc.getChildAt(fc.childCount - 1) as LinearLayout
        fr.setPadding(0, dp(8), 0, 0)
        farmCard.addView(fc)
        col.addView(farmCard)

        // ---- cota gratis / infinito card
        val freeCard = card()
        val frc = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad(18), pad(16), pad(18), pad(18))
        }
        frc.addView(title("Cota grátis · infinito", 15f))
        cotaInfo = label("Sem key: Pollinations · LLM7 · BeaverNet anônimo.", 12f)
        cotaInfo.setPadding(0, dp(4), 0, dp(8))
        frc.addView(cotaInfo)
        frc.addView(bigButton("Cadastrar no BeaverNet", Color.parseColor("#8B5A2B")).apply {
            setOnClickListener {
                startActivityForResult(Intent(this@MainActivity,
                    BeaverActivity::class.java), 42)
            }
        })
        frc.addView(row(
            smallButton("Testar sem key").apply { setOnClickListener { testarKeyless() } },
            smallButton("Farm automático").apply { setOnClickListener { farmAuto() } }
        ))
        frc.addView(row(
            smallButton("Trocar key Beaver").apply { setOnClickListener { trocarBeaver() } },
            smallButton("Ver provedores").apply { setOnClickListener { verProvedores() } }
        ))
        freeCard.addView(frc)
        col.addView(freeCard)

        // ---- providers card
        val provCard = card()
        val pc = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad(18), pad(16), pad(18), pad(18))
        }
        pc.addView(title("Provedor ativo", 15f))
        providerRow = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        pc.addView(providerRow)
        pc.addView(TextView(this).apply {
            text = "\nAdicionar gateway"
            textSize = 12f
            setTextColor(MUTED)
            setPadding(0, dp(10), 0, dp(4))
        })
        presetRow = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        pc.addView(presetRow)
        provCard.addView(pc)
        col.addView(provCard)

        // ---- logs card
        val logCard = card()
        val lc = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(pad(16), pad(14), pad(16), pad(14))
        }
        lc.addView(title("Logs", 15f))
        logsView = TextView(this).apply {
            text = "aguardando…"
            textSize = 11f
            setTextColor(Color.parseColor("#7CF2C0"))
            typeface = Typeface.MONOSPACE
            setPadding(0, dp(8), 0, 0)
            setTextIsSelectable(true)
            maxLines = 40
        }
        lc.addView(logsView)
        logCard.addView(lc)
        col.addView(logCard)

        toastRow = label("", 12f, ACCENT2)
        col.addView(toastRow)

        val scroll = ScrollView(this).apply {
            setBackgroundColor(BG)
            addView(col)
        }
        setContentView(scroll)
    }

    // ----------------------------------------------------------- actions
    private fun port(): Int {
        return try {
            val j = JSONObject(py("status_json", baseDir) ?: "{}")
            j.optInt("porta", 8080)
        } catch (e: Exception) { 8080 }
    }

    private fun toggleServer() {
        if (running) {
            val i = Intent(this, GambiarraService::class.java).apply { action = GambiarraService.ACTION_STOP }
            startService(i)
            running = false
            setStatus(false, "Servidor parado", "Toque em iniciar para subir o servidor local.")
        } else {
            btnPower.text = "Subindo…"
            btnPower.isEnabled = false
            val i = Intent(this, GambiarraService::class.java).apply { action = GambiarraService.ACTION_START }
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) startForegroundService(i) else startService(i)
            handler.postDelayed({ refreshStatus(); btnPower.isEnabled = true }, 2500)
        }
    }

    private fun farmOne() {
        toast("Farmando 1 key…")
        pyAsync("farmar_uma", baseDir) { out ->
            val j = JSONObject(out ?: "{}")
            if (j.optBoolean("ok")) toast("Key criada. Total: " + j.optInt("total", 0))
            else toast("Falhou: " + j.optString("erro", "?"))
            refreshStatus()
        }
    }

    private fun farmWithProxy() {
        toast("Farmando 3 keys com proxy…")
        pyAsync("farmar_com_proxy_json", baseDir, 3) { out ->
            val j = JSONObject(out ?: "{}")
            toast("Criadas: " + j.optInt("criadas", 0) + " · falhas: " + j.optInt("falhas", 0))
            refreshStatus()
        }
    }

    private fun toggleAuto(btn: MaterialButton) {
        autoFarm = !autoFarm
        btn.text = if (autoFarm) "Parar auto-farm" else "Ligar auto-farm"
        if (autoFarm) {
            Thread {
                val py = Python.getInstance().getModule("android_bridge")
                while (autoFarm) {
                    try { py.callAttr("farmar_uma", baseDir) } catch (e: Exception) { }
                    Thread.sleep(4000)
                }
            }.start()
        }
    }

    private fun validateKeys() {
        toast("Validando keys salvas…")
        pyAsync("validar_salvas_json", baseDir) { out ->
            val j = JSONObject(out ?: "{}")
            if (j.optBoolean("ok")) {
                toast("Total " + j.optInt("total", 0) +
                        " · boas " + j.optJSONArray("boas")?.length() +
                        " · mortas " + j.optJSONArray("mortas")?.length())
            } else {
                toast("Erro: " + j.optString("erro", "?"))
            }
            refreshStatus()
        }
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == 42 && resultCode == RESULT_OK) {
            toast("Key do BeaverNet capturada — validando…")
            pyAsync("beaver_importar_json", baseDir) { out ->
                val j = JSONObject(out ?: "{}")
                if (j.optBoolean("ok")) {
                    toast("BeaverNet conectado. Total: " + j.optInt("total", 0))
                    verProvedores()
                } else {
                    toast("Falha: " + j.optString("erro", "?"))
                }
                refreshStatus()
            }
        }
    }

    private fun testarKeyless() {
        toast("Testando provedores sem key…")
        cotaInfo.text = "testando…"
        pyAsync("keyless_testar_json", baseDir) { out ->
            try {
                val j = JSONObject(out ?: "{}")
                val sb = StringBuilder()
                for (k in j.keys()) {
                    val v = j.getJSONObject(k)
                    sb.append(if (v.optBoolean("ok")) "OK " else "FAIL ")
                    sb.append(k).append('\n')
                }
                cotaInfo.text = sb.toString().trimEnd()
                toast("Teste concluído")
            } catch (e: Exception) {
                cotaInfo.text = "erro no teste"
            }
        }
    }

    private fun farmAuto() {
        toast("Criando key automática (NightRouter)…")
        pyAsync("farmar_provedor_json", baseDir, "nightrouter", 1) { out ->
            val j = JSONObject(out ?: "{}")
            toast(if (j.optBoolean("ok")) "Key criada. Total: " + j.optInt("total", 0)
            else "Falha: " + j.optString("falhas", "?"))
            refreshStatus()
        }
    }

    private fun trocarBeaver() {
        val f = java.io.File(filesDir, "dados/beaver_key.txt")
        if (!f.exists()) {
            toast("Cadastre no BeaverNet primeiro")
            return
        }
        val key = f.readText().trim()
        if (key.isEmpty()) {
            toast("Sem key salva")
            return
        }
        toast("Pedindo key nova ao BeaverNet…")
        pyAsync("beaver_trocar_json", baseDir, key) { out ->
            val j = JSONObject(out ?: "{}")
            toast(if (j.optBoolean("ok")) "Key trocada. Total: " + j.optInt("total", 0)
            else "Falha: " + j.optString("erro", "?"))
            refreshStatus()
        }
    }

    private fun verProvedores() {
        toast("Carregando catálogo de cotas…")
        pyAsync("provedores_cota_json", baseDir) { out ->
            try {
                val j = JSONObject(out ?: "{}")
                val r = j.optJSONObject("resumo") ?: JSONObject()
                cotaInfo.text = ("Sem key: " + r.optInt("sem_key") +
                        " · automáticos: " + r.optInt("auto") +
                        " · WebView: " + r.optInt("manual"))
            } catch (e: Exception) { }
        }
    }

    private fun refreshStatus() {
        pyAsync("status_json", baseDir) { out ->
            try {
                val j = JSONObject(out ?: "{}")
                running = j.optBoolean("rodando", false)
                localKey = j.optString("local_key", "")
                setStatus(running,
                    if (running) "Servidor rodando" else "Servidor parado",
                    if (running) "Ouvindo em http://127.0.0.1:" + j.optInt("porta", 8080) + "/v1"
                    else "Toque em iniciar para subir o servidor local.")
                btnPower.text = if (running) "Parar servidor" else "Iniciar servidor"
                urlValue.text = "http://127.0.0.1:" + j.optInt("porta", 8080) + "/v1"
                keyValue.text = if (localKey.isEmpty()) "…" else localKey
                farmInfo.text = "Keys: " + j.optInt("keys_total", 0) +
                        " · uteis: " + j.optInt("keys_uteis", 0) +
                        " · modelos: " + j.optInt("modelos", 0)
                logsView.text = j.optString("logs", "aguardando…")
                if (!providersLoaded) {
                    providersLoaded = true
                    loadProviders()
                }
            } catch (e: Exception) { }
        }
    }

    private fun loadProviders() {
        pyAsync("listar_providers_json", baseDir) { out ->
            providerRow.removeAllViews()
            try {
                val j = JSONObject(out ?: "{}")
                val arr = j.optJSONArray("providers") ?: return@pyAsync
                for (i in 0 until arr.length()) {
                    val p = arr.getJSONObject(i)
                    val nome = p.optString("nome")
                    val b = smallButton(p.optString("titulo", nome),
                        if (p.optBoolean("ativo")) ACCENT else CARD2)
                    b.layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT)
                    b.setOnClickListener { switchProvider(nome) }
                    providerRow.addView(b)
                }
            } catch (e: Exception) { }
        }
        pyAsync("presets_json", baseDir) { out ->
            presetRow.removeAllViews()
            try {
                val j = JSONObject(out ?: "{}")
                val arr = j.optJSONArray("presets") ?: return@pyAsync
                for (i in 0 until arr.length()) {
                    val p = arr.getJSONObject(i)
                    val nome = p.optString("nome")
                    val b = smallButton("+ " + p.optString("titulo", nome), CARD2)
                    b.layoutParams = LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT,
                        LinearLayout.LayoutParams.WRAP_CONTENT)
                    b.setOnClickListener { addPreset(nome) }
                    presetRow.addView(b)
                }
            } catch (e: Exception) { }
        }
    }

    private fun switchProvider(nome: String) {
        toast("Trocando provedor…")
        pyAsync("trocar_provider", baseDir, nome) { out ->
            toast("Provedor: " + (JSONObject(out ?: "{}").optString("titulo", nome)))
            providersLoaded = true
            loadProviders()
        }
    }

    private fun addPreset(nome: String) {
        pyAsync("adicionar_preset_json", baseDir, nome) { out ->
            val j = JSONObject(out ?: "{}")
            if (j.optBoolean("ok")) toast("Adicionado: " + j.optString("titulo", nome) +
                    " · agora coloque a key na aba do provedor")
            else toast("Erro: " + j.optString("erro", "?"))
            providersLoaded = true
            loadProviders()
        }
    }

    // ----------------------------------------------------------- bridge
    private fun py(fn: String, vararg args: Any?): String? = try {
        Python.getInstance().getModule("android_bridge").callAttr(fn, *args).toString()
    } catch (e: Exception) {
        null
    }

    private fun pyAsync(fn: String, vararg args: Any?, done: (String?) -> Unit) {
        Thread {
            val out = py(fn, *args)
            handler.post { done(out) }
        }.start()
    }

    private fun setStatus(ok: Boolean, titulo: String, sub: String) {
        statusDot.setTextColor(if (ok) ACCENT2 else DANGER)
        statusTitle.text = titulo
        statusSub.text = sub
    }

    private fun copy(text: String) {
        if (text.isEmpty()) { toast("Nada para copiar"); return }
        val cm = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        cm.setPrimaryClip(ClipData.newPlainText("gambiarra", text))
        toast("Copiado")
    }

    private fun toast(t: String) {
        toastRow.text = t
        toastRow.setTextColor(TXT)
    }
}
