package com.heimdall.sensor.data

import android.content.Context
import kotlinx.coroutines.flow.Flow

/** Single write/read gateway to the local Room buffer used by scanners, the worker and UI. */
class SignalRepository(
    private val dao: SignalDao,
    private val marks: DeviceMarkDao,
    private val cameras: CameraCandidateDao,
) {

    suspend fun insert(entity: SignalEntity): Long = dao.insert(entity)

    suspend fun getUnsynced(limit: Int): List<SignalEntity> = dao.getUnsynced(limit)

    suspend fun deleteByIds(ids: List<Long>): Int = dao.deleteByIds(ids)

    /** Flag DRONE rows synced so they persist locally forever and are never re-uploaded. */
    suspend fun markSyncedByIds(ids: List<Long>): Int = dao.markSyncedByIds(ids)

    suspend fun count(): Int = dao.count()

    suspend fun countUnsynced(): Int = dao.countUnsynced()

    suspend fun clear(): Int = dao.clear()

    fun observeCount(): Flow<Int> = dao.observeCount()

    fun observeCountByType(type: String): Flow<Int> = dao.observeCountByType(type)

    // ---- Device marks (MINE / FLAGGED) ----
    fun observeMarks(): Flow<List<DeviceMarkEntity>> = marks.observeAll()

    suspend fun marksSnapshot(): List<DeviceMarkEntity> = marks.getAll()

    suspend fun setMark(mac: String, mark: String) = marks.upsert(DeviceMarkEntity(mac, mark))

    suspend fun clearMark(mac: String) = marks.delete(mac)

    // ---- Camera candidates (ON-DEVICE ONLY — never uploaded) ----
    fun observeCameraCandidates(): Flow<List<CameraCandidateEntity>> = cameras.observeAll()

    fun observeCameraCount(minScore: Int): Flow<Int> = cameras.observeActiveCount(minScore)

    suspend fun findCameraById(id: String): CameraCandidateEntity? = cameras.findById(id)

    suspend fun findCamerasByNetwork(networkTag: String): List<CameraCandidateEntity> =
        cameras.findByNetwork(networkTag)

    suspend fun upsertCameraCandidate(row: CameraCandidateEntity) = cameras.upsert(row)

    suspend fun dismissCamera(id: String, dismissed: Boolean = true) =
        cameras.setDismissed(id, dismissed)

    suspend fun whitelistCamera(id: String, whitelisted: Boolean = true) =
        cameras.setWhitelisted(id, whitelisted)

    companion object {
        fun from(context: Context): SignalRepository {
            val db = HeimdallDatabase.get(context)
            return SignalRepository(db.signalDao(), db.deviceMarkDao(), db.cameraCandidateDao())
        }
    }
}
