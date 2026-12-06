package off.rede.tubee

import android.content.Context
import android.net.Uri
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.Cookie
import okhttp3.CookieJar
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.util.concurrent.TimeUnit

data class CategoryItem(val id: String, val name: String, val total: Int, val thumbId: String?)
data class VideoItem(
    val id: String,
    val title: String,
    val thumbId: String?,
    val subtitle: String,
    val progress: Float,
)
data class SubtitleItem(val path: String, val label: String, val lang: String)
data class VideoDetail(
    val id: String,
    val title: String,
    val filePath: String,
    val subtitles: List<SubtitleItem>,
    val startPos: Double,
    val prevId: String?,
    val nextId: String?,
    val queue: List<VideoItem>,
)
data class HomeData(
    val continueItems: List<VideoItem>,
    val categories: List<CategoryItem>,
    val videos: List<VideoItem>,
    val vaultConfigured: Boolean,
    val vaultOpen: Boolean,
)
data class CategoryData(val name: String, val categories: List<CategoryItem>, val videos: List<VideoItem>)

object TubeeHttp {
    private val cookieStore = HashMap<String, List<Cookie>>()

    val client: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(6, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS)
        .cookieJar(object : CookieJar {
            override fun saveFromResponse(url: HttpUrl, cookies: List<Cookie>) {
                val cur = cookieStore[url.host]?.toMutableList() ?: mutableListOf()
                for (c in cookies) {
                    cur.removeAll { it.name == c.name }
                    if (c.value.isNotEmpty()) cur.add(c)
                }
                cookieStore[url.host] = cur
            }

            override fun loadForRequest(url: HttpUrl): List<Cookie> {
                val now = System.currentTimeMillis()
                return cookieStore[url.host]?.filter { it.expiresAt >= now } ?: emptyList()
            }
        })
        .build()

    fun cookieHeaderFor(urlString: String): String {
        val url = urlString.toHttpUrlOrNull() ?: return ""
        val now = System.currentTimeMillis()
        val list = cookieStore[url.host]?.filter { it.expiresAt >= now }.orEmpty()
        return list.joinToString("; ") { "${it.name}=${it.value}" }
    }

    fun clearCookies() {
        cookieStore.clear()
    }
}

class TubeeApi(context: Context) {
    private val prefs = context.getSharedPreferences("tubee_prefs", Context.MODE_PRIVATE)

    var baseUrl: String
        get() = prefs.getString("base_url", "http://tubee.lab") ?: "http://tubee.lab"
        set(value) {
            val clean = value.trim().trimEnd('/')
            val normalized = if (clean.startsWith("http://") || clean.startsWith("https://")) clean else "http://$clean"
            prefs.edit().putString("base_url", normalized).apply()
        }

    fun fullUrl(path: String): String =
        if (path.startsWith("http://") || path.startsWith("https://")) path else "$baseUrl$path"

    fun thumbUrl(thumbId: String): String = "$baseUrl/thumb/${Uri.encode(thumbId)}"

    private suspend fun request(method: String, path: String, jsonBody: JSONObject? = null): String =
        withContext(Dispatchers.IO) {
            val reqBuilder = Request.Builder().url("$baseUrl$path")
            if (method == "POST") {
                val body = (jsonBody?.toString() ?: "{}").toRequestBody("application/json; charset=utf-8".toMediaType())
                reqBuilder.post(body)
            } else {
                reqBuilder.get()
            }
            TubeeHttp.client.newCall(reqBuilder.build()).execute().use { resp ->
                val raw = resp.body?.string().orEmpty()
                if (!resp.isSuccessful) throw IOException("HTTP ${resp.code}")
                raw
            }
        }

    suspend fun home(): HomeData {
        val o = JSONObject(request("GET", "/api/home"))
        return HomeData(
            continueItems = parseVideos(o.optJSONArray("continue_items")),
            categories = parseCategories(o.optJSONArray("categories")),
            videos = parseVideos(o.optJSONArray("videos")),
            vaultConfigured = o.optBoolean("vault_configured", false),
            vaultOpen = o.optBoolean("vault_open", false),
        )
    }

    suspend fun category(id: String): CategoryData {
        val o = JSONObject(request("GET", "/api/c/${Uri.encode(id)}"))
        return CategoryData(
            name = o.optString("name", "Pasta"),
            categories = parseCategories(o.optJSONArray("categories")),
            videos = parseVideos(o.optJSONArray("videos")),
        )
    }

    suspend fun search(query: String): CategoryData {
        val o = JSONObject(request("GET", "/api/search?q=${Uri.encode(query)}"))
        return CategoryData(
            name = "busca: \"$query\"",
            categories = parseCategories(o.optJSONArray("categories")),
            videos = parseVideos(o.optJSONArray("videos")),
        )
    }

    suspend fun video(id: String): VideoDetail {
        val o = JSONObject(request("GET", "/api/video/${Uri.encode(id)}"))
        val v = o.getJSONObject("video")
        val saved = o.optJSONObject("saved")
        val prev = o.optJSONObject("prev")
        val next = o.optJSONObject("next")
        val subsArr = v.optJSONArray("subtitles") ?: JSONArray()
        val subs = List(subsArr.length()) { i ->
            val s = subsArr.getJSONObject(i)
            SubtitleItem(s.getString("path"), s.optString("label", "Legenda"), s.optString("lang", ""))
        }
        return VideoDetail(
            id = v.getString("id"),
            title = v.getString("title"),
            filePath = v.getString("file_path"),
            subtitles = subs,
            startPos = saved?.optDouble("position", 0.0) ?: 0.0,
            prevId = prev?.optString("id"),
            nextId = next?.optString("id"),
            queue = parseVideos(o.optJSONArray("queue")),
        )
    }

    suspend fun saveProgress(videoId: String, position: Double, duration: Double) {
        runCatching {
            request(
                "POST",
                "/api/progress/${Uri.encode(videoId)}",
                JSONObject().put("position", position).put("duration", duration),
            )
        }
    }

    suspend fun refresh() {
        request("POST", "/api/refresh")
    }

    suspend fun unlockVault(pin: String) {
        request("POST", "/api/vault/unlock", JSONObject().put("pin", pin))
    }

    suspend fun lockVault() {
        request("POST", "/api/vault/lock")
        TubeeHttp.clearCookies()
    }

    private fun parseCategories(arr: JSONArray?): List<CategoryItem> {
        if (arr == null) return emptyList()
        return List(arr.length()) { i ->
            val c = arr.getJSONObject(i)
            CategoryItem(
                id = c.getString("id"),
                name = c.getString("name"),
                total = c.optInt("total", 0),
                thumbId = c.optString("thumb_id").takeIf { it.isNotEmpty() && it != "null" },
            )
        }
    }

    private fun parseVideos(arr: JSONArray?): List<VideoItem> {
        if (arr == null) return emptyList()
        return List(arr.length()) { i ->
            val v = arr.getJSONObject(i)
            val sub = v.optString("left").takeIf { it.isNotEmpty() && it != "null" }
                ?: v.optString("label").takeIf { it.isNotEmpty() && it != "null" }
                ?: "vídeo"
            val prog = if (v.has("fraction") && !v.isNull("fraction")) {
                v.optDouble("fraction", 0.0).toFloat()
            } else {
                v.optDouble("progress", 0.0).toFloat()
            }
            VideoItem(
                id = v.getString("id"),
                title = v.getString("title"),
                thumbId = v.optString("thumb_id").takeIf { it.isNotEmpty() && it != "null" },
                subtitle = sub,
                progress = prog.coerceIn(0f, 1f),
            )
        }
    }
}
