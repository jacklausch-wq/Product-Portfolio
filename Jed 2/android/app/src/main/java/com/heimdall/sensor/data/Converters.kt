package com.heimdall.sensor.data

import androidx.room.TypeConverter
import com.squareup.moshi.Moshi
import com.squareup.moshi.Types
import com.squareup.moshi.kotlin.reflect.KotlinJsonAdapterFactory

/**
 * Room converter for the free-form `raw_payload` map. Serialized to a JSON string
 * on disk; deserialized back into a Map that the upload DTO reuses verbatim.
 */
class Converters {

    private val moshi: Moshi = Moshi.Builder()
        .add(KotlinJsonAdapterFactory())
        .build()

    private val mapType = Types.newParameterizedType(
        Map::class.java, String::class.java, Any::class.java,
    )
    private val adapter = moshi.adapter<Map<String, Any?>>(mapType)

    @TypeConverter
    fun mapToJson(map: Map<String, Any?>?): String? =
        map?.let { adapter.toJson(it) }

    @TypeConverter
    fun jsonToMap(json: String?): Map<String, Any?>? =
        json?.let { runCatching { adapter.fromJson(it) }.getOrNull() }
}
