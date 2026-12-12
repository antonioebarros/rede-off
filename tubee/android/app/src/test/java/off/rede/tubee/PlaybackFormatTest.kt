package off.rede.tubee

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class PlaybackFormatTest {
    @Test
    fun watchedVideoStartsFromBeginning() {
        assertEquals(0.0, resumePosition(true, 98.0, 100.0), 0.0)
        assertEquals(0.0, resumePosition(false, 95.0, 100.0), 0.0)
        assertEquals(24.0, resumePosition(false, 24.0, 100.0), 0.0)
    }

    @Test
    fun displayAspectRespectsRotationMetadata() {
        assertEquals(16f / 9f, videoAspect(1920, 1080, 0)!!, 0.001f)
        assertEquals(9f / 16f, videoAspect(1080, 1920, 0)!!, 0.001f)
        assertEquals(9f / 16f, videoAspect(1920, 1080, 90)!!, 0.001f)
        assertEquals(9f / 16f, videoAspect(1920, 1080, 270)!!, 0.001f)
        assertEquals(16f / 9f, videoAspect(1080, 1920, 90)!!, 0.001f)
        assertNull(videoAspect(0, 1080, 0))
    }
}
