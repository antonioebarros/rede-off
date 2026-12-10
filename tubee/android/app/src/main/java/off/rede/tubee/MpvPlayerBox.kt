package off.rede.tubee

import android.content.Context
import android.os.Handler
import android.os.Looper
import android.view.SurfaceHolder
import android.view.SurfaceView
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.viewinterop.AndroidView
import dev.jdtech.mpv.MPVLib

data class MpvTrack(val id: Int, val type: String, val label: String)

class MpvController(context: Context) {
    private val mainHandler = Handler(Looper.getMainLooper())
    private var initialized = false
    private var surfaceReady = false
    private var pendingUrl: String? = null
    private var pendingStartPos: Double = 0.0
    private var pendingSubs: List<Pair<String, String>> = emptyList()
    private var pendingCookieHeader: String = ""

    var timePos by mutableDoubleStateOf(0.0)
        private set
    var duration by mutableDoubleStateOf(0.0)
        private set
    var paused by mutableStateOf(false)
        private set
    var audioTracks by mutableStateOf<List<MpvTrack>>(emptyList())
        private set
    var subTracks by mutableStateOf<List<MpvTrack>>(emptyList())
        private set
    var currentAudioId by mutableIntStateOf(-1)
        private set
    var currentSubId by mutableIntStateOf(-1)
        private set

    var onEof: (() -> Unit)? = null

    private val observer = object : MPVLib.EventObserver {
        override fun eventProperty(property: String) {}

        override fun eventProperty(property: String, value: Long) {
            mainHandler.post {
                when (property) {
                    "aid" -> currentAudioId = value.toInt()
                    "sid" -> currentSubId = value.toInt()
                    "track-list/count" -> refreshTracks()
                }
            }
        }

        override fun eventProperty(property: String, value: Double) {
            mainHandler.post {
                when (property) {
                    "time-pos" -> timePos = value
                    "duration" -> duration = value
                }
            }
        }

        override fun eventProperty(property: String, value: Boolean) {
            mainHandler.post {
                when (property) {
                    "pause" -> paused = value
                    "eof-reached" -> if (value) onEof?.invoke()
                }
            }
        }

        override fun eventProperty(property: String, value: String) {}

        override fun event(eventId: Int) {
            if (eventId == MPVLib.MPV_EVENT_FILE_LOADED) {
                mainHandler.post {
                    pendingSubs.forEach { (url, label) ->
                        MPVLib.command(arrayOf("sub-add", url, "auto", label))
                    }
                    pendingSubs = emptyList()
                    refreshTracks()
                }
            }
        }
    }

    init {
        MPVLib.create(context.applicationContext)
        MPVLib.setOptionString("vo", "gpu")
        MPVLib.setOptionString("gpu-context", "android")
        MPVLib.setOptionString("opengl-es", "yes")
        MPVLib.setOptionString("hwdec", "mediacodec-copy")
        MPVLib.setOptionString("ao", "audiotrack,opensles")
        MPVLib.setOptionString("keep-open", "yes")
        MPVLib.setOptionString("ytdl", "no")
        MPVLib.init()
        initialized = true

        MPVLib.addObserver(observer)
        MPVLib.observeProperty("time-pos", MPVLib.MPV_FORMAT_DOUBLE)
        MPVLib.observeProperty("duration", MPVLib.MPV_FORMAT_DOUBLE)
        MPVLib.observeProperty("pause", MPVLib.MPV_FORMAT_FLAG)
        MPVLib.observeProperty("eof-reached", MPVLib.MPV_FORMAT_FLAG)
        MPVLib.observeProperty("track-list/count", MPVLib.MPV_FORMAT_INT64)
        MPVLib.observeProperty("aid", MPVLib.MPV_FORMAT_INT64)
        MPVLib.observeProperty("sid", MPVLib.MPV_FORMAT_INT64)
    }

    fun attachHolder(holder: SurfaceHolder) {
        holder.addCallback(object : SurfaceHolder.Callback {
            override fun surfaceCreated(h: SurfaceHolder) {
                if (!initialized) return
                surfaceReady = true
                MPVLib.attachSurface(h.surface)
                MPVLib.setOptionString("force-window", "yes")
                MPVLib.setPropertyString("vo", "gpu")
                pendingUrl?.let { url ->
                    pendingUrl = null
                    loadInternal(url, pendingStartPos, pendingSubs, pendingCookieHeader)
                }
            }

            override fun surfaceChanged(h: SurfaceHolder, format: Int, width: Int, height: Int) {
                if (initialized) {
                    MPVLib.setPropertyString("android-surface-size", "${width}x${height}")
                }
            }

            override fun surfaceDestroyed(h: SurfaceHolder) {
                surfaceReady = false
                if (initialized) {
                    MPVLib.setPropertyString("vo", "null")
                    MPVLib.detachSurface()
                }
            }
        })
    }

    fun play(url: String, startPos: Double, subs: List<Pair<String, String>>, cookieHeader: String) {
        if (!initialized) return
        pendingStartPos = startPos
        pendingSubs = subs
        pendingCookieHeader = cookieHeader
        if (!surfaceReady) {
            pendingUrl = url
            return
        }
        pendingUrl = null
        loadInternal(url, startPos, subs, cookieHeader)
    }

    private fun loadInternal(url: String, startPos: Double, subs: List<Pair<String, String>>, cookieHeader: String) {
        timePos = 0.0
        duration = 0.0
        pendingSubs = subs
        val headers = if (cookieHeader.isEmpty()) "" else "Cookie: $cookieHeader"
        MPVLib.setPropertyString("http-header-fields", headers)
        MPVLib.setPropertyString("vo", "gpu")
        MPVLib.setPropertyBoolean("pause", false)
        MPVLib.setPropertyString("start", if (startPos > 1.0) startPos.toString() else "0")
        MPVLib.command(arrayOf("loadfile", url, "replace"))
    }

    fun togglePause() {
        if (initialized) MPVLib.setPropertyBoolean("pause", !paused)
    }

    fun setPlaybackPaused(pause: Boolean) {
        if (initialized) MPVLib.setPropertyBoolean("pause", pause)
    }

    fun seekRelative(seconds: Double) {
        if (initialized) MPVLib.command(arrayOf("seek", seconds.toString(), "relative"))
    }

    fun seekAbsolute(seconds: Double) {
        if (initialized) MPVLib.command(arrayOf("seek", seconds.coerceAtLeast(0.0).toString(), "absolute"))
    }

    fun setSpeed(speed: Double) {
        if (initialized) MPVLib.setPropertyDouble("speed", speed)
    }

    fun setAudioTrack(id: Int) {
        if (initialized) MPVLib.setPropertyInt("aid", id)
    }

    fun setSubTrack(id: Int) {
        if (!initialized) return
        if (id < 0) MPVLib.setPropertyString("sid", "no")
        else MPVLib.setPropertyInt("sid", id)
    }

    fun stop() {
        pendingUrl = null
        pendingSubs = emptyList()
        pendingCookieHeader = ""
        if (initialized) {
            MPVLib.command(arrayOf("stop"))
            MPVLib.setPropertyString("http-header-fields", "")
        }
    }

    fun destroy() {
        if (!initialized) return
        initialized = false
        MPVLib.removeObserver(observer)
        MPVLib.destroy()
    }

    private fun refreshTracks() {
        if (!initialized) return
        val count = MPVLib.getPropertyInt("track-list/count") ?: 0
        val audios = mutableListOf<MpvTrack>()
        val subs = mutableListOf<MpvTrack>()
        for (i in 0 until count) {
            val type = MPVLib.getPropertyString("track-list/$i/type") ?: continue
            val id = MPVLib.getPropertyInt("track-list/$i/id") ?: continue
            val lang = MPVLib.getPropertyString("track-list/$i/lang").orEmpty()
            val title = MPVLib.getPropertyString("track-list/$i/title").orEmpty()
            val label = listOf(title, lang).filter { it.isNotEmpty() }.joinToString(" • ").ifEmpty { "Faixa $id" }
            when (type) {
                "audio" -> audios.add(MpvTrack(id, type, label))
                "sub" -> subs.add(MpvTrack(id, type, label))
            }
        }
        audioTracks = audios
        subTracks = subs
    }
}

@Composable
fun MpvVideoSurface(controller: MpvController, modifier: Modifier = Modifier) {
    AndroidView(
        factory = { ctx ->
            SurfaceView(ctx).apply {
                controller.attachHolder(holder)
            }
        },
        modifier = modifier,
    )
}
