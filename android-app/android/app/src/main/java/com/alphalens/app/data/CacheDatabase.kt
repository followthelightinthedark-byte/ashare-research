package com.alphalens.app.data

import android.content.Context
import androidx.room.Dao
import androidx.room.Database
import androidx.room.Entity
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.PrimaryKey
import androidx.room.Query
import androidx.room.Room
import androidx.room.RoomDatabase

@Entity(tableName = "cache_entries")
data class CacheEntity(
    @PrimaryKey val key: String,
    val json: String,
    val updatedAt: Long,
)

@Dao
interface CacheDao {
    @Query("SELECT json FROM cache_entries WHERE `key` = :key LIMIT 1")
    suspend fun get(key: String): String?

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun put(entity: CacheEntity)

    @Query("DELETE FROM cache_entries")
    suspend fun clear()
}

@Entity(tableName = "local_prediction")
data class LocalPredictionEntity(
    @PrimaryKey val id: String,
    val code: String,
    val horizon: String,
    val signalDate: String,
    val score: Double,
    val predRet: Double,
    val predLow: Double,
    val predHigh: Double,
    val confidence: Double,
    val featuresJson: String,
    val status: String = "pending",
    val actualRet: Double? = null,
    val bias: Double? = null,
    val evaluatedAt: String? = null,
)

@Dao
interface LocalPredictionDao {
    @Query("SELECT * FROM local_prediction WHERE status = 'pending' ORDER BY signalDate ASC LIMIT 100")
    suspend fun pending(): List<LocalPredictionEntity>

    @Query("SELECT * FROM local_prediction WHERE code = :code ORDER BY signalDate DESC LIMIT 50")
    suspend fun forCode(code: String): List<LocalPredictionEntity>

    @Query("SELECT * FROM local_prediction WHERE status = 'evaluated' ORDER BY signalDate DESC LIMIT 300")
    suspend fun evaluated(): List<LocalPredictionEntity>

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun put(entity: LocalPredictionEntity)
}

@Entity(tableName = "online_model")
data class OnlineModelEntity(
    @PrimaryKey val id: String,
    val weightsJson: String,
    val nUpdates: Int,
    val updatedAt: String,
)

@Dao
interface OnlineModelDao {
    @Query("SELECT * FROM online_model WHERE id = :id LIMIT 1")
    suspend fun get(id: String): OnlineModelEntity?

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun put(entity: OnlineModelEntity)
}

@Database(
    entities = [CacheEntity::class, LocalPredictionEntity::class, OnlineModelEntity::class],
    version = 2,
    exportSchema = false,
)
abstract class CacheDatabase : RoomDatabase() {
    abstract fun cacheDao(): CacheDao
    abstract fun localPredictionDao(): LocalPredictionDao
    abstract fun onlineModelDao(): OnlineModelDao

    companion object {
        @Volatile
        private var INSTANCE: CacheDatabase? = null

        fun get(context: Context): CacheDatabase =
            INSTANCE ?: synchronized(this) {
                INSTANCE ?: Room.databaseBuilder(
                    context.applicationContext,
                    CacheDatabase::class.java,
                    "alphalens.db",
                ).fallbackToDestructiveMigration().build().also { INSTANCE = it }
            }
    }
}
