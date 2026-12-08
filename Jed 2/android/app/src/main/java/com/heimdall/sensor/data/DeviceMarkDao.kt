package com.heimdall.sensor.data

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query
import kotlinx.coroutines.flow.Flow

@Dao
interface DeviceMarkDao {

    @Query("SELECT * FROM device_marks")
    fun observeAll(): Flow<List<DeviceMarkEntity>>

    @Query("SELECT * FROM device_marks")
    suspend fun getAll(): List<DeviceMarkEntity>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsert(mark: DeviceMarkEntity)

    @Query("DELETE FROM device_marks WHERE mac = :mac")
    suspend fun delete(mac: String)
}
