package off.rede.pirata

import androidx.annotation.OptIn
import androidx.media3.common.Format
import androidx.media3.common.MimeTypes
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.audio.AudioSink
import androidx.media3.exoplayer.audio.ForwardingAudioSink
import java.nio.ByteBuffer

/** Measures decoded audio while delegating the original buffers to Media3. */
@OptIn(UnstableApi::class)
internal class LevelMeterAudioSink(
    sink: AudioSink,
    private val meter: AudioLevelMeter,
) : ForwardingAudioSink(sink) {
    private var pcmFormat: Format? = null
    private var pendingBuffer: ByteBuffer? = null

    override fun configure(inputFormat: Format, specifiedBufferSize: Int, outputChannels: IntArray?) {
        super.configure(inputFormat, specifiedBufferSize, outputChannels)
        pcmFormat = inputFormat.takeIf { it.sampleMimeType == MimeTypes.AUDIO_RAW }
    }

    override fun handleBuffer(buffer: ByteBuffer, presentationTimeUs: Long, encodedAccessUnitCount: Int): Boolean {
        // Media3 can retry the same buffer until the audio output accepts it.
        if (buffer !== pendingBuffer) {
            pendingBuffer = buffer
            pcmFormat?.let {
                meter.queuePcm(buffer, presentationTimeUs, it.sampleRate, it.channelCount, it.pcmEncoding)
            }
        }

        val handled = super.handleBuffer(buffer, presentationTimeUs, encodedAccessUnitCount)
        if (handled) pendingBuffer = null
        return handled
    }

    override fun getCurrentPositionUs(sourceEnded: Boolean): Long {
        val positionUs = super.getCurrentPositionUs(sourceEnded)
        if (positionUs != AudioSink.CURRENT_POSITION_NOT_SET) meter.updatePosition(positionUs)
        return positionUs
    }

    override fun flush() {
        super.flush()
        pendingBuffer = null
        meter.reset()
    }

    override fun reset() {
        super.reset()
        pcmFormat = null
        pendingBuffer = null
        meter.reset()
    }
}
