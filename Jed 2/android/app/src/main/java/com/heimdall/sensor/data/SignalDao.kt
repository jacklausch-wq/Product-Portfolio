package com.heimdall.sensor.data

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import kotlinx.coroutines.flow.Flow

@Dao
interface SignalDao {

    @Insert(onConflict = OnConflictStrategy.ABORT)
    suspend fun insert(signal: SignalEntity): Long

    @Insert(onConflict = OnConflictStrategy.ABORT)
    suspend fun insertAll(signals: List<SignalEntity>): List<Long>

    /** Oldest-first batch of rows still awaiting upload (synced = 0). Non-drone rows are
     *  deleted after a 200; DRONE rows are flagged synced = 1 and skipped here forever. */
    @Query("SELECT * FROM signals WHERE synced = 0 ORDER BY id ASC LIMIT :limit")
    suspend fun getUnsynced(limit: Int): List<SignalEntity>

    @Query("DELETE FROM signals WHERE id IN (:ids)")
    suspend fun deleteByIds(ids: List<Long>): Int

    /** Retain DRONE rows on device forever after upload: flag synced so they never re-upload. */
    @Query("UPDATE signals SET synced = 1 WHERE id IN (:ids)")
    suspend fun markSyncedByIds(ids: List<Long>): Int

    /** Count of rows still pending upload (excludes retained, already-synced drone history). */
    @Query("SELECT COUNT(*) FROM signals WHERE synced = 0")
    suspend fun countUnsynced(): Int

    @Query("SELECT COUNT(*) FROM signals")
    fun observeCount(): Flow<Int>

    @Query("SELECT COUNT(*) FROM signals WHERE signalType = :type")
    fun observeCountByType(type: String): Flow<Int>

    @Query("SELECT COUNT(*) FROM signals")
    suspend fun count(): Int

    @Query("DELETE FROM signals")
    suspend fun clear(): Int
}
