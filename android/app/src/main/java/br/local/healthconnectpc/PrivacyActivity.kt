package br.local.healthconnectpc

import android.app.Activity
import android.os.Bundle
import android.widget.ScrollView
import android.widget.TextView

class PrivacyActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val pad = (24 * resources.displayMetrics.density).toInt()
        val text = TextView(this).apply {
            textSize = 16f
            setPadding(pad, pad * 2, pad, pad)
            text = """
                Health Connect PC lê passos, frequência cardíaca, oxigenação, sono, distância, calorias e exercícios do Health Connect.

                Os dados vão somente para o computador pareado, pela rede Wi-Fi local, com conexão criptografada e certificado fixado no pareamento.

                Nada é enviado para a internet nem para terceiros. Desparear ou desinstalar o app interrompe o envio.
            """.trimIndent()
        }
        setContentView(ScrollView(this).apply { addView(text) })
    }
}
