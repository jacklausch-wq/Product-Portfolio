package com.heimdall.sensor.net

import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.Header
import retrofit2.http.POST

interface IngestApi {

    /**
     * Upload a batch of captured signals. Auth is HTTP Basic (the user's Jed account):
     * the caller passes a pre-built "Basic <base64>" value. A 200 means the rows are
     * persisted and the client may delete them locally; 401 means bad credentials.
     */
    @POST("api/v1/ingest")
    suspend fun ingest(
        @Header("Authorization") authorization: String,
        @Body batch: IngestBatchDto,
    ): Response<IngestResultDto>
}
