package off.rede.tubee

import android.content.Context
import android.net.Uri
import android.security.NetworkSecurityPolicy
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
import java.util.concurrent.ConcurrentHashMap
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
    val localUri: Uri? = null,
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
    private val cookieStore = ConcurrentHashMap<String, List<Cookie>>()

    private fun origin(url: HttpUrl) = "${url.scheme}://${url.host}:${url.port}"

    val client: OkHttpClient = OkHttpClient.Builder()
        .followSslRedirects(false)
        .connectTimeout(6, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS)
        .cookieJar(object : CookieJar {
            override fun saveFromResponse(url: HttpUrl, cookies: List<Cookie>) {
                val now = System.currentTimeMillis()
                cookieStore.compute(origin(url)) { _, previous ->
                    val updated = previous.orEmpty().filter { it.expiresAt > now }.toMutableList()
                    for (cookie in cookies) {
                        updated.removeAll {
                            it.name == cookie.name && it.path == cookie.path && it.domain == cookie.domain
                        }
                        if (cookie.expiresAt > now && cookie.value.isNotEmpty()) updated.add(cookie)
                    }
                    updated.ifEmpty { null }
                }
            }

            override fun loadForRequest(url: HttpUrl): List<Cookie> {
                val now = System.currentTimeMillis()
                return cookieStore[origin(url)]?.filter { it.expiresAt >= now && it.matches(url) } ?: emptyList()
            }
        })
        .build()

    val publicImageClient: OkHttpClient = client.newBuilder()
        .cookieJar(CookieJar.NO_COOKIES)
        .build()

    fun cookieHeaderFor(urlString: String): String {
        val url = urlString.toHttpUrlOrNull() ?: return ""
        val now = System.currentTimeMillis()
        val list = cookieStore[origin(url)]?.filter { it.expiresAt >= now && it.matches(url) }.orEmpty()
        return list.joinToString("; ") { "${it.name}=${it.value}" }
    }

    fun clearCookies() {
        cookieStore.clear()
    }
}

class TubeeApi(context: Context) {
    private val prefs = context.getSharedPreferences("tubee_prefs", Context.MODE_PRIVATE)

    val baseUrl: String
        get() = serverUrl(prefs.getString("base_url", null).orEmpty()) ?: "http://tubee.lab"

    fun setServer(value: String): Boolean {
        val url = serverUrl(value) ?: return false
        TubeeHttp.clearCookies()
        prefs.edit().putString("base_url", url).apply()
        return true
    }

    private fun serverUrl(value: String): String? {
        val address = value.trim()
        val url = (if ("://" in address) address else "http://$address").toHttpUrlOrNull()
            ?: return null
        if (url.username.isNotEmpty() || url.password.isNotEmpty() ||
            url.encodedPath != "/" || url.query != null || url.fragment != null
        ) return null
        val policy = NetworkSecurityPolicy.getInstance()
        if (!url.isHttps && !policy.isCleartextTrafficPermitted(url.host)) return null
        return url.toString().trimEnd('/')
    }

    fun fullUrl(path: String): String {
        require(path.startsWith('/') && !path.startsWith("//") && '\\' !in path)
        return "$baseUrl$path"
    }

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
            startPos = resumePosition(
                watched = v.optBoolean("watched", false),
                position = saved?.optDouble("position", 0.0) ?: 0.0,
                duration = saved?.optDouble("duration", 0.0) ?: 0.0,
            ),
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
