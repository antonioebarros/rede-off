package off.rede.pirata

import android.Manifest
import android.content.ContentUris
import android.content.Context
import android.net.Uri
import android.os.Build
import android.provider.MediaStore
import android.provider.OpenableColumns
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

internal fun audioLibraryPermission(): String =
    if (Build.VERSION.SDK_INT >= 33) Manifest.permission.READ_MEDIA_AUDIO
    else Manifest.permission.READ_EXTERNAL_STORAGE

internal suspend fun readLocalAudio(context: Context): List<TrackItem> = withContext(Dispatchers.IO) {
    val audio = MediaStore.Audio.Media.EXTERNAL_CONTENT_URI
    val columns = arrayOf(
        MediaStore.Audio.Media._ID,
        MediaStore.Audio.Media.DISPLAY_NAME,
        MediaStore.Audio.Media.TITLE,
        MediaStore.Audio.Media.ARTIST,
        MediaStore.Audio.Media.ALBUM,
    )
    val order = "${MediaStore.Audio.Media.TITLE} COLLATE LOCALIZED ASC, ${MediaStore.Audio.Media._ID} ASC"
    buildList {
        context.contentResolver.query(audio, columns, null, null, order)?.use { cursor ->
            while (cursor.moveToNext()) {
                val uri = ContentUris.withAppendedId(audio, cursor.getLong(0))
                val title = cursor.getString(2).knownMetadata() ?: cursor.getString(1).knownMetadata()
                add(localTrack(uri, title, cursor.getString(3).knownMetadata(), cursor.getString(4).knownMetadata()))
            }
        }
    }
}

internal suspend fun readPickedAudio(context: Context, uri: Uri): TrackItem = withContext(Dispatchers.IO) {
    val title = context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
        ?.use { if (it.moveToFirst()) it.getString(0) else null }
    localTrack(uri, title)
}

private fun String?.knownMetadata(): String? = this?.takeIf { it.isNotBlank() && it != MediaStore.UNKNOWN_STRING }

private fun localTrack(uri: Uri, title: String?, artist: String? = null, album: String? = null) = TrackItem(
    id = "local:$uri",
    title = title?.takeIf { it.isNotBlank() } ?: "Áudio local",
    ext = "",
    albumId = "",
    album = album ?: "Locais",
    hasCover = false,
    artistId = "",
    artist = artist ?: "Artista desconhecido",
    localUri = uri,
)
