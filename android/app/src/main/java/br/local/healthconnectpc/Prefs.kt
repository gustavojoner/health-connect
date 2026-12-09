package br.local.healthconnectpc

import android.content.Context

class Prefs(context: Context) {
    private val sp = context.getSharedPreferences("hc", Context.MODE_PRIVATE)

    var host: String?
        get() = sp.getString("host", null)
        set(v) = sp.edit().putString("host", v).apply()
    var port: Int
        get() = sp.getInt("port", 8766)
        set(v) = sp.edit().putInt("port", v).apply()
    var token: String?
        get() = sp.getString("token", null)
        set(v) = sp.edit().putString("token", v).apply()
    var fp: String?
        get() = sp.getString("fp", null)
        set(v) = sp.edit().putString("fp", v).apply()
    var pcName: String?
        get() = sp.getString("pc", null)
        set(v) = sp.edit().putString("pc", v).apply()
    var lastOk: Long
        get() = sp.getLong("last_ok", 0)
        set(v) = sp.edit().putLong("last_ok", v).apply()
    var lastTry: Long
        get() = sp.getLong("last_try", 0)
        set(v) = sp.edit().putLong("last_try", v).apply()
    var lastMsg: String?
        get() = sp.getString("last_msg", null)
        set(v) = sp.edit().putString("last_msg", v).apply()

    val paired get() = token != null && host != null && fp != null

    fun unpair() = sp.edit().clear().apply()
}
