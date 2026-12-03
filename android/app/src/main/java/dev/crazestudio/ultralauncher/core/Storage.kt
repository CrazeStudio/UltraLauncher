package dev.crazestudio.ultralauncher.core

import android.content.Context
import java.io.File

/** On-device folder layout. Everything lives under the app's private files directory. */
class Storage(context: Context) {
    val root: File = File(context.filesDir, "ultralauncher").apply { mkdirs() }
    val versions: File = File(root, "versions").apply { mkdirs() }
    val libraries: File = File(root, "libraries").apply { mkdirs() }
    val assets: File = File(root, "assets").apply { mkdirs() }
    val instances: File = File(root, "instances").apply { mkdirs() }
    val cacheDir: File = File(root, "cache").apply { mkdirs() }
    val settingsFile: File = File(root, "settings.json")
    val instancesFile: File = File(root, "instances.json")
}
