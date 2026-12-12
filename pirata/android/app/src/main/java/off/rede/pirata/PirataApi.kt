package off.rede.pirata

import android.content.Context
import android.net.Uri
import android.security.NetworkSecurityPolicy
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import okhttp3.Cookie
import okhttp3.CookieJar
import okhttp3.Dns
import okhttp3.HttpUrl
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.net.Inet4Address
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.TimeUnit

data class ServerState(val open: Boolean, val scanning: Boolean)
data class ArtistItem(val id: String, val name: String, val hasCover: Boolean, val albumsCount: Int)
data class AlbumItem(val id: String, val name: String, val hasCover: Boolean, val tracksCount: Int)
data class TrackItem(
    val id: String,
    val title: String,
    val ext: String,
    val albumId: String,
    val album: String,
    val hasCover: Boolean,
    val artistId: String,
    val artist: String,
    val localUri: Uri? = null,
)
data class AlbumDetail(val id: String, val name: String, val artistId: String, val artist: String, val tracks: List<TrackItem>)
data class PlaylistItem(val id: Int, val name: String, val count: Int)
data class PlaylistDetail(val id: Int, val name: String, val tracks: List<TrackItem>)
data class SearchResult(val artists: List<ArtistItem>, val albums: List<AlbumItem>, val tracks: List<TrackItem>)

object PirataHttp {
    private val cookieStore = ConcurrentHashMap<String, List<Cookie>>()

    private fun origin(url: HttpUrl) = "${url.scheme}://${url.host}:${url.port}"

    val client: OkHttpClient = OkHttpClient.Builder()
        .followSslRedirects(false)
        .connectTimeout(6, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS)
        .dns(object : Dns {
            override fun lookup(hostname: String) =
                Dns.SYSTEM.lookup(hostname).sortedByDescending { it is Inet4Address }
        })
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

    fun clearCookies() {
        cookieStore.clear()
    }
}

class PirataApi(context: Context) {
    private val prefs = context.getSharedPreferences("pirata_prefs", Context.MODE_PRIVATE)

    val baseUrl: String
        get() = serverUrl(prefs.getString("base_url", null).orEmpty()) ?: "http://pirata.lab"

    fun setServer(value: String): Boolean {
        val url = serverUrl(value) ?: return false
        PirataHttp.clearCookies()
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

    fun coverUrl(kind: String, id: String): String =
        "$baseUrl/api/cover/${Uri.encode(kind)}/${Uri.encode(id)}"

    fun streamUrl(trackId: String): String =
        "$baseUrl/api/stream/${Uri.encode(trackId)}"

    private suspend fun request(method: String, path: String, jsonBody: JSONObject? = null): String =
        withContext(Dispatchers.IO) {
            val reqBuilder = Request.Builder().url("$baseUrl$path")
            if (method == "POST") {
                val body = (jsonBody?.toString() ?: "{}").toRequestBody("application/json; charset=utf-8".toMediaType())
                reqBuilder.post(body)
            } else {
                reqBuilder.get()
            }
            PirataHttp.client.newCall(reqBuilder.build()).execute().use { resp ->
                val raw = resp.body?.string().orEmpty()
                if (!resp.isSuccessful) {
                    throw IOException("HTTP ${resp.code}")
                }
                raw
            }
        }

    suspend fun state(): ServerState {
        val j = JSONObject(request("GET", "/api/state"))
        return ServerState(j.optBoolean("open", false), j.optBoolean("scanning", false))
    }

    suspend fun unlock(pin: String) {
        request("POST", "/api/unlock", JSONObject().put("pin", pin))
    }

    suspend fun lock() {
        request("POST", "/api/lock")
        PirataHttp.clearCookies()
    }

    suspend fun rescan() {
        request("POST", "/api/rescan")
    }

    suspend fun artists(): List<ArtistItem> {
        val arr = JSONArray(request("GET", "/api/artists"))
        return List(arr.length()) { i ->
            val o = arr.getJSONObject(i)
            ArtistItem(
                id = o.getString("id"),
                name = o.getString("name"),
                hasCover = o.optInt("cov", 0) == 1 || o.optBoolean("cov", false),
                albumsCount = o.optInt("albums", 0),
            )
        }
    }

    suspend fun artist(id: String): Pair<String, List<AlbumItem>> {
        val o = JSONObject(request("GET", "/api/artists/${Uri.encode(id)}"))
        val arr = o.getJSONArray("albums")
        val list = List(arr.length()) { i ->
            val a = arr.getJSONObject(i)
            AlbumItem(
                id = a.getString("id"),
                name = a.getString("name"),
                hasCover = a.optInt("cov", 0) == 1 || a.optBoolean("cov", false),
                tracksCount = a.optInt("tracks", 0),
            )
        }
        return o.getString("name") to list
    }

    suspend fun album(id: String): AlbumDetail {
        val o = JSONObject(request("GET", "/api/albums/${Uri.encode(id)}"))
        return AlbumDetail(
            id = o.getString("id"),
            name = o.getString("name"),
            artistId = o.getString("artist_id"),
            artist = o.getString("artist"),
            tracks = parseTracks(o.getJSONArray("tracks")),
        )
    }

    suspend fun search(query: String): SearchResult {
        val o = JSONObject(request("GET", "/api/search?q=${Uri.encode(query)}"))
        val arArr = o.getJSONArray("artists")
        val alArr = o.getJSONArray("albums")
        return SearchResult(
            artists = List(arArr.length()) { i ->
                val a = arArr.getJSONObject(i)
                ArtistItem(a.getString("id"), a.getString("name"), a.optInt("cov", 0) == 1 || a.optBoolean("cov", false), 0)
            },
            albums = List(alArr.length()) { i ->
                val a = alArr.getJSONObject(i)
                AlbumItem(a.getString("id"), a.getString("name"), a.optInt("cov", 0) == 1 || a.optBoolean("cov", false), 0)
            },
            tracks = parseTracks(o.getJSONArray("tracks")),
        )
    }

    suspend fun playlists(): List<PlaylistItem> {
        val arr = JSONArray(request("GET", "/api/playlists"))
        return List(arr.length()) { i ->
            val p = arr.getJSONObject(i)
            PlaylistItem(p.getInt("id"), p.getString("name"), p.optInt("n", 0))
        }
    }

    suspend fun playlist(id: Int): PlaylistDetail {
        val o = JSONObject(request("GET", "/api/playlists/$id"))
        return PlaylistDetail(
            id = o.getInt("id"),
            name = o.getString("name"),
            tracks = parseTracks(o.getJSONArray("tracks")),
        )
    }

    private fun parseTracks(arr: JSONArray): List<TrackItem> = List(arr.length()) { i ->
        val t = arr.getJSONObject(i)
        TrackItem(
            id = t.getString("id"),
            title = t.getString("title"),
            ext = t.optString("ext", ""),
            albumId = t.optString("album_id", ""),
            album = t.optString("album", ""),
            hasCover = t.optInt("cov", 0) == 1 || t.optBoolean("cov", false),
            artistId = t.optString("artist_id", ""),
            artist = t.optString("artist", ""),
        )
    }
}
