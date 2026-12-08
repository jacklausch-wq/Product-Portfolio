package com.heimdall.sensor.data

import android.content.Context
import androidx.room.Database
import androidx.room.Room
import androidx.room.RoomDatabase
import androidx.room.TypeConverters

@Database(
    entities = [SignalEntity::class, DeviceMarkEntity::class, CameraCandidateEntity::class],
    version = 5,   // v5: SignalEntity.heightM / heightAgl (ODID true height). v4: synced column.
    exportSchema = true,
)
@TypeConverters(Converters::class)
abstract class HeimdallDatabase : RoomDatabase() {

    abstract fun signalDao(): SignalDao

    abstract fun deviceMarkDao(): DeviceMarkDao

    abstract fun cameraCandidateDao(): CameraCandidateDao

    companion object {
        @Volatile
        private var INSTANCE: HeimdallDatabase? = null

        fun get(context: Context): HeimdallDatabase =
            INSTANCE ?: synchronized(this) {
                INSTANCE ?: Room.databaseBuilder(
                    context.applicationContext,
                    HeimdallDatabase::class.java,
                    "heimdall.db",
                )
                    .fallbackToDestructiveMigration()
                    .build()
                    .also { INSTANCE = it }
            }
    }
}
