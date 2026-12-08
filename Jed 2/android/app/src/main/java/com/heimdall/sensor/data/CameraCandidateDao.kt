package com.heimdall.sensor.data

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import kotlinx.coroutines.flow.Flow

@Dao
interface CameraCandidateDao {

    @Query("SELECT * FROM camera_candidates ORDER BY score DESC, lastSeen DESC")
    fun observeAll(): Flow<List<CameraCandidateEntity>>

    @Query("SELECT * FROM camera_candidates WHERE id = :id LIMIT 1")
    suspend fun findById(id: String): CameraCandidateEntity?

    @Query("SELECT * FROM camera_candidates WHERE networkTag = :networkTag")
    suspend fun findByNetwork(networkTag: String): List<CameraCandidateEntity>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(row: CameraCandidateEntity)

    @Query("UPDATE camera_candidates SET dismissed = :dismissed WHERE id = :id")
    suspend fun setDismissed(id: String, dismissed: Boolean)

    @Query("UPDATE camera_candidates SET whitelisted = :whitelisted WHERE id = :id")
    suspend fun setWhitelisted(id: String, whitelisted: Boolean)

    @Query("SELECT COUNT(*) FROM camera_candidates WHERE score >= :minScore AND dismissed = 0")
    fun observeActiveCount(minScore: Int): Flow<Int>

    @Query("DELETE FROM camera_candidates")
    suspend fun clear()
}
