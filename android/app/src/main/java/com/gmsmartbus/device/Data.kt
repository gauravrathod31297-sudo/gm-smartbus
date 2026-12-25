package com.gmsmartbus.device
import androidx.room.*
import androidx.room.migration.Migration
import androidx.sqlite.db.SupportSQLiteDatabase
import kotlinx.coroutines.flow.Flow
@Entity data class CachedStop(@PrimaryKey val id:String,val routeVersion:String,val direction:String,val sequence:Int,val name:String,val nameHi:String?,val nameMr:String?,val nameGu:String?,val latitude:Double,val longitude:Double,val audioJson:String?=null)
@Entity data class GpsEvent(@PrimaryKey val id:String,val tripId:String,val sequence:Long,val latitude:Double,val longitude:Double,val accuracy:Float,val speed:Float,val recordedAt:Long,val uploaded:Boolean=false)
@Entity data class ActiveTrip(@PrimaryKey val id:String,val routeVersion:String,val direction:String,val startedAt:Long,val endedAt:Long?=null,val currentStop:Int=0,@ColumnInfo(defaultValue="0") val announcedStop:Int=0,val routeId:String?=null,@ColumnInfo(defaultValue="0") val startSynced:Boolean=false,val syncedEndedAt:Long?=null)
@Entity data class AnnouncementAttempt(@PrimaryKey val id:String,val tripId:String,val stopId:String,val languages:String,val etaSeconds:Double?,val occurredAt:Long,val status:String,val uploaded:Boolean=false)
@Dao interface Store {
 @Query("SELECT * FROM CachedStop WHERE routeVersion=:v AND direction=:d ORDER BY sequence") fun stops(v:String,d:String):Flow<List<CachedStop>>
 @Query("DELETE FROM CachedStop WHERE routeVersion=:v") suspend fun clearStops(v:String)
 @Insert(onConflict=OnConflictStrategy.REPLACE) suspend fun cache(rows:List<CachedStop>)
 @Transaction suspend fun replaceStops(v:String,rows:List<CachedStop>){clearStops(v);cache(rows)}
 @Insert suspend fun gps(e:GpsEvent)
 @Query("SELECT * FROM GpsEvent WHERE uploaded=0 ORDER BY sequence LIMIT 100") suspend fun pending():List<GpsEvent>
 @Query("SELECT COUNT(*) FROM GpsEvent WHERE uploaded=0") fun pendingCount():Flow<Int>
 @Query("SELECT COALESCE(MAX(sequence),0) FROM GpsEvent") suspend fun maxSeq():Long
 @Query("UPDATE GpsEvent SET uploaded=1 WHERE id IN (:ids)") suspend fun markUploaded(ids:List<String>)
 @Query("SELECT * FROM GpsEvent ORDER BY recordedAt DESC LIMIT 1") fun latestGps():Flow<GpsEvent?>
 @Insert(onConflict=OnConflictStrategy.REPLACE) suspend fun trip(t:ActiveTrip)
 @Query("SELECT * FROM ActiveTrip WHERE endedAt IS NULL LIMIT 1") suspend fun activeOnce():ActiveTrip?
 @Query("SELECT * FROM ActiveTrip WHERE id=:id LIMIT 1") suspend fun tripById(id:String):ActiveTrip?
 @Query("SELECT * FROM ActiveTrip WHERE routeId IS NOT NULL AND (startSynced=0 OR (endedAt IS NOT NULL AND syncedEndedAt IS NULL)) ORDER BY startedAt") suspend fun pendingTrips():List<ActiveTrip>
 @Query("UPDATE ActiveTrip SET startSynced=1,syncedEndedAt=:endedAt WHERE id=:id") suspend fun tripSynced(id:String,endedAt:Long?)
 @Query("SELECT * FROM ActiveTrip WHERE endedAt IS NULL LIMIT 1") fun active():Flow<ActiveTrip?>
 @Query("SELECT * FROM CachedStop WHERE routeVersion=:v AND direction=:d ORDER BY sequence") suspend fun stopsOnce(v:String,d:String):List<CachedStop>
 @Query("UPDATE CachedStop SET audioJson=:audio WHERE id=:id AND routeVersion=:version") suspend fun updateStopAudio(id:String,version:String,audio:String?)
 @Query("SELECT * FROM CachedStop ORDER BY routeVersion,sequence LIMIT 1") suspend fun sampleStopOnce():CachedStop?
 @Query("UPDATE ActiveTrip SET currentStop=:sequence WHERE id=:tripId AND currentStop<:sequence AND endedAt IS NULL") suspend fun reachStop(tripId:String,sequence:Int)
 @Query("UPDATE ActiveTrip SET routeVersion=:version,routeId=:routeId,direction=:direction,currentStop=:completed,announcedStop=:completed WHERE id=:tripId AND direction='auto' AND endedAt IS NULL") suspend fun resolveAutoTrip(tripId:String,routeId:String,version:String,direction:String,completed:Int):Int
 @Query("SELECT * FROM GpsEvent WHERE tripId=:tripId ORDER BY recordedAt DESC LIMIT 1") suspend fun lastGpsForTrip(tripId:String):GpsEvent?
 @Query("UPDATE ActiveTrip SET announcedStop=:sequence WHERE id=:tripId AND announcedStop<:sequence AND currentStop<:sequence AND endedAt IS NULL") suspend fun claimAnnouncement(tripId:String,sequence:Int):Int
 @Query("UPDATE ActiveTrip SET announcedStop=:sequence WHERE id=:tripId AND announcedStop<:sequence AND currentStop=:sequence AND endedAt IS NULL") suspend fun claimReachedAnnouncement(tripId:String,sequence:Int):Int
 @Insert(onConflict=OnConflictStrategy.IGNORE) suspend fun announcementAttempt(event:AnnouncementAttempt)
 @Query("SELECT * FROM AnnouncementAttempt WHERE tripId=:tripId ORDER BY occurredAt DESC") suspend fun announcementsForTrip(tripId:String):List<AnnouncementAttempt>
 @Query("UPDATE AnnouncementAttempt SET status=:status,uploaded=0 WHERE id=:id") suspend fun announcementStatus(id:String,status:String)
 @Query("SELECT * FROM AnnouncementAttempt WHERE uploaded=0 ORDER BY occurredAt LIMIT 100") suspend fun pendingAnnouncements():List<AnnouncementAttempt>
 @Query("UPDATE AnnouncementAttempt SET uploaded=1 WHERE id=:id") suspend fun markAnnouncementUploaded(id:String)
}
@Database(entities=[CachedStop::class,GpsEvent::class,ActiveTrip::class,AnnouncementAttempt::class],version=6,exportSchema=true) abstract class AppDb:RoomDatabase(){abstract fun store():Store}
private val MIGRATION_1_2=object:Migration(1,2){override fun migrate(db:SupportSQLiteDatabase){db.execSQL("ALTER TABLE ActiveTrip ADD COLUMN announcedStop INTEGER NOT NULL DEFAULT 0")}}
private val MIGRATION_2_3=object:Migration(2,3){override fun migrate(db:SupportSQLiteDatabase){
 db.execSQL("ALTER TABLE ActiveTrip ADD COLUMN routeId TEXT")
 db.execSQL("ALTER TABLE ActiveTrip ADD COLUMN startSynced INTEGER NOT NULL DEFAULT 0")
 db.execSQL("ALTER TABLE ActiveTrip ADD COLUMN syncedEndedAt INTEGER")
}}
private val MIGRATION_3_4=object:Migration(3,4){override fun migrate(db:SupportSQLiteDatabase){db.execSQL("ALTER TABLE CachedStop ADD COLUMN nameMr TEXT")}}
private val MIGRATION_4_5=object:Migration(4,5){override fun migrate(db:SupportSQLiteDatabase){db.execSQL("CREATE TABLE IF NOT EXISTS `AnnouncementAttempt` (`id` TEXT NOT NULL, `tripId` TEXT NOT NULL, `stopId` TEXT NOT NULL, `languages` TEXT NOT NULL, `etaSeconds` REAL, `occurredAt` INTEGER NOT NULL, `status` TEXT NOT NULL, `uploaded` INTEGER NOT NULL, PRIMARY KEY(`id`))")}}
private val MIGRATION_5_6=object:Migration(5,6){override fun migrate(db:SupportSQLiteDatabase){db.execSQL("ALTER TABLE CachedStop ADD COLUMN audioJson TEXT")}}
class SmartBusApp:android.app.Application(){lateinit var db:AppDb;override fun onCreate(){super.onCreate();db=Room.databaseBuilder(this,AppDb::class.java,"smartbus-offline.db").addMigrations(MIGRATION_1_2,MIGRATION_2_3,MIGRATION_3_4,MIGRATION_4_5,MIGRATION_5_6).build();if(CredentialStore(this).load()!=null)AnnouncementControls.schedule(this)}}
