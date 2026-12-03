package dev.crazestudio.ultralauncher.core

import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.IOException
import java.util.zip.ZipInputStream

const val MANIFEST_URL = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
const val ASSET_URL = "https://resources.download.minecraft.net"
private const val OS_NAME = "linux"
private const val MANIFEST_MAX_AGE_MS = 30 * 60 * 1000L

data class VersionEntry(val id: String, val type: String, val url: String, val releaseTime: String)

data class VersionFiles(
    val id: String,
    val meta: JSONObject,
    val clientJar: File,
    val libraries: List<File>,
    val natives: File,
    val assetIndexId: String,
)

object Mojang {

    /** Manifest is cached for 30 minutes. If the network fails, the stale cache is used. */
    fun loadManifest(storage: Storage): List<VersionEntry> {
        val cache = File(storage.cacheDir, "version_manifest_v2.json")
        val fresh = cache.exists() && System.currentTimeMillis() - cache.lastModified() < MANIFEST_MAX_AGE_MS
        val raw = try {
            if (fresh) {
                cache.readText()
            } else {
                Net.get(MANIFEST_URL).also { cache.writeBytes(it) }.decodeToString()
            }
        } catch (e: IOException) {
            if (cache.exists()) cache.readText() else throw e
        }
        val arr = JSONObject(raw).getJSONArray("versions")
        return List(arr.length()) { i ->
            val o = arr.getJSONObject(i)
            VersionEntry(o.getString("id"), o.getString("type"), o.getString("url"), o.getString("releaseTime"))
        }
    }

    private fun osMatches(os: JSONObject): Boolean {
        if (os.has("name") && os.getString("name") != OS_NAME) return false
        if (os.optString("arch") == "x86") return false
        return true
    }

    /** Mojang rule lists: no rules means allowed; otherwise the last matching rule wins. */
    fun rulesAllow(rules: JSONArray?, features: Map<String, Boolean> = emptyMap()): Boolean {
        if (rules == null || rules.length() == 0) return true
        var allowed = false
        for (i in 0 until rules.length()) {
            val rule = rules.getJSONObject(i)
            val os = rule.optJSONObject("os")
            if (os != null && !osMatches(os)) continue
            val wanted = rule.optJSONObject("features")
            if (wanted != null && wanted.keys().asSequence().any { key ->
                    (features[key] ?: false) != wanted.getBoolean(key)
                }
            ) continue
            allowed = rule.getString("action") == "allow"
        }
        return allowed
    }

    /** 'group:artifact:version[:classifier]' -> relative path inside the libraries folder. */
    fun artifactPath(name: String): String {
        val p = name.split(":")
        val classifier = if (p.size > 3) "-${p[3]}" else ""
        return "${p[0].replace('.', '/')}/${p[1]}/${p[2]}/${p[1]}-${p[2]}$classifier.jar"
    }

    /** Modern split natives: linux on x86_64, linux-arm64 on ARM devices. */
    private fun isNativeForDevice(name: String): Boolean {
        val suffix = name.substringAfter(":natives-", "")
        val arm = System.getProperty("os.arch")?.contains("aarch64") == true
        return if (arm) suffix == "linux-arm64" else suffix == OS_NAME
    }

    private fun jobFrom(obj: JSONObject, dest: File) = DownloadJob(
        url = obj.getString("url"),
        dest = dest,
        sha1 = obj.optString("sha1").ifEmpty { null },
        size = obj.optLong("size").takeIf { it > 0 },
    )

    private fun extractNatives(jar: File, dest: File) {
        val base = dest.canonicalPath + File.separator
        ZipInputStream(jar.inputStream().buffered()).use { zip ->
            while (true) {
                val entry = zip.nextEntry ?: break
                val name = entry.name
                val target = File(dest, name)
                val inside = target.canonicalPath.startsWith(base)
                if (!entry.isDirectory && inside && !name.startsWith("META-INF")) {
                    target.parentFile?.mkdirs()
                    target.outputStream().use { zip.copyTo(it) }
                }
                zip.closeEntry()
            }
        }
    }

    /**
     * Downloads and prepares everything needed to run [versionId]. Already-valid files are skipped.
     * Call from a background coroutine.
     */
    suspend fun install(
        storage: Storage,
        versionId: String,
        progress: (message: String, fraction: Float?) -> Unit,
    ): VersionFiles {
        val vdir = File(storage.versions, versionId).apply { mkdirs() }
        val metaFile = File(vdir, "$versionId.json")
        if (!metaFile.exists()) {
            progress("Fetching metadata for $versionId", null)
            val entry = loadManifest(storage).firstOrNull { it.id == versionId }
                ?: throw IOException("Unknown Minecraft version: $versionId")
            metaFile.writeBytes(Net.get(entry.url))
        }
        val meta = JSONObject(metaFile.readText())

        val clientJar = File(vdir, "$versionId.jar")
        progress("Checking client", null)
        Net.ensureFile(jobFrom(meta.getJSONObject("downloads").getJSONObject("client"), clientJar))

        val jobs = LinkedHashMap<String, DownloadJob>()
        val libraries = mutableListOf<File>()
        val nativeJars = mutableListOf<JSONObject>()
        val libs = meta.getJSONArray("libraries")
        for (i in 0 until libs.length()) {
            val lib = libs.getJSONObject(i)
            if (!rulesAllow(lib.optJSONArray("rules"))) continue
            val name = lib.getString("name")
            val downloads = lib.optJSONObject("downloads")
            var artifact: JSONObject? = downloads?.optJSONObject("artifact")

            if (name.contains(":natives-")) {
                // Modern split natives are native-only jars, never on the classpath.
                if (isNativeForDevice(name) && artifact != null) nativeJars += artifact
                artifact = null
            } else if (lib.has("natives")) {
                // Legacy: main jar is on the classpath, the classifier jar is extracted.
                val classifier = lib.getJSONObject("natives").optString(OS_NAME)
                if (classifier.isNotEmpty()) {
                    downloads?.optJSONObject("classifiers")
                        ?.optJSONObject(classifier.replace("\${arch}", "64"))
                        ?.let { nativeJars += it }
                }
            }

            if (artifact == null && lib.has("url") && !name.contains(":natives-")) {
                // Very old libraries only carry a repository URL.
                val path = artifactPath(name)
                artifact = JSONObject().put("path", path).put("url", lib.getString("url") + path)
            }
            if (artifact != null) {
                val rel = artifact.getString("path")
                val dest = File(storage.libraries, rel)
                jobs[rel] = jobFrom(artifact, dest)
                libraries += dest
            }
        }
        for (native in nativeJars) {
            val rel = native.getString("path")
            jobs[rel] = jobFrom(native, File(storage.libraries, rel))
        }

        progress("Downloading ${jobs.size} libraries", 0f)
        Net.downloadAll(jobs.values.toList(), parallel = 8) { done, total ->
            progress("Libraries $done/$total", done.toFloat() / total)
        }

        val natives = File(vdir, "natives").apply { mkdirs() }
        for (native in nativeJars) {
            extractNatives(File(storage.libraries, native.getString("path")), natives)
        }

        val index = meta.getJSONObject("assetIndex")
        val indexFile = File(storage.assets, "indexes/${index.getString("id")}.json")
        Net.ensureFile(jobFrom(index, indexFile))
        val objects = JSONObject(indexFile.readText()).getJSONObject("objects")
        val assetJobs = LinkedHashMap<String, DownloadJob>()
        objects.keys().forEach { key ->
            val o = objects.getJSONObject(key)
            val hash = o.getString("hash")
            val prefix = hash.substring(0, 2)
            assetJobs[hash] = DownloadJob(
                url = "$ASSET_URL/$prefix/$hash",
                dest = File(storage.assets, "objects/$prefix/$hash"),
                sha1 = hash,
                size = o.optLong("size").takeIf { it > 0 },
            )
        }

        progress("Downloading ${assetJobs.size} assets", 0f)
        Net.downloadAll(assetJobs.values.toList(), parallel = 16) { done, total ->
            progress("Assets $done/$total", done.toFloat() / total)
        }

        progress("$versionId is ready", 1f)
        return VersionFiles(versionId, meta, clientJar, libraries, natives, index.getString("id"))
    }
}
