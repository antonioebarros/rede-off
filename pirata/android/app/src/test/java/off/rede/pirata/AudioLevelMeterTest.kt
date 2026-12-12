package off.rede.pirata

import androidx.media3.common.C
import java.nio.ByteBuffer
import java.nio.ByteOrder
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class AudioLevelMeterTest {
    @Test
    fun queuedAudioFollowsPlaybackTimeAndReturnsToSilence() {
        val meter = AudioLevelMeter()
        val timeUs = 1_000_000L
        meter.queuePcm(stereoPcm(0), timeUs, 48000, 2, C.ENCODING_PCM_16BIT)
        meter.queuePcm(stereoPcm(600), timeUs + 20_000L, 48000, 2, C.ENCODING_PCM_16BIT)
        meter.queuePcm(stereoPcm(25000), timeUs + 40_000L, 48000, 2, C.ENCODING_PCM_16BIT)
        meter.queuePcm(stereoPcm(0), timeUs + 60_000L, 48000, 2, C.ENCODING_PCM_16BIT)

        meter.updatePosition(timeUs - 10_000L)
        assertEquals(0f, meter.level, 0f)
        meter.updatePosition(timeUs)
        assertEquals(0f, meter.level, 0f)
        meter.updatePosition(timeUs + 20_000L)
        val quiet = meter.level
        assertTrue(quiet in 0.01f..0.30f)
        meter.updatePosition(timeUs + 40_000L)
        assertTrue(meter.level > 0.80f)
        meter.updatePosition(timeUs + 100_000L)
        assertEquals(0f, meter.level, 0f)
    }

    @Test
    fun readingPcmPreservesTheBufferAndResetDropsQueuedAudio() {
        val meter = AudioLevelMeter()
        val pcm = stereoPcm(24000)
        pcm.position(4)
        val limit = pcm.limit()

        meter.queuePcm(pcm, 500_000L, 48000, 2, C.ENCODING_PCM_16BIT)
        assertEquals(4, pcm.position())
        assertEquals(limit, pcm.limit())
        meter.updatePosition(500_000L)
        assertTrue(meter.level > 0.8f)

        meter.queuePcm(pcm, 900_000L, 48000, 2, C.ENCODING_PCM_16BIT)
        meter.reset()
        meter.updatePosition(900_000L)
        assertEquals(0f, meter.level, 0f)
    }

    private fun stereoPcm(amplitude: Int): ByteBuffer =
        ByteBuffer.allocate(960 * 4).order(ByteOrder.LITTLE_ENDIAN).apply {
            repeat(960) {
                putShort(amplitude.toShort())
                putShort((-amplitude).toShort())
            }
            flip()
        }
}
