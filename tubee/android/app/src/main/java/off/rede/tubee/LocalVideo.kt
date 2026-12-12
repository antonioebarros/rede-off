package off.rede.tubee

import android.Manifest
import android.content.ContentUris
import android.content.Context
import android.net.Uri
import android.os.Build
import android.provider.MediaStore
import android.provider.OpenableColumns
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

internal data class LocalVideo(val uri: Uri, val title: String, val durationMs: Long = 0) {
    val id: String get() = "local:$uri"

    fun asQueueItem() = VideoItem(
        id = id,
        title = title,
        thumbId = null,
        subtitle = "",
        progress = 0f,
    )
}

internal fun videoLibraryPermissions(): Array<String> = when {
    Build.VERSION.SDK_INT >= 34 -> arrayOf(
        Manifest.permission.READ_MEDIA_VIDEO,
        Manifest.permission.READ_MEDIA_VISUAL_USER_SELECTED,
    )
    Build.VERSION.SDK_INT >= 33 -> arrayOf(Manifest.permission.READ_MEDIA_VIDEO)
    else -> arrayOf(Manifest.permission.READ_EXTERNAL_STORAGE)
}

internal suspend fun readLocalVideos(context: Context): List<LocalVideo> = withContext(Dispatchers.IO) {
    val videos = MediaStore.Video.Media.EXTERNAL_CONTENT_URI
    val columns = arrayOf(
        MediaStore.Video.Media._ID,
        MediaStore.Video.Media.DISPLAY_NAME,
        MediaStore.Video.Media.TITLE,
        MediaStore.Video.Media.DURATION,
    )
    val order = "${MediaStore.Video.Media.DISPLAY_NAME} COLLATE LOCALIZED ASC, ${MediaStore.Video.Media._ID} ASC"
    buildList {
        context.contentResolver.query(videos, columns, null, null, order)?.use { cursor ->
            while (cursor.moveToNext()) {
                val uri = ContentUris.withAppendedId(videos, cursor.getLong(0))
                val title = cursor.getString(1)?.takeIf { it.isNotBlank() } ?: cursor.getString(2)
                add(LocalVideo(uri, videoTitle(title), cursor.getLong(3)))
            }
        }
    }
}

internal suspend fun readPickedVideo(context: Context, uri: Uri): LocalVideo = withContext(Dispatchers.IO) {
    val title = context.contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
        ?.use { if (it.moveToFirst()) it.getString(0) else null }
    LocalVideo(uri, videoTitle(title))
}

private fun videoTitle(title: String?): String = title?.takeIf { it.isNotBlank() } ?: "Vídeo local"
