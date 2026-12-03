package dev.crazestudio.ultralauncher.core

import org.json.JSONObject
import java.io.File

data class AppSettings(
    val username: String = "Player",
    val javaPath: String = "",
    val memoryMb: Int = 2048,
    val jvmArgs: String = "",
) {
    fun save(file: File) {
        file.writeText(
            JSONObject()
                .put("username", username)
                .put("javaPath", javaPath)
                .put("memoryMb", memoryMb)
                .put("jvmArgs", jvmArgs)
                .toString(2),
        )
    }

    companion object {
        fun load(file: File): AppSettings = try {
            val o = JSONObject(file.readText())
            AppSettings(
                username = o.optString("username", "Player"),
                javaPath = o.optString("javaPath", ""),
                memoryMb = o.optInt("memoryMb", 2048),
                jvmArgs = o.optString("jvmArgs", ""),
            )
        } catch (e: Exception) {
            AppSettings()
        }
    }
}
