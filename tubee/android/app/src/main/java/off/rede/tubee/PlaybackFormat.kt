package off.rede.tubee

internal fun resumePosition(watched: Boolean, position: Double, duration: Double): Double {
    if (watched || !position.isFinite() || position <= 0.0) return 0.0
    if (duration.isFinite() && duration > 0.0 && position / duration >= 0.90) return 0.0
    return position
}

internal fun videoAspect(width: Int, height: Int, rotation: Int): Float? {
    if (width <= 0 || height <= 0) return null
    return if (rotation % 180 == 0) width.toFloat() / height else height.toFloat() / width
}
