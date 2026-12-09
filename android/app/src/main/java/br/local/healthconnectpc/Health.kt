package br.local.healthconnectpc

import android.content.Context
import androidx.health.connect.client.HealthConnectClient
import androidx.health.connect.client.HealthConnectFeatures
import androidx.health.connect.client.permission.HealthPermission
import androidx.health.connect.client.records.ActiveCaloriesBurnedRecord
import androidx.health.connect.client.records.DistanceRecord
import androidx.health.connect.client.records.ExerciseSessionRecord
import androidx.health.connect.client.records.HeartRateRecord
import androidx.health.connect.client.records.OxygenSaturationRecord
import androidx.health.connect.client.records.Record
import androidx.health.connect.client.records.RestingHeartRateRecord
import androidx.health.connect.client.records.SleepSessionRecord
import androidx.health.connect.client.records.StepsRecord
import androidx.health.connect.client.request.ReadRecordsRequest
import androidx.health.connect.client.time.TimeRangeFilter
import org.json.JSONArray
import org.json.JSONObject
import java.time.Instant
import kotlin.reflect.KClass

object Health {
    val TYPES: List<KClass<out Record>> = listOf(
        StepsRecord::class, HeartRateRecord::class, RestingHeartRateRecord::class, OxygenSaturationRecord::class,
        SleepSessionRecord::class, DistanceRecord::class, ActiveCaloriesBurnedRecord::class, ExerciseSessionRecord::class,
    )
    val READ = TYPES.map { HealthPermission.getReadPermission(it) }.toSet()
    const val BACKGROUND = HealthPermission.PERMISSION_READ_HEALTH_DATA_IN_BACKGROUND
    const val HISTORY = HealthPermission.PERMISSION_READ_HEALTH_DATA_HISTORY

    fun available(context: Context) = HealthConnectClient.getSdkStatus(context) == HealthConnectClient.SDK_AVAILABLE

    fun client(context: Context) = HealthConnectClient.getOrCreate(context)

    fun supports(client: HealthConnectClient, feature: Int) =
        client.features.getFeatureStatus(feature) == HealthConnectFeatures.FEATURE_STATUS_AVAILABLE

    fun backgroundSupported(client: HealthConnectClient) = supports(client, HealthConnectFeatures.FEATURE_READ_HEALTH_DATA_IN_BACKGROUND)

    fun historySupported(client: HealthConnectClient) = supports(client, HealthConnectFeatures.FEATURE_READ_HEALTH_DATA_HISTORY)

    fun wanted(client: HealthConnectClient): Set<String> = buildSet {
        addAll(READ)
        if (backgroundSupported(client)) add(BACKGROUND)
        if (historySupported(client)) add(HISTORY)
    }

    private suspend fun <T : Record> all(client: HealthConnectClient, type: KClass<T>, range: TimeRangeFilter): List<T> {
        val out = mutableListOf<T>()
        var token: String? = null
        do {
            val resp = client.readRecords(ReadRecordsRequest(type, range, pageSize = 5000, pageToken = token))
            out += resp.records
            token = resp.pageToken
        } while (token != null)
        return out
    }

    private fun row(vararg v: Any?) = JSONArray().apply { v.forEach { put(it ?: JSONObject.NULL) } }

    private fun ms(i: Instant) = i.toEpochMilli()

    private fun pkg(r: Record) = r.metadata.dataOrigin.packageName

    suspend fun payload(client: HealthConnectClient, granted: Set<String>, from: Instant, to: Instant): Pair<JSONObject, Int> {
        val range = TimeRangeFilter.between(from, to)
        val rec = JSONObject()
        var count = 0
        fun has(t: KClass<out Record>) = HealthPermission.getReadPermission(t) in granted
        fun put(key: String, rows: List<JSONArray>) {
            rec.put(key, JSONArray(rows))
            count += rows.size
        }

        if (has(StepsRecord::class)) put("steps", all(client, StepsRecord::class, range).map {
            row(ms(it.startTime), ms(it.endTime), it.count, pkg(it))
        })
        if (has(HeartRateRecord::class)) put("heart_rate", all(client, HeartRateRecord::class, range).flatMap { r ->
            r.samples.map { row(ms(it.time), it.beatsPerMinute, pkg(r)) }
        })
        if (has(RestingHeartRateRecord::class)) put("resting_hr", all(client, RestingHeartRateRecord::class, range).map {
            row(ms(it.time), it.beatsPerMinute, pkg(it))
        })
        if (has(OxygenSaturationRecord::class)) put("spo2", all(client, OxygenSaturationRecord::class, range).map {
            row(ms(it.time), it.percentage.value, pkg(it))
        })
        if (has(SleepSessionRecord::class)) put("sleep", all(client, SleepSessionRecord::class, range).map { r ->
            val stages = JSONArray(r.stages.map { row(ms(it.startTime), ms(it.endTime), it.stage) })
            row(ms(r.startTime), ms(r.endTime), stages, pkg(r))
        })
        if (has(DistanceRecord::class)) put("distance", all(client, DistanceRecord::class, range).map {
            row(ms(it.startTime), ms(it.endTime), it.distance.inMeters, pkg(it))
        })
        if (has(ActiveCaloriesBurnedRecord::class)) put("calories", all(client, ActiveCaloriesBurnedRecord::class, range).map {
            row(ms(it.startTime), ms(it.endTime), it.energy.inKilocalories, pkg(it))
        })
        if (has(ExerciseSessionRecord::class)) put("exercise", all(client, ExerciseSessionRecord::class, range).map {
            row(ms(it.startTime), ms(it.endTime), it.exerciseType, it.title, pkg(it))
        })
        return JSONObject().put("from", ms(from)).put("to", ms(to)).put("records", rec) to count
    }
}
