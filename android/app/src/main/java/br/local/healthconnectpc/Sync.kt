package br.local.healthconnectpc

import android.content.Context
import android.os.Build
import android.provider.Settings
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import java.io.IOException
import java.time.LocalDate
import java.time.ZoneId
import java.time.temporal.ChronoUnit

class SyncFailed(message: String) : Exception(message)

object Sync {
    private val lock = Mutex()

    fun deviceName(context: Context): String =
        Settings.Global.getString(context.contentResolver, "device_name") ?: "${Build.MANUFACTURER} ${Build.MODEL}"

    private fun window(prefs: Prefs, history: Boolean): Pair<java.time.Instant, java.time.Instant> {
        val zone = ZoneId.systemDefault()
        val today = LocalDate.now(zone)
        val days = if (prefs.lastOk == 0L) {
            if (history) 365L else 30L
        } else {
            val since = ChronoUnit.DAYS.between(java.time.Instant.ofEpochMilli(prefs.lastOk).atZone(zone).toLocalDate(), today)
            (since + 2).coerceIn(2, 30)
        }
        return today.minusDays(days).atStartOfDay(zone).toInstant() to today.plusDays(2).atStartOfDay(zone).toInstant()
    }

    suspend fun run(context: Context, background: Boolean): String = lock.withLock {
        val prefs = Prefs(context)
        prefs.lastTry = System.currentTimeMillis()
        try {
            val msg = send(context, prefs, background)
            prefs.lastOk = System.currentTimeMillis()
            prefs.lastMsg = msg
            msg
        } catch (e: Exception) {
            val msg = when (e) {
                is PinMismatch, is SyncFailed -> e.message!!
                is SecurityException -> if (background) "Envio automático bloqueado: abra o app para enviar" else "Sem permissão no Health Connect"
                is IOException -> "Computador fora do ar ou fora do Wi-Fi"
                else -> e.message ?: e.javaClass.simpleName
            }
            prefs.lastMsg = msg
            throw SyncFailed(msg)
        }
    }

    private suspend fun send(context: Context, prefs: Prefs, background: Boolean): String {
        val token = prefs.token ?: throw SyncFailed("Celular não pareado")
        val fp = prefs.fp ?: throw SyncFailed("Celular não pareado")
        if (!Health.available(context)) throw SyncFailed("Health Connect indisponível neste celular")
        val client = Health.client(context)
        val granted = client.permissionController.getGrantedPermissions()
        if (granted.none { it in Health.READ }) throw SyncFailed("Sem permissão no Health Connect")
        if (background && Health.BACKGROUND !in granted) throw SyncFailed("Envio automático bloqueado: abra o app para enviar")
        val (from, to) = window(prefs, Health.HISTORY in granted)
        val (payload, count) = Health.payload(client, granted, from, to)
        val body = Net.gzip(payload.toString())
        val reply = try {
            Net.call(prefs.host!!, prefs.port, "/ingest", Pin(fp), body, token, gzipped = true)
        } catch (e: IOException) {
            if (generateSequence<Throwable>(e) { it.cause }.any { it is PinMismatch }) throw PinMismatch()
            val pc = Net.discover(context).firstOrNull { it.fp.equals(fp, ignoreCase = true) } ?: throw e
            prefs.host = pc.host
            prefs.port = pc.port
            Net.call(pc.host, pc.port, "/ingest", Pin(fp), body, token, gzipped = true)
        }
        if (reply.code == 401) throw SyncFailed("O computador não reconhece este celular. Pareie de novo.")
        if (!reply.ok) throw SyncFailed(reply.error)
        return "$count registros enviados"
    }
}
