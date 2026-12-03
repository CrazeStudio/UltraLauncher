package dev.crazestudio.ultralauncher.core

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withContext
import java.io.File
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

data class DownloadJob(val url: String, val dest: File, val sha1: String?, val size: Long?)

object Net {
    private const val USER_AGENT = "UltraLauncher/1.0 (Android)"

    /** Blocking GET with three attempts and backoff. Call from a background thread only. */
    fun get(url: String): ByteArray {
        var last: IOException? = null
        for (attempt in 1..3) {
            val conn = URL(url).openConnection() as HttpURLConnection
            try {
                conn.setRequestProperty("User-Agent", USER_AGENT)
                conn.connectTimeout = 15_000
                conn.readTimeout = 30_000
                return conn.inputStream.use { it.readBytes() }
            } catch (e: IOException) {
                last = e
                Thread.sleep(1500L * attempt)
            } finally {
                conn.disconnect()
            }
        }
        throw IOException("Could not fetch $url: ${last?.message}")
    }

    fun sha1Hex(bytes: ByteArray): String = hex(MessageDigest.getInstance("SHA-1").digest(bytes))

    fun sha1Hex(file: File): String {
        val md = MessageDigest.getInstance("SHA-1")
        file.inputStream().use { input ->
            val buf = ByteArray(1 shl 16)
            while (true) {
                val n = input.read(buf)
                if (n < 0) break
                md.update(buf, 0, n)
            }
        }
        return hex(md.digest())
    }

    private fun hex(bytes: ByteArray): String = bytes.joinToString("") { "%02x".format(it) }

    /**
     * Downloads a job unless a valid copy already exists. When the expected size is known it is
     * compared instead of hashing the whole file, which keeps repeat launches fast.
     */
    fun ensureFile(job: DownloadJob): Boolean {
        val dest = job.dest
        if (dest.exists()) {
            val fresh = if (job.size != null) dest.length() == job.size
            else job.sha1 != null && sha1Hex(dest) == job.sha1
            if (fresh) return false
        }
        val bytes = get(job.url)
        if (job.sha1 != null && sha1Hex(bytes) != job.sha1) {
            throw IOException("Checksum mismatch: ${job.url}")
        }
        dest.parentFile?.mkdirs()
        val partial = File(dest.parentFile, dest.name + ".part")
        partial.writeBytes(bytes)
        if (!partial.renameTo(dest)) {
            dest.delete()
            partial.renameTo(dest)
        }
        return true
    }

    /** Runs jobs with at most [parallel] in flight. [onProgress] receives (done, total). */
    suspend fun downloadAll(
        jobs: List<DownloadJob>,
        parallel: Int,
        onProgress: (done: Int, total: Int) -> Unit,
    ) {
        withContext(Dispatchers.IO) {
            val gate = Semaphore(parallel)
            val lock = Any()
            val total = jobs.size
            var done = 0
            coroutineScope {
                jobs.map { job ->
                    async {
                        gate.withPermit { ensureFile(job) }
                        val finished = synchronized(lock) { ++done }
                        onProgress(finished, total)
                    }
                }.awaitAll()
            }
        }
    }
}
