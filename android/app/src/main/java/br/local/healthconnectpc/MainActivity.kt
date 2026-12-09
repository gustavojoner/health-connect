package br.local.healthconnectpc

import android.app.AlertDialog
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.activity.ComponentActivity
import androidx.health.connect.client.PermissionController
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.launch
import org.json.JSONObject
import java.text.DateFormat
import java.util.Date

class MainActivity : ComponentActivity() {
    private lateinit var prefs: Prefs
    private lateinit var pcText: TextView
    private lateinit var lastText: TextView
    private lateinit var autoText: TextView
    private lateinit var permBtn: Button
    private lateinit var pairBtn: Button
    private lateinit var sendBtn: Button
    private lateinit var unpairBtn: Button
    private var busy = false

    private val teal = Color.parseColor("#0FB3A6")

    private val permissions = registerForActivityResult(PermissionController.createRequestPermissionResultContract()) {
        refresh()
        if (prefs.paired) send()
    }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    private fun text(size: Float, bold: Boolean = false, color: Int? = null) = TextView(this).apply {
        textSize = size
        if (bold) typeface = Typeface.DEFAULT_BOLD
        color?.let { setTextColor(it) }
        setPadding(0, dp(4), 0, dp(4))
    }

    private fun button(label: String, primary: Boolean = false, onClick: () -> Unit) = Button(this).apply {
        text = label
        isAllCaps = false
        if (primary) {
            setTextColor(Color.WHITE)
            background = GradientDrawable().apply { cornerRadius = dp(24).toFloat(); setColor(teal) }
        }
        layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(52)).apply { topMargin = dp(10) }
        setOnClickListener { onClick() }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        prefs = Prefs(this)
        val pad = dp(24)
        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        col.addView(text(26f, true, teal).apply { text = "HEALTH CONNECT"; letterSpacing = 0.05f })
        col.addView(text(14f).apply { text = "Envia os dados do relógio para o seu computador pela rede Wi-Fi de casa."; alpha = 0.7f })
        val card = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(18), dp(14), dp(18), dp(14))
            background = GradientDrawable().apply { cornerRadius = dp(18).toFloat(); setColor(Color.argb(28, 15, 179, 166)) }
            layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply {
                topMargin = dp(20); bottomMargin = dp(10)
            }
        }
        pcText = text(17f, true)
        lastText = text(14f)
        autoText = text(13f).apply { alpha = 0.7f }
        card.addView(pcText)
        card.addView(lastText)
        card.addView(autoText)
        col.addView(card)
        sendBtn = button("Enviar agora", primary = true) { send() }
        permBtn = button("Permitir acesso no Health Connect") { askPermissions() }
        pairBtn = button("Parear com o computador") { pair() }
        unpairBtn = button("Desparear") { unpair() }
        listOf(sendBtn, permBtn, pairBtn, unpairBtn).forEach { col.addView(it) }
        val scroll = ScrollView(this).apply { addView(col); clipToPadding = false }
        scroll.setOnApplyWindowInsetsListener { v, insets ->
            val b = insets.getInsets(android.view.WindowInsets.Type.systemBars())
            v.setPadding(pad + b.left, pad + b.top, pad + b.right, pad + b.bottom)
            insets
        }
        setContentView(scroll)
    }

    override fun onResume() {
        super.onResume()
        refresh()
        if (prefs.paired && System.currentTimeMillis() - prefs.lastTry > 10 * 60_000) send()
    }

    private fun when_(ms: Long) = DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT).format(Date(ms))

    private fun refresh() {
        val paired = prefs.paired
        pcText.text = if (paired) "${prefs.pcName ?: "Computador"} · ${prefs.host}" else "Nenhum computador pareado"
        lastText.text = when {
            busy -> "Enviando…"
            prefs.lastOk > 0 && prefs.lastOk >= prefs.lastTry -> "Último envio: ${when_(prefs.lastOk)} · ${prefs.lastMsg}"
            prefs.lastMsg != null -> "${prefs.lastMsg}" + if (prefs.lastOk > 0) "\nÚltimo envio ok: ${when_(prefs.lastOk)}" else ""
            else -> if (paired) "Ainda não enviou" else "Toque em Parear com o computador"
        }
        sendBtn.isEnabled = paired && !busy
        sendBtn.visibility = if (paired) View.VISIBLE else View.GONE
        pairBtn.visibility = if (paired) View.GONE else View.VISIBLE
        unpairBtn.visibility = if (paired) View.VISIBLE else View.GONE
        if (!Health.available(this)) {
            autoText.text = "Health Connect indisponível neste celular"
            permBtn.visibility = View.GONE
            return
        }
        lifecycleScope.launch {
            val client = Health.client(this@MainActivity)
            val granted = client.permissionController.getGrantedPermissions()
            val wanted = Health.wanted(client)
            permBtn.visibility = if (granted.containsAll(wanted)) View.GONE else View.VISIBLE
            autoText.text = when {
                granted.none { it in Health.READ } -> "Permita o acesso aos dados no Health Connect"
                !Health.backgroundSupported(client) -> "Este Android não permite leitura em segundo plano. O envio acontece sempre que você abre o app."
                Health.BACKGROUND !in granted -> "Envio automático desligado: permita \"acessar dados em segundo plano\"."
                paired -> "Envio automático a cada 30 min, só no Wi-Fi."
                else -> "Envio automático liga depois do pareamento."
            }
        }
    }

    private fun askPermissions() {
        if (!Health.available(this)) return
        permissions.launch(Health.wanted(Health.client(this)))
    }

    private fun send() {
        if (busy || !prefs.paired) return
        busy = true
        refresh()
        lifecycleScope.launch {
            val msg = try {
                Sync.run(this@MainActivity, background = false)
            } catch (e: SyncFailed) {
                e.message
            }
            busy = false
            refresh()
            android.widget.Toast.makeText(this@MainActivity, msg, android.widget.Toast.LENGTH_SHORT).show()
        }
    }

    private fun unpair() {
        AlertDialog.Builder(this)
            .setTitle("Desparear?")
            .setMessage("O envio para ${prefs.pcName ?: "o computador"} para até você parear de novo.")
            .setNegativeButton("Cancelar", null)
            .setPositiveButton("Desparear") { _, _ ->
                SyncWorker.cancel(this)
                prefs.unpair()
                refresh()
            }
            .show()
    }

    private fun section(label: String) = text(13f, true, teal).apply {
        text = label.uppercase()
        letterSpacing = 0.08f
        setPadding(0, dp(18), 0, dp(8))
    }

    private fun box(fill: Int, stroke: Int, radius: Int = 16) = GradientDrawable().apply {
        cornerRadius = dp(radius).toFloat()
        setColor(fill)
        setStroke(dp(1), stroke)
    }

    private fun pcRow(pc: Pc, onClick: () -> Unit) = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL
        gravity = Gravity.CENTER_VERTICAL
        setPadding(dp(14), dp(12), dp(14), dp(12))
        background = box(Color.argb(24, 15, 179, 166), Color.argb(90, 15, 179, 166))
        layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { bottomMargin = dp(8) }
        isClickable = true
        isFocusable = true
        foreground = android.graphics.drawable.RippleDrawable(android.content.res.ColorStateList.valueOf(Color.argb(60, 15, 179, 166)), null, box(Color.WHITE, Color.TRANSPARENT))
        setOnClickListener { onClick() }
        addView(TextView(this@MainActivity).apply {
            text = "PC"
            textSize = 13f
            typeface = Typeface.DEFAULT_BOLD
            setTextColor(Color.WHITE)
            gravity = Gravity.CENTER
            background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(teal) }
            layoutParams = LinearLayout.LayoutParams(dp(40), dp(40)).apply { marginEnd = dp(14) }
        })
        addView(LinearLayout(this@MainActivity).apply {
            orientation = LinearLayout.VERTICAL
            layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
            addView(text(16f, true).apply { text = pc.name; setPadding(0, 0, 0, 0) })
            addView(text(14f).apply { text = "${pc.host}:${pc.port}"; alpha = 0.7f; setPadding(0, dp(2), 0, 0) })
        })
        addView(text(26f, false, teal).apply { text = "›"; setPadding(dp(8), 0, 0, dp(4)) })
    }

    private fun pair() {
        val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(24), dp(4), dp(24), dp(8)) }
        col.addView(section("Computadores na rede Wi-Fi"))
        val status = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        val spinner = android.widget.ProgressBar(this).apply { layoutParams = LinearLayout.LayoutParams(dp(22), dp(22)).apply { marginEnd = dp(10) } }
        val statusText = text(14f).apply { alpha = 0.8f }
        status.addView(spinner)
        status.addView(statusText)
        col.addView(status)
        val list = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(0, dp(8), 0, 0) }
        col.addView(list)
        val again = Button(this, null, android.R.attr.borderlessButtonStyle).apply {
            text = "Procurar de novo"
            isAllCaps = false
            setTextColor(teal)
        }
        col.addView(again)
        col.addView(section("Ou digite o endereço do computador"))
        val field = EditText(this).apply {
            hint = "Ex.: 10.1.1.185"
            setText(prefs.host ?: "")
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            textSize = 18f
            isSingleLine = true
            setPadding(dp(16), dp(14), dp(16), dp(14))
            background = box(Color.TRANSPARENT, teal, 12).apply { setStroke(dp(2), teal) }
        }
        col.addView(field)
        col.addView(text(12f).apply { text = "O IP aparece no PC em Configurações → Celular → Este computador. Porta padrão 8766."; alpha = 0.65f })
        val go = button("Conectar a este endereço", primary = true) {}
        col.addView(go)
        val dialog = AlertDialog.Builder(this)
            .setTitle("Parear com o computador")
            .setView(ScrollView(this).apply { addView(col) })
            .setNegativeButton("Cancelar", null)
            .show()
        go.setOnClickListener {
            val parts = field.text.toString().trim().removePrefix("https://").split(":")
            val host = parts[0].trim()
            if (host.isEmpty()) {
                field.error = "Digite o IP do computador"
                return@setOnClickListener
            }
            dialog.dismiss()
            confirm(Pc(host, host, parts.getOrNull(1)?.toIntOrNull() ?: 8766, null))
        }
        fun search() {
            again.isEnabled = false
            spinner.visibility = View.VISIBLE
            statusText.text = "Procurando…"
            list.removeAllViews()
            lifecycleScope.launch {
                val found = runCatching { Net.discover(this@MainActivity) }.getOrDefault(emptyList())
                if (!dialog.isShowing) return@launch
                spinner.visibility = View.GONE
                again.isEnabled = true
                statusText.text = when (found.size) {
                    0 -> "Nenhum computador encontrado. Confira se o PC está ligado e no mesmo Wi-Fi, ou digite o endereço abaixo."
                    1 -> "1 computador encontrado. Toque para parear."
                    else -> "${found.size} computadores encontrados. Toque para parear."
                }
                found.forEach { pc -> list.addView(pcRow(pc) { dialog.dismiss(); confirm(pc) }) }
            }
        }
        again.setOnClickListener { search() }
        search()
    }

    private fun wrap(v: View) = LinearLayout(this).apply { setPadding(dp(24), dp(8), dp(24), 0); addView(v) }

    private fun confirm(pc: Pc) {
        lifecycleScope.launch {
            val pin = Pin(null)
            val hello = runCatching { Net.call(pc.host, pc.port, "/hello", pin) }.getOrElse {
                toast("Não conectou em ${pc.host}:${pc.port}")
                return@launch
            }
            val fp = pin.seen
            if (!hello.ok || fp == null) return@launch toast("Resposta inesperada do computador")
            if (pc.fp != null && !pc.fp.equals(fp, ignoreCase = true)) return@launch toast("Certificado diferente do anunciado na rede. Pareamento cancelado.")
            val name = hello.body.optString("name", pc.name)
            val input = EditText(this@MainActivity).apply {
                hint = "000000"
                inputType = InputType.TYPE_CLASS_NUMBER
                textSize = 26f
                gravity = Gravity.CENTER
                letterSpacing = 0.3f
            }
            AlertDialog.Builder(this@MainActivity)
                .setTitle("Código do computador")
                .setMessage("No computador $name, abra Configurações → Celular → Parear celular.\n\nConfira se a impressão digital lá é:\n${Net.short(fp)}")
                .setView(wrap(input))
                .setNegativeButton("Cancelar", null)
                .setPositiveButton("Parear") { _, _ -> finishPair(pc, name, fp, input.text.toString().filter(Char::isDigit)) }
                .show()
        }
    }

    private fun finishPair(pc: Pc, name: String, fp: String, code: String) {
        lifecycleScope.launch {
            val body = JSONObject().put("code", code).put("device", Sync.deviceName(this@MainActivity)).toString().toByteArray()
            val reply = runCatching { Net.call(pc.host, pc.port, "/pair", Pin(fp), body) }.getOrElse {
                return@launch toast("Falha ao parear: ${it.message}")
            }
            if (!reply.ok) return@launch toast(reply.error)
            prefs.host = pc.host
            prefs.port = pc.port
            prefs.fp = fp
            prefs.pcName = reply.body.optString("name", name)
            prefs.token = reply.body.getString("token")
            prefs.lastOk = 0
            prefs.lastTry = 0
            prefs.lastMsg = null
            SyncWorker.schedule(this@MainActivity)
            toast("Pareado com ${prefs.pcName}")
            refresh()
            val client = Health.client(this@MainActivity)
            if (client.permissionController.getGrantedPermissions().containsAll(Health.wanted(client))) send() else askPermissions()
        }
    }

    private fun toast(msg: String) {
        android.widget.Toast.makeText(this, msg, android.widget.Toast.LENGTH_LONG).show()
    }
}
