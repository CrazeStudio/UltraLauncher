package dev.crazestudio.ultralauncher.core

import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.UUID

data class Account(val name: String, val uuid: String) {
    companion object {
        private val VALID = Regex("[A-Za-z0-9_]{3,16}")

        /** Offline UUID, computed the same way Minecraft does for offline-mode players. */
        fun offline(name: String): Account {
            val clean = name.trim()
            require(VALID.matches(clean)) { "Username must be 3-16 letters, digits or _" }
            return Account(clean, UUID.nameUUIDFromBytes("OfflinePlayer:$clean".toByteArray()).toString())
        }
    }
}

/**
 * Starts a Java executable the user has configured. The app does not bundle a JRE or a graphics
 * renderer, so on a stock phone this only works if a runnable Java binary exists at that path.
 */
class ProcessRuntime(private val exe: String) {
    val available: Boolean
        get() = exe.isNotBlank() && File(exe).let { it.isFile && it.canExecute() }

    fun launch(command: List<String>, workDir: File, log: File) {
        workDir.mkdirs()
        ProcessBuilder(command)
            .directory(workDir)
            .redirectErrorStream(true)
            .redirectOutput(log)
            .start()
    }
}

private fun substitute(text: String, values: Map<String, String>): String =
    values.entries.fold(text) { acc, (key, value) -> acc.replace("\${$key}", value) }

private fun expand(entries: JSONArray?, values: Map<String, String>): List<String> {
    val out = mutableListOf<String>()
    if (entries == null) return out
    for (i in 0 until entries.length()) {
        val item = entries.get(i)
        if (item is String) {
            out += substitute(item, values)
            continue
        }
        val obj = item as JSONObject
        if (!Mojang.rulesAllow(obj.optJSONArray("rules"))) continue
        val value = obj.get("value")
        val list = if (value is JSONArray) (0 until value.length()).map { value.getString(it) }
        else listOf(value.toString())
        list.forEach { out += substitute(it, values) }
    }
    return out
}

/** Builds the java command line for an installed version. Same logic as the desktop launcher. */
fun buildCommand(
    vf: VersionFiles,
    gameDir: File,
    account: Account,
    settings: AppSettings,
    javaExe: String,
): List<String> {
    val classpath = (vf.libraries + vf.clientJar).joinToString(":") { it.absolutePath }
    val values = mapOf(
        "auth_player_name" to account.name,
        "auth_uuid" to account.uuid,
        "auth_access_token" to "0",
        "auth_xuid" to "0",
        "clientid" to "0",
        "user_type" to "legacy",
        "version_name" to vf.id,
        "version_type" to vf.meta.optString("type", "release"),
        "game_directory" to gameDir.absolutePath,
        "assets_root" to File(gameDir.parentFile?.parentFile, "assets").absolutePath,
        "assets_index_name" to vf.assetIndexId,
        "natives_directory" to vf.natives.absolutePath,
        "library_directory" to "",
        "classpath_separator" to ":",
        "classpath" to classpath,
        "launcher_name" to "UltraLauncher",
        "launcher_version" to "1.0.0",
        "resolution_width" to "854",
        "resolution_height" to "480",
        "user_properties" to "{}",
    )

    val jvm: List<String>
    val game: List<String>
    if (vf.meta.has("arguments")) {
        val args = vf.meta.getJSONObject("arguments")
        jvm = expand(args.optJSONArray("jvm"), values)
        game = expand(args.optJSONArray("game"), values)
    } else {
        jvm = listOf("-Djava.library.path=${vf.natives.absolutePath}", "-cp", classpath)
        game = substitute(vf.meta.optString("minecraftArguments"), values)
            .split(" ").filter { it.isNotBlank() }
    }

    return buildList {
        add(javaExe)
        add("-Xmx${settings.memoryMb}M")
        addAll(settings.jvmArgs.split(" ").filter { it.isNotBlank() })
        addAll(jvm)
        add(vf.meta.getString("mainClass"))
        addAll(game)
    }
}
