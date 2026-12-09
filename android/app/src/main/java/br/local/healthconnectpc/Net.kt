package br.local.healthconnectpc

import android.content.Context
import android.net.nsd.NsdManager
import android.net.nsd.NsdServiceInfo
import android.os.Build
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.net.Inet4Address
import java.net.InetAddress
import java.net.URL
import java.security.MessageDigest
import java.security.cert.CertificateException
import java.security.cert.X509Certificate
import java.util.zip.GZIPOutputStream
import javax.net.ssl.HostnameVerifier
import javax.net.ssl.HttpsURLConnection
import javax.net.ssl.SSLContext
import javax.net.ssl.X509TrustManager
import kotlin.coroutines.resume

class PinMismatch : CertificateException("O certificado do computador mudou. Pareie de novo.")

class Pin(private val expected: String?) : X509TrustManager {
    var seen: String? = null

    override fun checkClientTrusted(chain: Array<X509Certificate>, authType: String) = throw CertificateException()

    override fun checkServerTrusted(chain: Array<X509Certificate>, authType: String) {
        val fp = Net.sha256(chain[0].encoded)
        seen = fp
        if (expected != null && !expected.equals(fp, ignoreCase = true)) throw PinMismatch()
    }

    override fun getAcceptedIssuers() = arrayOf<X509Certificate>()
}

data class Pc(val name: String, val host: String, val port: Int, val fp: String?)

class Reply(val code: Int, val body: JSONObject) {
    val ok get() = code in 200..299
    val error get() = body.optString("error").ifEmpty { "Erro $code" }
}

object Net {
    const val SERVICE = "_healthconnect._tcp"

    fun sha256(b: ByteArray) = MessageDigest.getInstance("SHA-256").digest(b).joinToString("") { "%02X".format(it) }

    fun short(fp: String?) = fp?.take(16)?.chunked(4)?.joinToString(" ") ?: "—"

    fun gzip(text: String): ByteArray {
        val out = ByteArrayOutputStream()
        GZIPOutputStream(out).use { it.write(text.toByteArray()) }
        return out.toByteArray()
    }

    suspend fun call(host: String, port: Int, path: String, pin: Pin, body: ByteArray? = null,
                     token: String? = null, gzipped: Boolean = false): Reply = withContext(Dispatchers.IO) {
        val ctx = SSLContext.getInstance("TLS")
        ctx.init(null, arrayOf(pin), null)
        val literal = if (host.contains(':')) "[$host]" else host
        val c = URL("https", literal, port, path).openConnection() as HttpsURLConnection
        try {
            c.sslSocketFactory = ctx.socketFactory
            c.hostnameVerifier = HostnameVerifier { _, _ -> true }
            c.connectTimeout = 5000
            c.readTimeout = 60000
            token?.let { c.setRequestProperty("Authorization", "Bearer $it") }
            if (body != null) {
                c.requestMethod = "POST"
                c.doOutput = true
                c.setRequestProperty("Content-Type", "application/json")
                if (gzipped) c.setRequestProperty("Content-Encoding", "gzip")
                c.setFixedLengthStreamingMode(body.size)
                c.outputStream.use { it.write(body) }
            }
            val code = c.responseCode
            val text = (if (code < 400) c.inputStream else c.errorStream)?.bufferedReader()?.use { it.readText() } ?: "{}"
            Reply(code, runCatching { JSONObject(text) }.getOrDefault(JSONObject()))
        } finally {
            c.disconnect()
        }
    }

    private fun pickAddress(info: NsdServiceInfo): String? {
        val all: List<InetAddress> = if (Build.VERSION.SDK_INT >= 34) info.hostAddresses else listOfNotNull(@Suppress("DEPRECATION") info.host)
        val v4 = all.filterIsInstance<Inet4Address>()
        val lan = v4.filterNot { val b = it.address; (b[0].toInt() and 0xff) == 172 && (b[1].toInt() and 0xf0) == 16 }
        return (lan.firstOrNull() ?: v4.firstOrNull() ?: all.firstOrNull())?.hostAddress
    }

    @Suppress("DEPRECATION")
    private suspend fun resolve(nsd: NsdManager, info: NsdServiceInfo): Pc? = withTimeoutOrNull(4000) {
        suspendCancellableCoroutine { cont ->
            nsd.resolveService(info, object : NsdManager.ResolveListener {
                override fun onResolveFailed(s: NsdServiceInfo, code: Int) {
                    if (cont.isActive) cont.resume(null)
                }

                override fun onServiceResolved(s: NsdServiceInfo) {
                    val host = pickAddress(s)
                    val fp = s.attributes["fp"]?.let { String(it) }
                    if (cont.isActive) cont.resume(host?.let { Pc(s.serviceName, it, s.port, fp) })
                }
            })
        }
    }

    suspend fun discover(context: Context, millis: Long = 4000): List<Pc> {
        val nsd = context.getSystemService(Context.NSD_SERVICE) as NsdManager
        val found = mutableListOf<NsdServiceInfo>()
        val listener = object : NsdManager.DiscoveryListener {
            override fun onStartDiscoveryFailed(t: String, code: Int) {}
            override fun onStopDiscoveryFailed(t: String, code: Int) {}
            override fun onDiscoveryStarted(t: String) {}
            override fun onDiscoveryStopped(t: String) {}
            override fun onServiceLost(s: NsdServiceInfo) {}
            override fun onServiceFound(s: NsdServiceInfo) {
                synchronized(found) { if (found.none { it.serviceName == s.serviceName }) found += s }
            }
        }
        nsd.discoverServices(SERVICE, NsdManager.PROTOCOL_DNS_SD, listener)
        try {
            delay(millis)
        } finally {
            runCatching { nsd.stopServiceDiscovery(listener) }
        }
        val list = synchronized(found) { found.toList() }
        return list.mapNotNull { resolve(nsd, it) }
    }
}
