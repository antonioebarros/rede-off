package off.rede.pirata

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.automirrored.rounded.VolumeOff
import androidx.compose.material.icons.automirrored.rounded.VolumeUp
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.session.MediaController
import androidx.media3.session.SessionToken
import coil.ImageLoader
import coil.compose.AsyncImage
import coil.request.CachePolicy
import coil.request.ImageRequest
import com.google.common.util.concurrent.ListenableFuture
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.roundToInt
import kotlin.math.sin

private data class PirataPalette(
    val bg: Color,
    val surface: Color,
    val pillHover: Color,
    val activeTint: Color,
    val hairline: Color,
    val accent: Color,
    val accentInk: Color,
    val textMain: Color,
    val textDim: Color,
)

private val DefaultPalette = PirataPalette(
    bg = Color(0xFF12151B),
    surface = Color(0xFF181C24),
    pillHover = Color(0xFF1C212B),
    activeTint = Color(0xFF182B31),
    hairline = Color(0xFF1E232C),
    accent = Color(0xFF2BB8C6),
    accentInk = Color(0xFF04161A),
    textMain = Color(0xFFE2E6ED),
    textDim = Color(0xFF8B929A),
)

private val WinampPalette = PirataPalette(
    bg = Color(0xFF232736),
    surface = Color(0xFF000000),
    pillHover = Color(0xFF34394E),
    activeTint = Color(0xFF132C52),
    hairline = Color(0xFF454B66),
    accent = Color(0xFF00E800),
    accentInk = Color(0xFF041404),
    textMain = Color(0xFF00E800),
    textDim = Color(0xFFE8C448),
)

private val GraphitePalette = PirataPalette(
    bg = Color(0xFF1A1C1D),
    surface = Color(0xFF242627),
    pillHover = Color(0xFF35393C),
    activeTint = Color(0xFF303942),
    hairline = Color(0xFF45484A),
    accent = Color(0xFFA6B8C5),
    accentInk = Color(0xFF171B1E),
    textMain = Color(0xFFE1E3E3),
    textDim = Color(0xFFAEB7BD),
)

private enum class PlayerTheme(val key: String, val label: String, val palette: PirataPalette) {
    Default("padrao", "Padrão", DefaultPalette),
    Winamp("winamp", "Winamp", WinampPalette),
    Graphite("grafite", "Calma Grafite", GraphitePalette),
}

private val LocalPalette = staticCompositionLocalOf { DefaultPalette }

private val BgDark: Color @Composable get() = LocalPalette.current.bg
private val SurfaceSoft: Color @Composable get() = LocalPalette.current.surface
private val PillHover: Color @Composable get() = LocalPalette.current.pillHover
private val ActiveTint: Color @Composable get() = LocalPalette.current.activeTint
private val Hairline: Color @Composable get() = LocalPalette.current.hairline
private val Cyan: Color @Composable get() = LocalPalette.current.accent
private val CyanInk: Color @Composable get() = LocalPalette.current.accentInk
private val TextMain: Color @Composable get() = LocalPalette.current.textMain
private val TextDim: Color @Composable get() = LocalPalette.current.textDim

private fun fmtTime(ms: Long): String {
    val total = (ms.coerceAtLeast(0L)) / 1000L
    val h = total / 3600L
    val m = (total % 3600L) / 60L
    val s = total % 60L
    return if (h > 0) "%d:%02d:%02d".format(h, m, s) else "%d:%02d".format(m, s)
}

class MainActivity : ComponentActivity() {
    private var controllerFuture: ListenableFuture<MediaController>? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()

        val api = PirataApi(this)
        val imageLoader = ImageLoader.Builder(this)
            .okHttpClient(PirataHttp.client)
            .build()
        val vaultImageLoader = imageLoader.newBuilder()
            .memoryCachePolicy(CachePolicy.DISABLED)
            .diskCachePolicy(CachePolicy.DISABLED)
            .build()

        val prefs = getSharedPreferences("pirata_prefs", Context.MODE_PRIVATE)

        setContent {
            var theme by remember {
                val savedTheme = prefs.getString("theme", null)
                val fallback = if (prefs.getBoolean("winamp_theme", false)) PlayerTheme.Winamp else PlayerTheme.Default
                mutableStateOf(PlayerTheme.entries.firstOrNull { it.key == savedTheme } ?: fallback)
            }
            val palette = theme.palette
            val baseTypo = Typography()
            val typo = if (theme == PlayerTheme.Winamp) {
                Typography(
                    displayLarge = baseTypo.displayLarge.copy(fontFamily = FontFamily.Monospace),
                    headlineMedium = baseTypo.headlineMedium.copy(fontFamily = FontFamily.Monospace),
                    titleLarge = baseTypo.titleLarge.copy(fontFamily = FontFamily.Monospace),
                    titleMedium = baseTypo.titleMedium.copy(fontFamily = FontFamily.Monospace),
                    bodyLarge = baseTypo.bodyLarge.copy(fontFamily = FontFamily.Monospace),
                    bodyMedium = baseTypo.bodyMedium.copy(fontFamily = FontFamily.Monospace),
                    bodySmall = baseTypo.bodySmall.copy(fontFamily = FontFamily.Monospace),
                    labelLarge = baseTypo.labelLarge.copy(fontFamily = FontFamily.Monospace),
                    labelMedium = baseTypo.labelMedium.copy(fontFamily = FontFamily.Monospace),
                )
            } else {
                baseTypo
            }

            CompositionLocalProvider(LocalPalette provides palette) {
                MaterialTheme(
                    colorScheme = darkColorScheme(
                        primary = palette.accent,
                        background = palette.bg,
                        surface = palette.surface,
                        onBackground = palette.textMain,
                        onSurface = palette.textMain,
                    ),
                    typography = typo,
                ) {
                    var controller by remember { mutableStateOf<MediaController?>(null) }

                    DisposableEffect(Unit) {
                        val token = SessionToken(this@MainActivity, ComponentName(this@MainActivity, PlaybackService::class.java))
                        val future = MediaController.Builder(this@MainActivity, token).buildAsync()
                        controllerFuture = future
                        future.addListener({
                            runCatching { controller = future.get() }
                        }, ContextCompat.getMainExecutor(this@MainActivity))

                        onDispose {
                            MediaController.releaseFuture(future)
                        }
                    }

                    PirataApp(
                        api = api,
                        publicImages = imageLoader,
                        vaultImages = vaultImageLoader,
                        controller = controller,
                        theme = theme,
                        onToggleTheme = {
                            theme = PlayerTheme.entries[(theme.ordinal + 1) % PlayerTheme.entries.size]
                            prefs.edit().putString("theme", theme.key).apply()
                        },
                    )
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun PirataApp(
    api: PirataApi,
    publicImages: ImageLoader,
    vaultImages: ImageLoader,
    controller: MediaController?,
    theme: PlayerTheme,
    onToggleTheme: () -> Unit,
) {
    val scope = rememberCoroutineScope()
    val snackbarHostState = remember { SnackbarHostState() }

    var vaultOpen by remember { mutableStateOf(false) }
    val imageLoader = if (vaultOpen) vaultImages else publicImages
    var showServerDialog by remember { mutableStateOf(false) }
    var showVaultDialog by remember { mutableStateOf(false) }
    var showListSheet by remember { mutableStateOf(false) }

    var queue by remember { mutableStateOf<List<TrackItem>>(emptyList()) }
    var currentIndex by remember { mutableIntStateOf(-1) }
    var isPlaying by remember { mutableStateOf(false) }
    var posMs by remember { mutableLongStateOf(0L) }
    var durMs by remember { mutableLongStateOf(0L) }
    var seeking by remember { mutableStateOf(false) }
    var sliderPos by remember { mutableFloatStateOf(0f) }

    var shuffle by remember { mutableStateOf(false) }
    var repeatMode by remember { mutableIntStateOf(Player.REPEAT_MODE_OFF) }
    val speeds = remember { listOf(1.0f, 1.25f, 1.5f, 0.75f) }
    var speedIdx by remember { mutableIntStateOf(0) }
    var muted by remember { mutableStateOf(false) }

    // Biblioteca & Playlists state
    var artists by remember { mutableStateOf<List<ArtistItem>>(emptyList()) }
    var currentArtist by remember { mutableStateOf<Pair<String, List<AlbumItem>>?>(null) }
    var currentAlbum by remember { mutableStateOf<AlbumDetail?>(null) }
    var searchResults by remember { mutableStateOf<SearchResult?>(null) }
    var playlists by remember { mutableStateOf<List<PlaylistItem>>(emptyList()) }
    var currentPlaylist by remember { mutableStateOf<PlaylistDetail?>(null) }
    var searchText by remember { mutableStateOf("") }
    var activeTab by remember { mutableIntStateOf(1) }

    fun notify(msg: String) {
        scope.launch { snackbarHostState.showSnackbar(msg) }
    }

    fun loadInitial() {
        scope.launch {
            runCatching {
                coroutineScope {
                    val st = async { api.state() }
                    val ar = async { api.artists() }
                    val pl = async { api.playlists() }
                    vaultOpen = st.await().open
                    artists = ar.await()
                    playlists = pl.await()
                }
            }.onFailure {
                notify("Servidor offline (${api.baseUrl}). Toque em ⚙ para ajustar.")
            }
        }
    }

    LaunchedEffect(Unit) { loadInitial() }

    DisposableEffect(controller) {
        val c = controller ?: return@DisposableEffect onDispose {}
        val listener = object : Player.Listener {
            override fun onIsPlayingChanged(playing: Boolean) {
                isPlaying = playing
            }
            override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) {
                currentIndex = c.currentMediaItemIndex
            }
            override fun onShuffleModeEnabledChanged(shuffleModeEnabled: Boolean) {
                shuffle = shuffleModeEnabled
            }
            override fun onRepeatModeChanged(mode: Int) {
                repeatMode = mode
            }
            override fun onPlayerError(error: PlaybackException) {
                if (c.currentMediaItem?.mediaId?.startsWith("local:") == true) {
                    notify("Não foi possível reproduzir este áudio.")
                }
            }
        }
        isPlaying = c.isPlaying
        shuffle = c.shuffleModeEnabled
        repeatMode = c.repeatMode
        if (c.mediaItemCount > 0) currentIndex = c.currentMediaItemIndex
        c.addListener(listener)
        onDispose { c.removeListener(listener) }
    }

    LaunchedEffect(controller, isPlaying) {
        while (true) {
            val c = controller
            if (c != null && !seeking) {
                posMs = c.currentPosition.coerceAtLeast(0L)
                durMs = c.duration.coerceAtLeast(0L)
                sliderPos = if (durMs > 0L) (posMs.toFloat() / durMs.toFloat()).coerceIn(0f, 1f) else 0f
                if (c.mediaItemCount > 0 && currentIndex != c.currentMediaItemIndex) {
                    currentIndex = c.currentMediaItemIndex
                }
            }
            delay(350)
        }
    }

    fun setQueueAndPlay(tracks: List<TrackItem>, index: Int) {
        val c = controller ?: return
        queue = tracks
        val items = tracks.map { tr ->
            val meta = MediaMetadata.Builder()
                .setTitle(tr.title)
                .setArtist(tr.artist)
                .setAlbumTitle(tr.album)
                .apply {
                    if (tr.hasCover && tr.albumId.isNotEmpty()) {
                        setArtworkUri(Uri.parse(api.coverUrl("album", tr.albumId)))
                    }
                }
                .build()
            MediaItem.Builder()
                .setMediaId(tr.id)
                .setUri(tr.localUri ?: Uri.parse(api.streamUrl(tr.id)))
                .setMediaMetadata(meta)
                .build()
        }
        c.setMediaItems(items, index.coerceIn(0, (items.size - 1).coerceAtLeast(0)), 0L)
        c.prepare()
        c.play()
        currentIndex = index
    }

    val currentTrack = queue.getOrNull(currentIndex)

    val screen = LocalConfiguration.current
    val coverSize = minOf(
        ((screen.screenWidthDp - 40) * 0.76f).dp,
        (screen.screenHeightDp - 410).dp.coerceIn(80.dp, 310.dp),
    )

    Scaffold(
        modifier = Modifier.openListOnSwipe { showListSheet = true },
        containerColor = BgDark,
        snackbarHost = { SnackbarHost(snackbarHostState) },
        bottomBar = {
            Box(
                modifier = Modifier.fillMaxWidth().navigationBarsPadding().padding(bottom = 8.dp),
                contentAlignment = Alignment.Center,
            ) {
                FilledTonalButton(
                    onClick = { showListSheet = true },
                    colors = ButtonDefaults.filledTonalButtonColors(containerColor = PillHover, contentColor = TextMain),
                    shape = RoundedCornerShape(10.dp),
                ) {
                    Icon(Icons.Rounded.KeyboardArrowUp, contentDescription = null)
                    Spacer(Modifier.width(4.dp))
                    Text("Lista", fontWeight = FontWeight.Medium)
                }
            }
        },
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .padding(horizontal = 20.dp, vertical = 12.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            // Top bar
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Spacer(Modifier.weight(1f))

                IconButton(onClick = {
                    scope.launch {
                        runCatching { api.rescan() }
                        delay(800)
                        loadInitial()
                        notify("Biblioteca atualizada")
                    }
                }) {
                    Icon(Icons.Rounded.Refresh, contentDescription = "Reescanear", tint = TextDim)
                }

                IconButton(onClick = {
                    if (vaultOpen) {
                        scope.launch {
                            runCatching { api.lock() }
                            loadInitial()
                        }
                    } else {
                        showVaultDialog = true
                    }
                }) {
                    Icon(
                        if (vaultOpen) Icons.Rounded.LockOpen else Icons.Rounded.Lock,
                        contentDescription = "Cofre",
                        tint = if (vaultOpen) Cyan else TextDim,
                    )
                }

                IconButton(onClick = onToggleTheme) {
                    Icon(
                        Icons.Rounded.Palette,
                        contentDescription = "Tema: ${theme.label}. Alternar tema",
                        tint = if (theme == PlayerTheme.Default) TextDim else Cyan,
                    )
                }

                IconButton(onClick = { showServerDialog = true }) {
                    Icon(Icons.Rounded.Settings, contentDescription = "Servidor", tint = TextDim)
                }
            }

            Spacer(Modifier.weight(0.5f))

            // Capa do álbum (Amberol)
            Box(
                modifier = Modifier
                    .size(coverSize)
                    .clip(RoundedCornerShape(14.dp))
                    .background(SurfaceSoft),
                contentAlignment = Alignment.Center,
            ) {
                Text(
                    text = currentTrack?.title?.take(1)?.uppercase() ?: "♫",
                    color = Cyan,
                    fontSize = 64.sp,
                    fontWeight = FontWeight.Bold,
                )
                if (currentTrack != null && currentTrack.hasCover && currentTrack.albumId.isNotEmpty()) {
                    AsyncImage(
                        model = ImageRequest.Builder(LocalContext.current)
                            .data(api.coverUrl("album", currentTrack.albumId))
                            .crossfade(true)
                            .build(),
                        imageLoader = imageLoader,
                        contentDescription = currentTrack.album,
                        contentScale = ContentScale.Crop,
                        modifier = Modifier.fillMaxSize(),
                    )
                }
            }

            Spacer(Modifier.height(16.dp))

            // Visualizador de barras
            WaveformBars(
                playing = isPlaying,
                theme = theme,
                modifier = Modifier
                    .fillMaxWidth()
                    .height(34.dp),
            )

            Spacer(Modifier.height(12.dp))

            // Metadados da faixa
            Text(
                text = currentTrack?.title ?: "Nenhuma faixa tocando",
                color = TextMain,
                fontSize = 19.sp,
                fontWeight = FontWeight.Bold,
                textAlign = TextAlign.Center,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
            )
            Spacer(Modifier.height(4.dp))
            Text(
                text = currentTrack?.artist ?: "Rádio Pirata",
                color = TextDim,
                fontSize = 14.sp,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            Text(
                text = currentTrack?.album ?: "toque em Lista para escolher",
                color = TextDim,
                fontSize = 12.sp,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )

            Spacer(Modifier.height(14.dp))

            // Barra de progresso
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(fmtTime(posMs), color = TextDim, fontSize = 12.sp)
                Slider(
                    value = sliderPos,
                    onValueChange = {
                        seeking = true
                        sliderPos = it
                    },
                    onValueChangeFinished = {
                        seeking = false
                        val c = controller
                        if (c != null && durMs > 0) {
                            c.seekTo((sliderPos * durMs).toLong())
                        }
                    },
                    colors = SliderDefaults.colors(
                        thumbColor = TextMain,
                        activeTrackColor = Cyan,
                        inactiveTrackColor = Hairline,
                    ),
                    modifier = Modifier
                        .weight(1f)
                        .padding(horizontal = 8.dp),
                )
                Text(fmtTime(durMs), color = TextDim, fontSize = 12.sp)
            }

            Spacer(Modifier.height(8.dp))

            // Controles principais de transporte
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceEvenly,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                TransportButton(theme, onClick = {
                    controller?.let { it.shuffleModeEnabled = !it.shuffleModeEnabled }
                }) {
                    Icon(
                        Icons.Rounded.Shuffle,
                        contentDescription = "Aleatório",
                        tint = if (shuffle) Cyan else TextDim,
                    )
                }

                TransportButton(theme, onClick = {
                    controller?.let {
                        if (it.hasPreviousMediaItem()) it.seekToPreviousMediaItem()
                        else it.seekTo(0)
                    }
                }) {
                    Icon(Icons.Rounded.SkipPrevious, contentDescription = "Anterior", tint = TextMain, modifier = Modifier.size(28.dp))
                }

                TransportButton(theme, primary = true, onClick = {
                    controller?.let { if (it.isPlaying) it.pause() else it.play() }
                }) {
                    Icon(
                        if (isPlaying) Icons.Rounded.Pause else Icons.Rounded.PlayArrow,
                        contentDescription = "Tocar/Pausar",
                        tint = CyanInk,
                        modifier = Modifier.size(30.dp),
                    )
                }

                TransportButton(theme, onClick = {
                    controller?.let {
                        if (it.hasNextMediaItem()) it.seekToNextMediaItem()
                    }
                }) {
                    Icon(Icons.Rounded.SkipNext, contentDescription = "Próxima", tint = TextMain, modifier = Modifier.size(28.dp))
                }

                TransportButton(theme, onClick = {
                    controller?.let {
                        val next = when (it.repeatMode) {
                            Player.REPEAT_MODE_OFF -> Player.REPEAT_MODE_ALL
                            Player.REPEAT_MODE_ALL -> Player.REPEAT_MODE_ONE
                            else -> Player.REPEAT_MODE_OFF
                        }
                        it.repeatMode = next
                    }
                }) {
                    Icon(
                        if (repeatMode == Player.REPEAT_MODE_ONE) Icons.Rounded.RepeatOne else Icons.Rounded.Repeat,
                        contentDescription = "Repetir",
                        tint = if (repeatMode != Player.REPEAT_MODE_OFF) Cyan else TextDim,
                    )
                }
            }

            Spacer(Modifier.height(10.dp))

            // Controles secundários (-10s, velocidade, +10s, mudo)
            Row(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                TextButton(onClick = { controller?.let { it.seekTo((it.currentPosition - 10_000L).coerceAtLeast(0L)) } }) {
                    Text("-10s", color = TextDim, fontSize = 13.sp)
                }
                TextButton(onClick = {
                    speedIdx = (speedIdx + 1) % speeds.size
                    controller?.setPlaybackSpeed(speeds[speedIdx])
                }) {
                    val sp = speeds[speedIdx]
                    Text(
                        if (sp == 1.0f) "1x" else "${sp}x",
                        color = if (sp != 1.0f) Cyan else TextDim,
                        fontSize = 13.sp,
                    )
                }
                TextButton(onClick = { controller?.let { it.seekTo(it.currentPosition + 10_000L) } }) {
                    Text("+10s", color = TextDim, fontSize = 13.sp)
                }
                IconButton(onClick = {
                    muted = !muted
                    controller?.volume = if (muted) 0f else 1f
                }) {
                    Icon(
                        if (muted) Icons.AutoMirrored.Rounded.VolumeOff else Icons.AutoMirrored.Rounded.VolumeUp,
                        contentDescription = "Mudo",
                        tint = if (muted) Cyan else TextDim,
                        modifier = Modifier.size(20.dp),
                    )
                }
            }

            Spacer(Modifier.weight(1f))

        }
    }

    if (showListSheet) {
        ModalBottomSheet(
            onDismissRequest = { showListSheet = false },
            containerColor = BgDark,
            contentColor = TextMain,
            sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .fillMaxHeight(0.84f)
                    .padding(horizontal = 16.dp),
            ) {
                if (activeTab != 3) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                    ) {
                        OutlinedTextField(
                            value = searchText,
                            onValueChange = { searchText = it },
                            placeholder = { Text("buscar músicas, álbuns, artistas...", fontSize = 13.sp, color = TextDim) },
                            singleLine = true,
                            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                            keyboardActions = KeyboardActions(onSearch = {
                                scope.launch {
                                    if (searchText.isBlank()) searchResults = null
                                    else runCatching { searchResults = api.search(searchText.trim()) }
                                    activeTab = 1
                                }
                            }),
                            colors = OutlinedTextFieldDefaults.colors(
                                focusedBorderColor = Cyan,
                                unfocusedBorderColor = Hairline,
                                focusedContainerColor = SurfaceSoft,
                                unfocusedContainerColor = SurfaceSoft,
                            ),
                            modifier = Modifier.weight(1f),
                        )
                        Button(
                            onClick = {
                                scope.launch {
                                    if (searchText.isBlank()) searchResults = null
                                    else runCatching { searchResults = api.search(searchText.trim()) }
                                    activeTab = 1
                                }
                            },
                            colors = ButtonDefaults.buttonColors(containerColor = Cyan, contentColor = CyanInk),
                            shape = RoundedCornerShape(10.dp),
                        ) {
                            Text("buscar", fontWeight = FontWeight.Bold)
                        }
                    }

                    Spacer(Modifier.height(10.dp))
                }

                // Abas
                TabRow(
                    selectedTabIndex = activeTab,
                    containerColor = BgDark,
                    contentColor = Cyan,
                    divider = {},
                ) {
                    listOf("Fila", "Biblioteca", "Playlists", "Locais").forEachIndexed { idx, label ->
                        val selected = activeTab == idx
                        Tab(
                            selected = selected,
                            onClick = { activeTab = idx },
                            selectedContentColor = Cyan,
                            unselectedContentColor = TextDim,
                        ) {
                            Box(Modifier.height(48.dp), contentAlignment = Alignment.Center) {
                                Text(label, fontSize = 12.sp, maxLines = 1)
                            }
                        }
                    }
                }

                Spacer(Modifier.height(8.dp))
                HorizontalDivider(color = Hairline)

                when (activeTab) {
                    0 -> { // Fila
                        if (queue.isEmpty()) {
                            Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                                Text("Nenhuma música na fila", color = TextDim)
                            }
                        } else {
                            LazyColumn(modifier = Modifier.fillMaxSize()) {
                                itemsIndexed(queue) { idx, tr ->
                                    val active = idx == currentIndex
                                    Row(
                                        modifier = Modifier
                                            .fillMaxWidth()
                                            .clickable {
                                                controller?.seekTo(idx, 0L)
                                                controller?.play()
                                                currentIndex = idx
                                            }
                                            .background(if (active) ActiveTint else Color.Transparent)
                                            .padding(horizontal = 10.dp, vertical = 12.dp),
                                        verticalAlignment = Alignment.CenterVertically,
                                    ) {
                                        Text("%02d".format(idx + 1), color = if (active) Cyan else TextDim, fontSize = 12.sp, modifier = Modifier.width(28.dp))
                                        Column(Modifier.weight(1f)) {
                                            Text(tr.title, color = if (active) Cyan else TextMain, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                            Text(tr.artist, color = TextDim, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                        }
                                    }
                                    HorizontalDivider(color = Hairline)
                                }
                            }
                        }
                    }

                    1 -> { // Biblioteca
                        val sr = searchResults
                        val alb = currentAlbum
                        val art = currentArtist

                        if (sr != null) {
                            Row(
                                modifier = Modifier.fillMaxWidth().padding(vertical = 8.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                TextButton(onClick = { searchResults = null }) {
                                    Icon(Icons.AutoMirrored.Rounded.ArrowBack, contentDescription = null, modifier = Modifier.size(16.dp))
                                    Spacer(Modifier.width(4.dp))
                                    Text("limpar busca")
                                }
                                Text("busca: \"$searchText\"", color = Cyan, fontSize = 13.sp, fontWeight = FontWeight.Bold)
                            }
                            LazyColumn(modifier = Modifier.fillMaxSize()) {
                                itemsIndexed(sr.artists) { _, a ->
                                    ListRow(title = a.name, sub = "artista", coverUrl = if (a.hasCover) api.coverUrl("artist", a.id) else null, imageLoader = imageLoader) {
                                        searchResults = null
                                        scope.launch { runCatching { currentArtist = api.artist(a.id) } }
                                    }
                                }
                                itemsIndexed(sr.albums) { _, al ->
                                    ListRow(title = al.name, sub = "álbum", coverUrl = if (al.hasCover) api.coverUrl("album", al.id) else null, imageLoader = imageLoader) {
                                        searchResults = null
                                        scope.launch { runCatching { currentAlbum = api.album(al.id) } }
                                    }
                                }
                                itemsIndexed(sr.tracks) { idx, tr ->
                                    ListRow(title = tr.title, sub = tr.artist, coverUrl = null, imageLoader = imageLoader) {
                                        setQueueAndPlay(sr.tracks, idx)
                                        showListSheet = false
                                    }
                                }
                            }
                        } else if (alb != null) {
                            Row(
                                modifier = Modifier.fillMaxWidth().padding(vertical = 6.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                IconButton(onClick = { currentAlbum = null }) {
                                    Icon(Icons.AutoMirrored.Rounded.ArrowBack, contentDescription = "Voltar")
                                }
                                Text("${alb.artist} — ${alb.name}", color = Cyan, fontSize = 13.sp, fontWeight = FontWeight.Bold, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                                Button(
                                    onClick = {
                                        if (alb.tracks.isNotEmpty()) {
                                            setQueueAndPlay(alb.tracks, 0)
                                            showListSheet = false
                                        }
                                    },
                                    colors = ButtonDefaults.buttonColors(containerColor = Cyan, contentColor = CyanInk),
                                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                                ) {
                                    Text("▶ tudo", fontSize = 12.sp, fontWeight = FontWeight.Bold)
                                }
                            }
                            LazyColumn(modifier = Modifier.fillMaxSize()) {
                                itemsIndexed(alb.tracks) { idx, tr ->
                                    Row(
                                        modifier = Modifier
                                            .fillMaxWidth()
                                            .clickable {
                                                setQueueAndPlay(alb.tracks, idx)
                                                showListSheet = false
                                            }
                                            .padding(horizontal = 10.dp, vertical = 12.dp),
                                        verticalAlignment = Alignment.CenterVertically,
                                    ) {
                                        Text("%02d".format(idx + 1), color = TextDim, fontSize = 12.sp, modifier = Modifier.width(28.dp))
                                        Text(tr.title, color = TextMain, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                    }
                                    HorizontalDivider(color = Hairline)
                                }
                            }
                        } else if (art != null) {
                            Row(
                                modifier = Modifier.fillMaxWidth().padding(vertical = 6.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                IconButton(onClick = { currentArtist = null }) {
                                    Icon(Icons.AutoMirrored.Rounded.ArrowBack, contentDescription = "Voltar")
                                }
                                Text(art.first, color = Cyan, fontSize = 14.sp, fontWeight = FontWeight.Bold)
                            }
                            LazyColumn(modifier = Modifier.fillMaxSize()) {
                                itemsIndexed(art.second) { _, al ->
                                    ListRow(
                                        title = al.name,
                                        sub = "${al.tracksCount} faixas",
                                        coverUrl = if (al.hasCover) api.coverUrl("album", al.id) else null,
                                        imageLoader = imageLoader,
                                    ) {
                                        scope.launch { runCatching { currentAlbum = api.album(al.id) } }
                                    }
                                }
                            }
                        } else {
                            LazyColumn(modifier = Modifier.fillMaxSize()) {
                                itemsIndexed(artists) { _, a ->
                                    ListRow(
                                        title = a.name,
                                        sub = "${a.albumsCount} álbuns",
                                        coverUrl = if (a.hasCover) api.coverUrl("artist", a.id) else null,
                                        imageLoader = imageLoader,
                                    ) {
                                        scope.launch { runCatching { currentArtist = api.artist(a.id) } }
                                    }
                                }
                            }
                        }
                    }

                    2 -> { // Playlists
                        val pl = currentPlaylist
                        if (pl != null) {
                            Row(
                                modifier = Modifier.fillMaxWidth().padding(vertical = 6.dp),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                IconButton(onClick = { currentPlaylist = null }) {
                                    Icon(Icons.AutoMirrored.Rounded.ArrowBack, contentDescription = "Voltar")
                                }
                                Text(pl.name, color = Cyan, fontSize = 14.sp, fontWeight = FontWeight.Bold, modifier = Modifier.weight(1f))
                                Button(
                                    onClick = {
                                        if (pl.tracks.isNotEmpty()) {
                                            setQueueAndPlay(pl.tracks, 0)
                                            showListSheet = false
                                        }
                                    },
                                    colors = ButtonDefaults.buttonColors(containerColor = Cyan, contentColor = CyanInk),
                                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                                ) {
                                    Text("▶ tocar", fontSize = 12.sp, fontWeight = FontWeight.Bold)
                                }
                            }
                            LazyColumn(modifier = Modifier.fillMaxSize()) {
                                itemsIndexed(pl.tracks) { idx, tr ->
                                    ListRow(title = tr.title, sub = tr.artist, coverUrl = null, imageLoader = imageLoader) {
                                        setQueueAndPlay(pl.tracks, idx)
                                        showListSheet = false
                                    }
                                }
                            }
                        } else {
                            LazyColumn(modifier = Modifier.fillMaxSize()) {
                                itemsIndexed(playlists) { _, p ->
                                    ListRow(title = p.name, sub = "${p.count} faixas", coverUrl = null, imageLoader = imageLoader) {
                                        scope.launch { runCatching { currentPlaylist = api.playlist(p.id) } }
                                    }
                                }
                            }
                        }
                    }
                    3 -> LocalAudioTab(
                        imageLoader = imageLoader,
                        onPlay = { tracks, index ->
                            if (controller == null) {
                                notify("Aguarde o player iniciar e tente novamente.")
                            } else {
                                setQueueAndPlay(tracks, index)
                                showListSheet = false
                            }
                        },
                    )
                }
            }
        }
    }

    // Diálogo: Servidor
    if (showServerDialog) {
        var urlText by remember { mutableStateOf(api.baseUrl) }
        var invalidUrl by remember { mutableStateOf(false) }
        AlertDialog(
            onDismissRequest = { showServerDialog = false },
            containerColor = SurfaceSoft,
            title = { Text("Servidor Rádio Pirata", color = TextMain) },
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
                    label = { Text("Endereço (ex: http://pirata.lab)") },
                    singleLine = true,
                )
            },
            confirmButton = {
                Button(
                    onClick = {
                        if (api.setServer(urlText)) {
                            showServerDialog = false
                            loadInitial()
                        } else {
                            invalidUrl = true
                        }
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = Cyan, contentColor = CyanInk),
                ) { Text("Salvar") }
            },
            dismissButton = {
                TextButton(onClick = { showServerDialog = false }) { Text("Cancelar", color = TextDim) }
            },
        )
    }

    // Diálogo: Cofre PIN
    if (showVaultDialog) {
        var pinText by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { showVaultDialog = false },
            containerColor = SurfaceSoft,
            title = { Text("Abrir Cofre", color = TextMain) },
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
                            runCatching { api.unlock(pinText) }
                                .onSuccess { loadInitial() }
                                .onFailure { notify("PIN inválido") }
                        }
                    },
                    colors = ButtonDefaults.buttonColors(containerColor = Cyan, contentColor = CyanInk),
                ) { Text("Abrir") }
            },
            dismissButton = {
                TextButton(onClick = { showVaultDialog = false }) { Text("Cancelar", color = TextDim) }
            },
        )
    }
}

@Composable
private fun LocalAudioTab(
    imageLoader: ImageLoader,
    onPlay: (List<TrackItem>, Int) -> Unit,
) {
    val context = LocalContext.current
    val owner = LocalLifecycleOwner.current
    val scope = rememberCoroutineScope()
    val permission = audioLibraryPermission()
    var revision by remember { mutableIntStateOf(0) }
    var hasAccess by remember { mutableStateOf(false) }
    var loading by remember { mutableStateOf(true) }
    var listError by remember { mutableStateOf(false) }
    var pickError by remember { mutableStateOf(false) }
    var tracks by remember { mutableStateOf<List<TrackItem>>(emptyList()) }

    val requestAccess = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {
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
                val track = try {
                    readPickedAudio(context, uri)
                } catch (_: SecurityException) {
                    pickError = true
                    return@launch
                }
                onPlay(listOf(track), 0)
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
        hasAccess = ContextCompat.checkSelfPermission(context, permission) == PackageManager.PERMISSION_GRANTED
        loading = hasAccess
        listError = false
        tracks = emptyList()
        try {
            if (hasAccess) tracks = readLocalAudio(context)
        } catch (_: SecurityException) {
            hasAccess = false
        } catch (_: IllegalArgumentException) {
            listError = true
        } finally {
            loading = false
        }
    }

    Column(Modifier.fillMaxSize()) {
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            TextButton(onClick = { picker.launch("audio/*") }) { Text("Abrir arquivo", color = Cyan) }
            if (hasAccess) {
                TextButton(onClick = { revision++ }) { Text("Atualizar", color = Cyan) }
            }
        }
        if (pickError) Text("Não foi possível abrir o áudio selecionado.", color = TextDim)
        when {
            loading -> CircularProgressIndicator(Modifier.align(Alignment.CenterHorizontally), color = Cyan)
            !hasAccess -> {
                Text("Permita o acesso ao áudio para listar as músicas do celular.", color = TextDim)
                TextButton(onClick = { requestAccess.launch(permission) }) { Text("Permitir acesso", color = Cyan) }
            }
            listError -> Text("Não foi possível listar os áudios do celular.", color = TextDim)
            tracks.isEmpty() -> Text("Nenhum áudio encontrado no celular.", color = TextDim)
            else -> {
                LazyColumn(Modifier.fillMaxSize()) {
                    itemsIndexed(tracks, key = { _, track -> track.id }) { index, track ->
                        ListRow(track.title, track.artist, null, imageLoader) { onPlay(tracks, index) }
                    }
                }
            }
        }
    }
}

@Composable
private fun ListRow(
    title: String,
    sub: String,
    coverUrl: String?,
    imageLoader: ImageLoader,
    onClick: () -> Unit,
) {
    var coverFailed by remember(coverUrl, imageLoader) { mutableStateOf(false) }
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .padding(horizontal = 8.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (coverUrl != null) {
            Box(
                modifier = Modifier
                    .size(44.dp)
                    .clip(RoundedCornerShape(8.dp))
                    .background(SurfaceSoft),
                contentAlignment = Alignment.Center,
            ) {
                Text(title.firstOrNull()?.uppercase() ?: "♫", color = Cyan)
                AsyncImage(
                    model = ImageRequest.Builder(LocalContext.current).data(coverUrl).crossfade(true).build(),
                    imageLoader = imageLoader,
                    contentDescription = null,
                    contentScale = ContentScale.Crop,
                    modifier = Modifier.fillMaxSize(),
                    onSuccess = { coverFailed = false },
                    onError = { coverFailed = true },
                )
            }
            Spacer(Modifier.width(12.dp))
        }
        Column(Modifier.weight(1f)) {
            Text(title, color = TextMain, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            Text(sub, color = TextDim, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (coverFailed) {
                Text("Capa indisponível", color = TextDim, fontSize = 12.sp)
            }
        }
    }
    HorizontalDivider(color = Hairline)
}

@Composable
private fun Modifier.openListOnSwipe(onOpen: () -> Unit): Modifier {
    val open by rememberUpdatedState(onOpen)
    return pointerInput(Unit) {
        val minimumSwipe = 64.dp.toPx()
        var travel = 0f
        detectVerticalDragGestures(
            onDragStart = { travel = 0f },
            onDragEnd = { if (travel <= -minimumSwipe) open() },
        ) { change, dragAmount ->
            change.consume()
            travel += dragAmount
        }
    }
}

@Composable
private fun TransportButton(
    theme: PlayerTheme,
    primary: Boolean = false,
    onClick: () -> Unit,
    content: @Composable () -> Unit,
) {
    if (theme != PlayerTheme.Graphite && !primary) {
        IconButton(onClick = onClick, content = content)
        return
    }
    val size = if (primary) 56.dp else 48.dp
    val interaction = remember { MutableInteractionSource() }
    val pressed by interaction.collectIsPressedAsState()
    val graphite = theme == PlayerTheme.Graphite
    val shape = if (graphite) RoundedCornerShape(6.dp) else CircleShape
    val top = if (primary) Color(0xFFC5CFD6) else Color(0xFF4C5155)
    val bottom = if (primary) Color(0xFF84939F) else Color(0xFF292C2F)
    val finish = if (graphite) {
        Modifier
            .shadow(if (pressed) 0.dp else 4.dp, shape)
            .background(Brush.verticalGradient(if (pressed) listOf(bottom, top) else listOf(top, bottom)), shape)
            .border(1.dp, if (pressed) bottom else top, shape)
    } else {
        Modifier.background(Cyan, shape)
    }

    Box(
        modifier = Modifier
            .size(size)
            .then(finish)
            .clip(shape)
            .clickable(interactionSource = interaction, indication = ripple(), role = Role.Button, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) { content() }
}

@Composable
private fun WaveformBars(playing: Boolean, theme: PlayerTheme, modifier: Modifier = Modifier) {
    val count = 32
    val weights = remember {
        FloatArray(count) { i ->
            (0.54 + 0.36 * sin(PI * (i + 0.5) / count) + 0.10 * cos(i * 0.85)).toFloat()
        }
    }
    var level by remember { mutableFloatStateOf(0f) }

    LaunchedEffect(playing) {
        level = 0f
        if (!playing) {
            return@LaunchedEffect
        }
        while (true) {
            val target = PlaybackService.audioMeter.level
            level += (target - level) * if (target > level) 0.82f else 0.42f
            delay(33)
        }
    }

    val accentColor = Cyan
    Canvas(modifier = modifier) {
        val gap = 4.dp.toPx()
        val barW = ((size.width - gap * (count - 1)) / count).coerceAtLeast(3f)
        val totalW = count * barW + (count - 1) * gap
        val x0 = ((size.width - totalW) / 2f).coerceAtLeast(0f)

        if (theme != PlayerTheme.Default) {
            val graphite = theme == PlayerTheme.Graphite
            val dark = if (graphite) Color(0xFF101213) else Color.Black
            val cold = if (graphite) Color(0xFF879AA5) else Color(0xFF00E800)
            val warm = if (graphite) Color(0xFFC8AB7E) else Color(0xFFF0D000)
            val hot = if (graphite) Color(0xFFE09358) else Color(0xFFF03020)
            val unlit = if (graphite) Color(0xFF22282A) else Color(0xFF0C1C0C)
            drawRect(color = dark)
            val segH = 3.dp.toPx()
            val segGap = 1.dp.toPx()
            val step = segH + segGap
            val maxSegs = ((size.height - 4.dp.toPx()) / step).toInt().coerceAtLeast(1)
            weights.forEachIndexed { i, weight ->
                val lit = (level * weight * maxSegs).roundToInt()
                val x = x0 + i * (barW + gap)
                for (s in 0 until maxSegs) {
                    val y = size.height - 2.dp.toPx() - (s + 1) * step + segGap
                    val col = if (s < lit) {
                        val ratio = (s + 1).toFloat() / maxSegs
                        when {
                            ratio > 0.8f -> hot
                            ratio > 0.52f -> warm
                            else -> cold
                        }
                    } else {
                        unlit
                    }
                    drawRect(color = col, topLeft = Offset(x, y), size = Size(barW, segH))
                }
            }
            if (graphite) {
                val edge = 1.dp.toPx()
                drawLine(Color(0xFF080A0B), Offset.Zero, Offset(size.width, 0f), edge)
                drawLine(Color(0xFF080A0B), Offset.Zero, Offset(0f, size.height), edge)
                drawLine(Color(0xFF515659), Offset(0f, size.height), Offset(size.width, size.height), edge)
                drawLine(Color(0xFF515659), Offset(size.width, 0f), Offset(size.width, size.height), edge)
            }
            return@Canvas
        }

        val dimColor = Color(0xFF185A63)

        weights.forEachIndexed { i, weight ->
            val v = level * weight
            val bh = (v * (size.height - 4f)).coerceAtLeast(4f)
            val x = x0 + i * (barW + gap)
            val y = size.height - bh
            drawRect(
                color = if (v > 0.14f) accentColor else dimColor,
                topLeft = Offset(x, y),
                size = Size(barW, bh),
            )
        }
    }
}
