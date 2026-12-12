package off.rede.pirata

import androidx.media3.common.C
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.log10
import kotlin.math.max
import kotlin.math.pow

/** Holds short RMS readings on the playback thread. The UI reads only [level]. */
internal class AudioLevelMeter {
    private data class Reading(val startUs: Long, val endUs: Long, val decibels: Double)

    private val readings = ArrayDeque<Reading>()
    private var current: Reading? = null
    private var reference = -12.0
    private var previousPositionUs: Long? = null

    @Volatile
    var level: Float = 0f
        private set

    fun reset() {
        readings.clear()
        current = null
        reference = -12.0
        previousPositionUs = null
        level = 0f
    }

    fun queuePcm(buffer: ByteBuffer, timeUs: Long, sampleRate: Int, channels: Int, encoding: Int) {
        val bytesPerSample = when (encoding) {
            C.ENCODING_PCM_8BIT -> 1
            C.ENCODING_PCM_16BIT, C.ENCODING_PCM_16BIT_BIG_ENDIAN -> 2
            C.ENCODING_PCM_24BIT, C.ENCODING_PCM_24BIT_BIG_ENDIAN -> 3
            C.ENCODING_PCM_32BIT, C.ENCODING_PCM_32BIT_BIG_ENDIAN, C.ENCODING_PCM_FLOAT -> 4
            else -> return
        }
        if (sampleRate <= 0 || channels <= 0) return

        val pcm = buffer.asReadOnlyBuffer().order(ByteOrder.LITTLE_ENDIAN)
        val bytesPerFrame = bytesPerSample * channels
        val framesPerWindow = max(1, sampleRate / 50)
        var framesRead = 0L
        while (pcm.remaining() >= bytesPerFrame) {
            val frames = minOf(framesPerWindow, pcm.remaining() / bytesPerFrame)
            val samples = frames * channels
            var energy = 0.0
            repeat(samples) {
                val value = pcm.readNormalized(encoding)
                energy += value * value
            }
            val startUs = timeUs + framesRead * 1_000_000L / sampleRate
            framesRead += frames
            val endUs = timeUs + framesRead * 1_000_000L / sampleRate
            if (readings.size == 512) readings.removeFirst()
            readings.addLast(Reading(startUs, endUs, 10.0 * log10(energy / samples)))
        }
    }

    fun updatePosition(positionUs: Long) {
        var peak = Double.NEGATIVE_INFINITY
        while (readings.isNotEmpty() && readings.first().startUs <= positionUs) {
            val reading = readings.removeFirst()
            current = reading
            if (reading.endUs >= positionUs - 35_000L) peak = max(peak, reading.decibels)
        }
        val reading = current
        if (reading == null || positionUs !in reading.startUs..(reading.endUs + 35_000L)) {
            level = 0f
            return
        }

        val decibels = max(peak, reading.decibels)
        val elapsedSeconds = previousPositionUs?.let { (positionUs - it).coerceIn(0L, 100_000L) / 1_000_000.0 } ?: 0.0
        previousPositionUs = positionUs
        reference = maxOf(-24.0, reference - 1.6 * elapsedSeconds, decibels)
        level = if (decibels <= -60.0 || !decibels.isFinite()) {
            0f
        } else {
            val absolute = minOf(1.0, 1.25 * 10.0.pow(decibels / 26.0))
            val relative = 10.0.pow((decibels - reference) / 16.0)
            (0.65 * absolute + 0.35 * relative).toFloat()
        }
    }

    private fun ByteBuffer.readNormalized(encoding: Int): Double = when (encoding) {
        C.ENCODING_PCM_8BIT -> ((get().toInt() and 0xff) - 128) / 128.0
        C.ENCODING_PCM_16BIT -> short / 32768.0
        C.ENCODING_PCM_16BIT_BIG_ENDIAN -> java.lang.Short.reverseBytes(short) / 32768.0
        C.ENCODING_PCM_24BIT, C.ENCODING_PCM_24BIT_BIG_ENDIAN -> {
            val a = get().toInt()
            val b = get().toInt() and 0xff
            val c = get().toInt()
            val value = if (encoding == C.ENCODING_PCM_24BIT) {
                (c shl 16) or (b shl 8) or (a and 0xff)
            } else {
                (a shl 16) or (b shl 8) or (c and 0xff)
            }
            value / 8388608.0
        }
        C.ENCODING_PCM_32BIT -> int / 2147483648.0
        C.ENCODING_PCM_32BIT_BIG_ENDIAN -> Integer.reverseBytes(int) / 2147483648.0
        C.ENCODING_PCM_FLOAT -> float.toDouble().let { if (it.isFinite()) it.coerceIn(-1.0, 1.0) else 0.0 }
        else -> 0.0
    }
}
