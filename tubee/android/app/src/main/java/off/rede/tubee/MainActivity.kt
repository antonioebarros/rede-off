package off.rede.tubee

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.pm.ActivityInfo
import android.content.pm.PackageManager
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import coil.ImageLoader
import coil.compose.AsyncImage
import coil.request.ImageRequest
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

private data class TubeePalette(
    val background: Color, val card: Color, val hover: Color, val border: Color,
    val accent: Color, val highlight: Color, val ink: Color, val text: Color, val dim: Color,
)

private val DefaultPalette = TubeePalette(
    Color(0xFF12151B), Color(0xFF181C24), Color(0xFF1C212B), Color(0xFF1E232C),
    Color(0xFFDCAE35), Color(0xFFEFC858), Color(0xFF171205), Color(0xFFE2E6ED), Color(0xFF8B929A),
)
private val GraphitePalette = TubeePalette(
    Color(0xFF1A1C1D), Color(0xFF242627), Color(0xFF303942), Color(0xFF45484A),
    Color(0xFFA6B8C5), Color(0xFFD1DBE2), Color(0xFF171B1E), Color(0xFFE1E3E3), Color(0xFFAEB7BD),
)
private val LocalPalette = staticCompositionLocalOf { DefaultPalette }

private val BgDark: Color @Composable get() = LocalPalette.current.background
private val CardBg: Color @Composable get() = LocalPalette.current.card
private val HoverBg: Color @Composable get() = LocalPalette.current.hover
private val Hairline: Color @Composable get() = LocalPalette.current.border
private val Gold: Color @Composable get() = LocalPalette.current.accent
private val GoldHi: Color @Composable get() = LocalPalette.current.highlight
private val GoldInk: Color @Composable get() = LocalPalette.current.ink
private val TextMain: Color @Composable get() = LocalPalette.current.text
private val TextDim: Color @Composable get() = LocalPalette.current.dim

private fun fmtSec(seconds: Double): String {
    val total = seconds.toLong().coerceAtLeast(0L)
    val h = total / 3600L
    val m = (total % 3600L) / 60L
    val s = total % 60L
    return if (h > 0) "%d:%02d:%02d".format(h, m, s) else "%02d:%02d".format(m, s)
}

sealed class NavRoute {
    data object Home : NavRoute()
    data object Local : NavRoute()
    data class Category(val id: String) : NavRoute()
    data class Search(val query: String) : NavRoute()
    data class Watch(val videoId: String) : NavRoute()
}

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()

        val api = TubeeApi(this)
        val prefs = getSharedPreferences("tubee_prefs", Context.MODE_PRIVATE)
        val publicImages = ImageLoader.Builder(this)
            .okHttpClient(TubeeHttp.publicImageClient)
            .build()
        val vaultImages = ImageLoader.Builder(this)
            .okHttpClient(TubeeHttp.client)
            .memoryCache(null)
            .diskCache(null)
            .build()

        setContent {
            var graphite by remember { mutableStateOf(prefs.getBoolean("grafite_theme", false)) }
            val palette = if (graphite) GraphitePalette else DefaultPalette
            DisposableEffect(Unit) {
                onDispose {
                    publicImages.shutdown()
                    vaultImages.shutdown()
                }
            }
            CompositionLocalProvider(LocalPalette provides palette) {
                MaterialTheme(
                    colorScheme = darkColorScheme(
                        primary = palette.accent,
                        onPrimary = palette.ink,
                        background = palette.background,
                        surface = palette.card,
                        onBackground = palette.text,
                        onSurface = palette.text,
                    )
                ) {
                    TubeeApp(api, publicImages, vaultImages, graphite) {
                        graphite = !graphite
                        prefs.edit().putBoolean("grafite_theme", graphite).apply()
                    }
                }
            }
        }
    }
}

@Composable
private fun TubeeApp(
    api: TubeeApi, publicImages: ImageLoader, vaultImages: ImageLoader,
    graphite: Boolean, onToggleTheme: () -> Unit,
) {
    val context = LocalContext.current
    val activity = context as? Activity
    val scope = rememberCoroutineScope()
    val snackbarHostState = remember { SnackbarHostState() }

    val mpv = remember { MpvController(context) }
    DisposableEffect(Unit) {
        onDispose { mpv.destroy() }
    }

    var history by remember { mutableStateOf<List<NavRoute>>(listOf(NavRoute.Home)) }
    val currentRoute = history.lastOrNull() ?: NavRoute.Home

    var homeData by remember { mutableStateOf<HomeData?>(null) }
    var catData by remember { mutableStateOf<CategoryData?>(null) }
    var currentVideo by remember { mutableStateOf<VideoDetail?>(null) }
    var localQueue by remember { mutableStateOf<List<LocalVideo>>(emptyList()) }
    val inLocalMode = currentRoute == NavRoute.Local || currentVideo?.localUri != null
    var loading by remember { mutableStateOf(false) }
    var navigationRequest by remember { mutableLongStateOf(0L) }
    var offlineMsg by remember { mutableStateOf<String?>(null) }

    var vaultConfigured by remember { mutableStateOf(false) }
    var vaultOpen by remember { mutableStateOf(false) }
    val imageLoader = if (vaultOpen) vaultImages else publicImages
    var showVaultDialog by remember { mutableStateOf(false) }
    var showServerDialog by remember { mutableStateOf(false) }
    var showSettings by remember { mutableStateOf(false) }
    var showSearchBar by remember { mutableStateOf(false) }
    var searchQuery by remember { mutableStateOf("") }

    var fullscreen by remember { mutableStateOf(false) }
    var showControls by remember { mutableStateOf(true) }
    val speeds = remember { listOf(1.0, 1.25, 1.5, 2.0, 0.75) }
    var speedIdx by remember { mutableIntStateOf(0) }

    fun notify(msg: String) {
        scope.launch { snackbarHostState.showSnackbar(msg) }
    }

    fun setFullscreenMode(fs: Boolean) {
        fullscreen = fs
        val win = activity?.window ?: return
        val insets = WindowCompat.getInsetsController(win, win.decorView)
        if (fs) {
            insets.systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
            insets.hide(WindowInsetsCompat.Type.systemBars())
        } else {
            insets.show(WindowInsetsCompat.Type.systemBars())
        }
    }

    val portrait = mpv.displayAspect?.let { it < 1f }
    LaunchedEffect(activity, fullscreen, portrait) {
        if (activity != null && (!fullscreen || portrait != null)) {
            activity.requestedOrientation = when {
                !fullscreen -> ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
                portrait == true -> ActivityInfo.SCREEN_ORIENTATION_SENSOR_PORTRAIT
                else -> ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
            }
        }
    }

    suspend fun flushProgress() {
        val vid = currentVideo?.takeIf { it.localUri == null }?.id ?: return
        val duration = mpv.duration
        val position = if (mpv.hasEnded) duration else mpv.timePos
        if (duration > 0.0 && position > 0.0) {
            api.saveProgress(vid, position, duration)
        }
    }

    fun navigate(change: suspend (Long) -> Unit) {
        val request = ++navigationRequest
        loading = true
        scope.launch {
            flushProgress()
            if (request != navigationRequest) return@launch
            try {
                change(request)
            } finally {
                if (request == navigationRequest) loading = false
            }
        }
    }

    fun loadHome(resetHistory: Boolean = true) {
        navigate { request ->
            mpv.stop()
            if (fullscreen) setFullscreenMode(false)
            currentVideo = null
            offlineMsg = null
            if (resetHistory) history = listOf(NavRoute.Home)
            val result = runCatching { api.home() }
            if (request != navigationRequest) return@navigate
            result
                .onSuccess {
                    homeData = it
                    vaultConfigured = it.vaultConfigured
                    vaultOpen = it.vaultOpen
                }
                .onFailure { offlineMsg = "Sem conexão com ${api.baseUrl}" }
        }
    }

    fun openCategory(catId: String, push: Boolean = true) {
        navigate { request ->
            mpv.stop()
            if (fullscreen) setFullscreenMode(false)
            currentVideo = null
            offlineMsg = null
            if (push) history = history + NavRoute.Category(catId)
            val result = runCatching { api.category(catId) }
            if (request != navigationRequest) return@navigate
            result
                .onSuccess { catData = it }
                .onFailure { offlineMsg = "Erro ao abrir pasta" }
        }
    }

    fun runSearch(q: String, push: Boolean = true) {
        if (q.isBlank()) {
            loadHome()
            return
        }
        navigate { request ->
            mpv.stop()
            if (fullscreen) setFullscreenMode(false)
            currentVideo = null
            offlineMsg = null
            if (push) history = history + NavRoute.Search(q)
            val result = runCatching { api.search(q) }
            if (request != navigationRequest) return@navigate
            result
                .onSuccess { catData = it }
                .onFailure { offlineMsg = "Erro na busca" }
        }
    }

    fun showLocal(push: Boolean = true) {
        navigate {
            mpv.stop()
            currentVideo = null
            localQueue = emptyList()
            showSearchBar = false
            if (push) history = history + NavRoute.Local
        }
    }

    fun playDetail(detail: VideoDetail, fromBeginning: Boolean) {
        currentVideo = detail
        showControls = true
        val watch = NavRoute.Watch(detail.id)
        history = if (history.lastOrNull() is NavRoute.Watch) history.dropLast(1) + watch else history + watch
        val localUri = detail.localUri
        if (localUri != null) {
            mpv.playLocal(localUri)
        } else {
            val streamUrl = api.fullUrl(detail.filePath)
            val subs = detail.subtitles.map { api.fullUrl(it.path) to it.label }
            val cookie = TubeeHttp.cookieHeaderFor(streamUrl)
            mpv.play(streamUrl, if (fromBeginning) 0.0 else detail.startPos, subs, cookie)
        }
    }

    fun openLocalVideo(videos: List<LocalVideo>, index: Int) {
        val video = videos.getOrNull(index) ?: return
        navigate {
            localQueue = videos
            playDetail(
                VideoDetail(
                    id = video.id,
                    title = video.title,
                    filePath = "",
                    subtitles = emptyList(),
                    startPos = 0.0,
                    prevId = videos.getOrNull(index - 1)?.id,
                    nextId = videos.getOrNull(index + 1)?.id,
                    queue = videos.map(LocalVideo::asQueueItem),
                    localUri = video.uri,
                ),
                fromBeginning = true,
            )
        }
    }

    fun openVideo(videoId: String, fromBeginning: Boolean = false) {
        navigate { request ->
            val result = runCatching { api.video(videoId) }
            if (request != navigationRequest) return@navigate
            result
                .onSuccess { playDetail(it, fromBeginning) }
                .onFailure { notify("Erro ao abrir vídeo") }
        }
    }

    fun openQueuedVideo(videoId: String, fromBeginning: Boolean = false) {
        if (currentVideo?.localUri != null) {
            openLocalVideo(localQueue, localQueue.indexOfFirst { it.id == videoId })
        } else {
            openVideo(videoId, fromBeginning)
        }
    }

    fun goBack() {
        if (fullscreen) {
            setFullscreenMode(false)
            return
        }
        if (history.size <= 1) return
        val newHist = history.dropLast(1)
        history = newHist
        when (val target = newHist.last()) {
            is NavRoute.Home -> loadHome(resetHistory = false)
            is NavRoute.Local -> showLocal(push = false)
            is NavRoute.Category -> openCategory(target.id, push = false)
            is NavRoute.Search -> runSearch(target.query, push = false)
            is NavRoute.Watch -> openQueuedVideo(target.videoId)
        }
    }

    BackHandler(enabled = fullscreen || history.size > 1) {
        goBack()
    }

    LaunchedEffect(Unit) {
        mpv.onEof = {
            if (!loading) {
                val next = currentVideo?.nextId
                if (next != null) openQueuedVideo(next)
                else scope.launch { flushProgress() }
            }
        }
        mpv.onLocalOpenError = { notify("Não foi possível abrir este vídeo local.") }
        loadHome()
    }

    // Salva progresso periodicamente
    LaunchedEffect(currentVideo?.id) {
        while (currentVideo != null) {
            delay(5000)
            if (!mpv.paused && mpv.duration > 0.0) {
                flushProgress()
            }
        }
    }

    // Mantém a tela acesa enquanto o vídeo está reproduzindo
    val keepScreenOn = currentRoute is NavRoute.Watch && !mpv.paused
    DisposableEffect(activity, keepScreenOn) {
        val win = activity?.window
        if (keepScreenOn) {
            win?.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        } else {
            win?.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        }
        onDispose {
            win?.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        }
    }

    // Oculta os controles do player automaticamente após 3,5s durante a reprodução
    LaunchedEffect(currentRoute, showControls, mpv.paused) {
        if (currentRoute is NavRoute.Watch && showControls && !mpv.paused) {
            delay(3500)
            showControls = false
        }
    }

    // Pausa o vídeo e salva o progresso ao ir para segundo plano
    val lifecycleOwner = LocalLifecycleOwner.current
    DisposableEffect(lifecycleOwner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_PAUSE && currentVideo != null) {
                if (!mpv.paused) mpv.setPlaybackPaused(true)
                scope.launch { flushProgress() }
            }
        }
        lifecycleOwner.lifecycle.addObserver(observer)
        onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
    }

    Scaffold(
        containerColor = BgDark,
        snackbarHost = { SnackbarHost(snackbarHostState) },
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .then(if (fullscreen) Modifier else Modifier.padding(padding)),
        ) {
            // TopBar
            if (!fullscreen) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 12.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    if (history.size > 1) {
                        IconButton(onClick = { goBack() }) {
                            Icon(Icons.AutoMirrored.Rounded.ArrowBack, contentDescription = "Voltar", tint = TextMain)
                        }
                    }

                    Row(
                        modifier = Modifier
                            .clip(RoundedCornerShape(8.dp))
                            .clickable(enabled = currentRoute != NavRoute.Local) {
                                if (inLocalMode) goBack() else loadHome()
                            }
                            .padding(horizontal = 6.dp, vertical = 4.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Image(
                            painter = painterResource(R.drawable.ic_launcher_compat),
                            contentDescription = "Tubee",
                            modifier = Modifier.size(26.dp),
                        )
                        Spacer(Modifier.width(8.dp))
                        Text(
                            buildAnnotatedString {
                                append("Tubee")
                                withStyle(SpanStyle(color = Gold)) { append("_") }
                            },
                            fontSize = 18.sp,
                            fontWeight = FontWeight.Bold,
                            color = TextMain,
                        )
                    }

                    Spacer(Modifier.weight(1f))

                    if (!inLocalMode) {
                        IconButton(onClick = { showSearchBar = !showSearchBar }) {
                            Icon(Icons.Rounded.Search, contentDescription = "Buscar", tint = if (showSearchBar) Gold else TextDim)
                        }
                        IconButton(onClick = {
                            scope.launch {
                                runCatching { api.refresh() }
                                loadHome()
                                notify("Biblioteca atualizada")
                            }
                        }) {
                            Icon(Icons.Rounded.Refresh, contentDescription = "Atualizar", tint = TextDim)
                        }
                        if (vaultConfigured) {
                            IconButton(onClick = {
                                if (vaultOpen) {
                                    scope.launch {
                                        runCatching { api.lockVault() }
                                        loadHome()
                                    }
                                } else {
                                    showVaultDialog = true
                                }
                            }) {
                                Icon(
                                    if (vaultOpen) Icons.Rounded.LockOpen else Icons.Rounded.Lock,
                                    contentDescription = "Cofre",
                                    tint = if (vaultOpen) Gold else TextDim,
                                )
                            }
                        }
                    }
                    Box {
                        IconButton(onClick = { showSettings = true }) {
                            Icon(Icons.Rounded.Settings, contentDescription = "Configurações", tint = TextDim)
                        }
                        DropdownMenu(expanded = showSettings, onDismissRequest = { showSettings = false }) {
                            DropdownMenuItem(text = { Text("Servidor") }, onClick = {
                                showSettings = false
                                showServerDialog = true
                            })
                            DropdownMenuItem(
                                text = { Text(if (graphite) "Tema: Padrão" else "Tema: Calma Grafite") },
                                onClick = {
                                    showSettings = false
                                    onToggleTheme()
                                },
                            )
                        }
                    }
                }

                if (showSearchBar && !inLocalMode) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 14.dp, vertical = 4.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        OutlinedTextField(
                            value = searchQuery,
                            onValueChange = { searchQuery = it },
                            placeholder = { Text("buscar vídeos ou pastas...", fontSize = 13.sp, color = TextDim) },
                            singleLine = true,
                            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                            keyboardActions = KeyboardActions(onSearch = { runSearch(searchQuery) }),
                            colors = OutlinedTextFieldDefaults.colors(
                                focusedBorderColor = Gold,
                                unfocusedBorderColor = Hairline,
                                focusedContainerColor = CardBg,
                                unfocusedContainerColor = CardBg,
                            ),
                            modifier = Modifier.weight(1f),
                        )
                        Button(
                            onClick = { runSearch(searchQuery) },
                            colors = ButtonDefaults.buttonColors(containerColor = Gold, contentColor = GoldInk),
                            shape = RoundedCornerShape(10.dp),
                        ) {
                            Text("pesquisar", fontWeight = FontWeight.Bold)
                        }
                    }
                }
                HorizontalDivider(color = Hairline)

                if (currentRoute !is NavRoute.Watch) {
                    TabRow(
                        selectedTabIndex = if (inLocalMode) 1 else 0,
                        containerColor = BgDark,
                        contentColor = Gold,
                    ) {
                        Tab(
                            selected = !inLocalMode,
                            onClick = { if (inLocalMode) loadHome() },
                            text = { Text("Biblioteca") },
                        )
                        Tab(
                            selected = inLocalMode,
                            onClick = { if (!inLocalMode) showLocal() },
                            text = { Text("Locais") },
                        )
                    }
                }
            }

            if (currentRoute == NavRoute.Local) {
                LocalVideoTab(onPlay = ::openLocalVideo)
            } else if (loading && currentRoute !is NavRoute.Watch) {
                Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    CircularProgressIndicator(color = Gold)
                }
            } else if (offlineMsg != null && currentRoute !is NavRoute.Watch) {
                Box(Modifier.fillMaxSize().padding(24.dp), contentAlignment = Alignment.Center) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        Text(offlineMsg ?: "", color = TextDim)
                        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            Button(
                                onClick = { loadHome() },
                                colors = ButtonDefaults.buttonColors(containerColor = Gold, contentColor = GoldInk),
                            ) { Text("Tentar novamente", fontWeight = FontWeight.Bold) }
                            OutlinedButton(onClick = { showServerDialog = true }) { Text("Servidor", color = TextMain) }
                        }
                    }
                }
            } else if (currentRoute is NavRoute.Watch && currentVideo != null) {
                PlayerScreen(
                    detail = currentVideo!!,
                    mpv = mpv,
                    api = api,
                    imageLoader = imageLoader,
                    fullscreen = fullscreen,
                    showControls = showControls,
                    speedLabel = "${speeds[speedIdx]}x",
                    onToggleControls = { showControls = !showControls },
                    onToggleFullscreen = { setFullscreenMode(!fullscreen) },
                    onCycleSpeed = {
                        speedIdx = (speedIdx + 1) % speeds.size
                        mpv.setSpeed(speeds[speedIdx])
                    },
                    onOpenVideo = { openQueuedVideo(it) },
                    onReplayVideo = { currentVideo?.id?.let { openQueuedVideo(it, fromBeginning = true) } },
                )
            } else if (currentRoute is NavRoute.Home && homeData != null) {
                BrowseScreen(
                    heading = null,
                    continueItems = homeData!!.continueItems,
                    categories = homeData!!.categories,
                    videos = homeData!!.videos,
                    api = api,
                    imageLoader = imageLoader,
                    onCategory = { openCategory(it) },
                    onVideo = { openVideo(it) },
                )
            } else if (catData != null) {
                BrowseScreen(
                    heading = catData!!.name,
                    continueItems = emptyList(),
                    categories = catData!!.categories,
                    videos = catData!!.videos,
                    api = api,
                    imageLoader = imageLoader,
                    onCategory = { openCategory(it) },
                    onVideo = { openVideo(it) },
                )
            }
        }
    }

    if (showServerDialog) {
        var urlText by remember { mutableStateOf(api.baseUrl) }
        var invalidUrl by remember { mutableStateOf(false) }
        AlertDialog(
            onDismissRequest = { showServerDialog = false },
            containerColor = CardBg,
            title = { Text("Servidor Tubee", color = TextMain) },
            text = {
                OutlinedTextField(
                    value = urlText,
                    onValueChange = {
                        urlText = it
                        invalidUrl = false
                    },
                    isError = invalidUrl,
                    supportingText = if (invalidUrl) {
                        { Text("Use o endereço da VPN ou um endereço HTTPS sem caminho.") }
                    } else null,
                    label = { Text("Endereço (ex: http://tubee.lab)") },
                    singleLine = true,
                )
            },
            confirmButton = {
                Button(
                    onClick = {
                        if (api.setServer(urlText)) {
                            showServerDialog = false
                            loadHome()
                        } else {
                            invalidUrl = true
                        }
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = Gold, contentColor = GoldInk),
                ) { Text("Salvar", fontWeight = FontWeight.Bold) }
            },
            dismissButton = {
                TextButton(onClick = { showServerDialog = false }) { Text("Cancelar", color = TextDim) }
            },
        )
    }

    if (showVaultDialog) {
        var pinText by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { showVaultDialog = false },
            containerColor = CardBg,
            title = { Text("Cofre do Tubee", color = TextMain) },
            text = {
                OutlinedTextField(
                    value = pinText,
                    onValueChange = { pinText = it },
                    label = { Text("PIN") },
                    visualTransformation = PasswordVisualTransformation(),
                    singleLine = true,
                )
            },
            confirmButton = {
                Button(
                    onClick = {
                        showVaultDialog = false
                        scope.launch {
                            runCatching { api.unlockVault(pinText) }
                                .onSuccess { loadHome() }
                                .onFailure { notify("PIN inválido") }
                        }
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = Gold, contentColor = GoldInk),
                ) { Text("Abrir", fontWeight = FontWeight.Bold) }
            },
            dismissButton = {
                TextButton(onClick = { showVaultDialog = false }) { Text("Cancelar", color = TextDim) }
            },
        )
    }
}

@Composable
private fun LocalVideoTab(onPlay: (List<LocalVideo>, Int) -> Unit) {
    val context = LocalContext.current
    val owner = LocalLifecycleOwner.current
    val scope = rememberCoroutineScope()
    val permissions = remember { videoLibraryPermissions() }
    var revision by remember { mutableIntStateOf(0) }
    var hasAccess by remember { mutableStateOf(false) }
    var partialAccess by remember { mutableStateOf(false) }
    var loading by remember { mutableStateOf(true) }
    var listError by remember { mutableStateOf(false) }
    var pickError by remember { mutableStateOf(false) }
    var videos by remember { mutableStateOf<List<LocalVideo>>(emptyList()) }

    val requestAccess = rememberLauncherForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        revision++
    }
    val picker = rememberLauncherForActivityResult(remember {
        object : ActivityResultContracts.GetContent() {
            override fun createIntent(context: Context, input: String): Intent =
                super.createIntent(context, input).putExtra(Intent.EXTRA_LOCAL_ONLY, true)
        }
    }) { uri ->
        if (uri != null) {
            pickError = false
            scope.launch {
                val video = try {
                    readPickedVideo(context, uri)
                } catch (_: SecurityException) {
                    pickError = true
                    return@launch
                }
                onPlay(listOf(video), 0)
            }
        }
    }

    DisposableEffect(owner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) revision++
        }
        owner.lifecycle.addObserver(observer)
        onDispose { owner.lifecycle.removeObserver(observer) }
    }
    LaunchedEffect(revision) {
        val fullAccess = ContextCompat.checkSelfPermission(context, permissions.first()) == PackageManager.PERMISSION_GRANTED
        partialAccess = !fullAccess && permissions.size > 1 &&
            ContextCompat.checkSelfPermission(context, permissions[1]) == PackageManager.PERMISSION_GRANTED
        hasAccess = fullAccess || partialAccess
        loading = hasAccess
        listError = false
        videos = emptyList()
        try {
            if (hasAccess) videos = readLocalVideos(context)
        } catch (_: SecurityException) {
            hasAccess = false
        } catch (_: IllegalArgumentException) {
            listError = true
        } finally {
            loading = false
        }
    }

    Column(Modifier.fillMaxSize().padding(horizontal = 12.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            TextButton(onClick = { picker.launch("video/*") }) { Text("Abrir arquivo", color = Gold) }
            if (hasAccess) {
                if (partialAccess) {
                    TextButton(onClick = { requestAccess.launch(permissions) }) { Text("Alterar seleção", color = Gold) }
                } else {
                    TextButton(onClick = { revision++ }) { Text("Atualizar", color = Gold) }
                }
            }
        }
        if (pickError) Text("Não foi possível abrir o vídeo selecionado.", color = TextDim)
        when {
            loading -> CircularProgressIndicator(Modifier.align(Alignment.CenterHorizontally), color = Gold)
            !hasAccess -> {
                Text("Permita o acesso aos vídeos para listar os arquivos do celular.", color = TextDim)
                TextButton(onClick = { requestAccess.launch(permissions) }) { Text("Permitir acesso", color = Gold) }
            }
            listError -> Text("Não foi possível listar os vídeos do celular.", color = TextDim)
            videos.isEmpty() -> Text("Nenhum vídeo disponível.", color = TextDim)
            else -> {
                val entries = videos
                LazyColumn(Modifier.fillMaxSize()) {
                    itemsIndexed(entries, key = { _, video -> video.id }) { index, video ->
                        val duration = video.durationMs.takeIf { it > 0 }?.let { fmtSec(it / 1000.0) }
                        LocalVideoRow(video.title, duration = duration) {
                            onPlay(entries, index)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun LocalVideoRow(title: String, duration: String? = null, active: Boolean = false, onClick: () -> Unit) {
    Row(
        modifier = Modifier.fillMaxWidth()
            .background(if (active) CardBg else Color.Transparent)
            .clickable(onClick = onClick)
            .padding(horizontal = 8.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Icon(Icons.Rounded.PlayCircle, contentDescription = null, tint = Gold)
        Text(title, modifier = Modifier.weight(1f), color = if (active) Gold else TextMain, maxLines = 2, overflow = TextOverflow.Ellipsis)
        duration?.let { Text(it, fontSize = 12.sp, color = TextDim) }
    }
    HorizontalDivider(color = Hairline)
}

@Composable
private fun BrowseScreen(
    heading: String?,
    continueItems: List<VideoItem>,
    categories: List<CategoryItem>,
    videos: List<VideoItem>,
    api: TubeeApi,
    imageLoader: ImageLoader,
    onCategory: (String) -> Unit,
    onVideo: (String) -> Unit,
) {
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(14.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
    ) {
        if (!heading.isNullOrEmpty()) {
            item {
                Text(heading, color = GoldHi, fontSize = 18.sp, fontWeight = FontWeight.Bold)
            }
        }

        if (continueItems.isNotEmpty()) {
            item {
                Text("continuar assistindo", color = TextDim, fontSize = 13.sp, fontWeight = FontWeight.Medium)
                Spacer(Modifier.height(10.dp))
                LazyRow(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    items(continueItems) { v ->
                        TubeeMediaCard(
                            title = v.title,
                            subtitle = v.subtitle,
                            thumbUrl = v.thumbId?.let { api.thumbUrl(it) },
                            progress = v.progress,
                            placeholder = "▶",
                            imageLoader = imageLoader,
                            modifier = Modifier.width(196.dp),
                            onClick = { onVideo(v.id) },
                        )
                    }
                }
            }
        }

        if (categories.isNotEmpty()) {
            item {
                Text(
                    buildAnnotatedString {
                        append(if (heading == null) "categorias " else "subpastas ")
                        withStyle(SpanStyle(color = Gold)) { append("${categories.size}") }
                    },
                    color = TextDim,
                    fontSize = 13.sp,
                    fontWeight = FontWeight.Medium,
                )
            }
            items(categories.chunked(2)) { pair ->
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp), modifier = Modifier.fillMaxWidth()) {
                    for (c in pair) {
                        TubeeMediaCard(
                            title = c.name,
                            subtitle = "${c.total} vídeos",
                            thumbUrl = c.thumbId?.let { api.thumbUrl(it) },
                            progress = 0f,
                            placeholder = "📁",
                            imageLoader = imageLoader,
                            modifier = Modifier.weight(1f),
                            onClick = { onCategory(c.id) },
                        )
                    }
                    if (pair.size == 1) Spacer(Modifier.weight(1f))
                }
            }
        }

        if (videos.isNotEmpty()) {
            item {
                Text(
                    buildAnnotatedString {
                        append("vídeos ")
                        withStyle(SpanStyle(color = Gold)) { append("${videos.size}") }
                    },
                    color = TextDim,
                    fontSize = 13.sp,
                    fontWeight = FontWeight.Medium,
                )
            }
            items(videos.chunked(2)) { pair ->
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp), modifier = Modifier.fillMaxWidth()) {
                    for (v in pair) {
                        TubeeMediaCard(
                            title = v.title,
                            subtitle = v.subtitle,
                            thumbUrl = v.thumbId?.let { api.thumbUrl(it) },
                            progress = v.progress,
                            placeholder = "▶",
                            imageLoader = imageLoader,
                            modifier = Modifier.weight(1f),
                            onClick = { onVideo(v.id) },
                        )
                    }
                    if (pair.size == 1) Spacer(Modifier.weight(1f))
                }
            }
        }
    }
}

@Composable
private fun TubeeMediaCard(
    title: String,
    subtitle: String,
    thumbUrl: String?,
    progress: Float,
    placeholder: String,
    imageLoader: ImageLoader,
    modifier: Modifier = Modifier,
    onClick: () -> Unit,
) {
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(10.dp))
            .background(CardBg)
            .clickable(onClick = onClick),
    ) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .aspectRatio(16f / 9f)
                .background(Color(0xFF0E1117)),
            contentAlignment = Alignment.Center,
        ) {
            Text(placeholder, color = TextDim, fontSize = 20.sp)
            if (thumbUrl != null) {
                AsyncImage(
                    model = ImageRequest.Builder(LocalContext.current).data(thumbUrl).crossfade(true).build(),
                    imageLoader = imageLoader,
                    contentDescription = title,
                    contentScale = ContentScale.Crop,
                    modifier = Modifier.fillMaxSize(),
                )
            }
        }
        if (progress > 0.01f) {
            LinearProgressIndicator(
                progress = { progress },
                color = Gold,
                trackColor = Hairline,
                modifier = Modifier.fillMaxWidth().height(3.dp),
            )
        }
        Column(modifier = Modifier.padding(10.dp)) {
            Text(title, color = TextMain, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, maxLines = 2, overflow = TextOverflow.Ellipsis)
            Spacer(Modifier.height(3.dp))
            Text(subtitle, color = TextDim, fontSize = 11.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
    }
}

@Composable
private fun PlayerScreen(
    detail: VideoDetail,
    mpv: MpvController,
    api: TubeeApi,
    imageLoader: ImageLoader,
    fullscreen: Boolean,
    showControls: Boolean,
    speedLabel: String,
    onToggleControls: () -> Unit,
    onToggleFullscreen: () -> Unit,
    onCycleSpeed: () -> Unit,
    onOpenVideo: (String) -> Unit,
    onReplayVideo: () -> Unit,
) {
    var seeking by remember { mutableStateOf(false) }
    var sliderVal by remember { mutableFloatStateOf(0f) }
    var audioMenuOpen by remember { mutableStateOf(false) }
    var subMenuOpen by remember { mutableStateOf(false) }

    LaunchedEffect(mpv.timePos, mpv.duration) {
        if (!seeking && mpv.duration > 0.0) {
            sliderVal = (mpv.timePos / mpv.duration).toFloat().coerceIn(0f, 1f)
        }
    }

    Column(modifier = Modifier.fillMaxSize()) {
        VideoViewport(
            fullscreen = fullscreen,
            aspect = mpv.displayAspect ?: (16f / 9f),
            onClick = onToggleControls,
        ) {
            MpvVideoSurface(controller = mpv, modifier = Modifier.fillMaxSize())

            if (showControls) {
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .background(Color.Black.copy(alpha = 0.45f))
                        .padding(10.dp),
                ) {
                    // Título no topo
                    Text(
                        detail.title,
                        color = TextMain,
                        fontSize = 13.sp,
                        fontWeight = FontWeight.SemiBold,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.align(Alignment.TopStart).padding(end = 44.dp),
                    )

                    // Botão tela cheia
                    IconButton(
                        onClick = onToggleFullscreen,
                        modifier = Modifier.align(Alignment.TopEnd),
                    ) {
                        Icon(
                            if (fullscreen) Icons.Rounded.FullscreenExit else Icons.Rounded.Fullscreen,
                            contentDescription = "Tela cheia",
                            tint = TextMain,
                        )
                    }

                    // Controles centrais
                    Row(
                        modifier = Modifier.align(Alignment.Center),
                        horizontalArrangement = Arrangement.spacedBy(14.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        IconButton(onClick = { detail.prevId?.let(onOpenVideo) }, enabled = detail.prevId != null) {
                            Icon(Icons.Rounded.SkipPrevious, contentDescription = "Anterior", tint = TextMain, modifier = Modifier.size(30.dp))
                        }
                        IconButton(onClick = { mpv.seekRelative(-10.0) }) {
                            Icon(Icons.Rounded.Replay10, contentDescription = "-10s", tint = TextMain, modifier = Modifier.size(30.dp))
                        }
                        val graphite = LocalPalette.current == GraphitePalette
                        val playShape = RoundedCornerShape(7.dp)
                        val playSurface = if (graphite) Modifier
                            .background(Brush.verticalGradient(listOf(GoldHi, Gold)), playShape)
                            .border(1.dp, GoldHi, playShape) else Modifier
                        FilledIconButton(
                            onClick = { mpv.togglePause() },
                            colors = IconButtonDefaults.filledIconButtonColors(
                                containerColor = if (graphite) Color.Transparent else Gold, contentColor = GoldInk,
                            ),
                            modifier = Modifier.size(52.dp).then(playSurface),
                        ) {
                            Icon(
                                if (mpv.paused) Icons.Rounded.PlayArrow else Icons.Rounded.Pause,
                                contentDescription = "Play/Pausa",
                                modifier = Modifier.size(30.dp),
                            )
                        }
                        IconButton(onClick = { mpv.seekRelative(10.0) }) {
                            Icon(Icons.Rounded.Forward10, contentDescription = "+10s", tint = TextMain, modifier = Modifier.size(30.dp))
                        }
                        IconButton(onClick = { detail.nextId?.let(onOpenVideo) }, enabled = detail.nextId != null) {
                            Icon(Icons.Rounded.SkipNext, contentDescription = "Próximo", tint = TextMain, modifier = Modifier.size(30.dp))
                        }
                    }

                    // Barra inferior (tempo + áudio/legenda/velocidade)
                    Column(modifier = Modifier.align(Alignment.BottomCenter).fillMaxWidth()) {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text(fmtSec(mpv.timePos), color = TextMain, fontSize = 11.sp)
                            Slider(
                                value = sliderVal,
                                onValueChange = {
                                    seeking = true
                                    sliderVal = it
                                },
                                onValueChangeFinished = {
                                    seeking = false
                                    if (mpv.duration > 0.0) mpv.seekAbsolute(sliderVal * mpv.duration)
                                },
                                colors = SliderDefaults.colors(
                                    thumbColor = GoldHi,
                                    activeTrackColor = Gold,
                                    inactiveTrackColor = Color.White.copy(alpha = 0.25f),
                                ),
                                modifier = Modifier.weight(1f).padding(horizontal = 6.dp),
                            )
                            Text(fmtSec(mpv.duration), color = TextMain, fontSize = 11.sp)
                        }
                    }
                }
            }
        }

        if (!fullscreen) {
            // Barra de faixas de áudio / legenda / velocidade
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(BgDark)
                    .padding(horizontal = 12.dp, vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Box {
                    TextButton(onClick = { audioMenuOpen = true }) {
                        Text("Áudio", color = GoldHi, fontSize = 12.sp)
                    }
                    DropdownMenu(expanded = audioMenuOpen, onDismissRequest = { audioMenuOpen = false }) {
                        mpv.audioTracks.forEach { tr ->
                            DropdownMenuItem(
                                text = { Text(tr.label, color = if (tr.id == mpv.currentAudioId) Gold else TextMain) },
                                onClick = {
                                    mpv.setAudioTrack(tr.id)
                                    audioMenuOpen = false
                                },
                            )
                        }
                    }
                }

                Box {
                    TextButton(onClick = { subMenuOpen = true }) {
                        Text("Legenda", color = GoldHi, fontSize = 12.sp)
                    }
                    DropdownMenu(expanded = subMenuOpen, onDismissRequest = { subMenuOpen = false }) {
                        DropdownMenuItem(
                            text = { Text("Desativada", color = if (mpv.currentSubId < 0) Gold else TextMain) },
                            onClick = {
                                mpv.setSubTrack(-1)
                                subMenuOpen = false
                            },
                        )
                        mpv.subTracks.forEach { tr ->
                            DropdownMenuItem(
                                text = { Text(tr.label, color = if (tr.id == mpv.currentSubId) Gold else TextMain) },
                                onClick = {
                                    mpv.setSubTrack(tr.id)
                                    subMenuOpen = false
                                },
                            )
                        }
                    }
                }

                TextButton(onClick = onCycleSpeed) {
                    Text(speedLabel, color = GoldHi, fontSize = 12.sp)
                }

                Spacer(Modifier.weight(1f))
                Text(if (detail.localUri != null) "fila local" else "fila na pasta", color = Gold, fontSize = 12.sp, fontWeight = FontWeight.Bold)
            }

            HorizontalDivider(color = Hairline)

            // Fila na pasta com miniaturas (igual ao desktop)
            LazyColumn(
                modifier = Modifier.fillMaxSize(),
                contentPadding = PaddingValues(12.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                if (detail.localUri != null) {
                    items(detail.queue, key = VideoItem::id) { video ->
                        val active = video.id == detail.id
                        LocalVideoRow(video.title, active = active) {
                            if (active) onReplayVideo() else onOpenVideo(video.id)
                        }
                    }
                } else {
                    items(detail.queue.chunked(2)) { pair ->
                        Row(horizontalArrangement = Arrangement.spacedBy(10.dp), modifier = Modifier.fillMaxWidth()) {
                            for (qv in pair) {
                                val active = qv.id == detail.id
                                Box(
                                    modifier = Modifier
                                        .weight(1f)
                                        .aspectRatio(16f / 9f)
                                        .clip(RoundedCornerShape(8.dp))
                                        .background(CardBg)
                                        .border(
                                            width = if (active) 2.dp else 0.dp,
                                            color = if (active) Gold else Color.Transparent,
                                            shape = RoundedCornerShape(8.dp),
                                        )
                                        .clickable { if (active) onReplayVideo() else onOpenVideo(qv.id) },
                                ) {
                                    qv.thumbId?.let { tid ->
                                        AsyncImage(
                                            model = ImageRequest.Builder(LocalContext.current).data(api.thumbUrl(tid)).crossfade(true).build(),
                                            imageLoader = imageLoader,
                                            contentDescription = qv.title,
                                            contentScale = ContentScale.Crop,
                                            modifier = Modifier.fillMaxSize(),
                                        )
                                    }
                                    if (qv.progress > 0.01f) {
                                        LinearProgressIndicator(
                                            progress = { qv.progress },
                                            color = Gold,
                                            trackColor = Hairline,
                                            modifier = Modifier.align(Alignment.BottomCenter).fillMaxWidth().height(3.dp),
                                        )
                                    }
                                }
                            }
                            if (pair.size == 1) Spacer(Modifier.weight(1f))
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun VideoViewport(fullscreen: Boolean, aspect: Float, onClick: () -> Unit, content: @Composable BoxScope.() -> Unit) {
    BoxWithConstraints(Modifier.fillMaxWidth()) {
        val height = if (fullscreen) maxHeight else minOf(maxOf(maxWidth / aspect, 180.dp), maxHeight * 0.73f)
        Box(
            modifier = Modifier.fillMaxWidth().height(height).background(Color.Black).clickable(onClick = onClick),
            content = content,
        )
    }
}
