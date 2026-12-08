package com.heimdall.sensor.net

import com.heimdall.sensor.BuildConfig
import com.squareup.moshi.Moshi
import com.squareup.moshi.Types
import com.squareup.moshi.kotlin.reflect.KotlinJsonAdapterFactory
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import retrofit2.converter.moshi.MoshiConverterFactory
import java.util.concurrent.TimeUnit

/**
 * Builds a Retrofit [IngestApi] against a runtime-supplied base URL. A fresh client is
 * cheap and lets the Settings screen re-point the backend without an app restart.
 */
object ApiClientFactory {

    private val moshi: Moshi = Moshi.Builder()
        // Codegen adapters (@JsonClass) are found automatically; the reflect factory is a
        // fallback for the free-form Map<String, Any?> raw_payload values.
        .add(KotlinJsonAdapterFactory())
        .build()

    /** Exposed so callers can serialize `raw_payload` maps if needed. */
    val anyMapAdapter = moshi.adapter<Map<String, Any?>>(
        Types.newParameterizedType(Map::class.java, String::class.java, Any::class.java),
    )

    fun create(baseUrl: String): IngestApi {
        val logging = HttpLoggingInterceptor().apply {
            level = if (BuildConfig.DEBUG) HttpLoggingInterceptor.Level.BASIC
            else HttpLoggingInterceptor.Level.NONE
        }
        val client = OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(30, TimeUnit.SECONDS)
            .writeTimeout(30, TimeUnit.SECONDS)
            // Never follow a redirect: over cleartext LAN a 30x could otherwise carry the
            // Authorization header (credentials) + the location batch to an attacker host.
            .followRedirects(false)
            .followSslRedirects(false)
            .addInterceptor(logging)
            .build()

        return Retrofit.Builder()
            .baseUrl(baseUrl)
            .client(client)
            .addConverterFactory(MoshiConverterFactory.create(moshi))
            .build()
            .create(IngestApi::class.java)
    }
}
