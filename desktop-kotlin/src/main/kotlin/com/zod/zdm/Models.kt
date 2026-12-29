package com.zod.zdm

import java.nio.file.Files
import java.nio.file.Path
import java.nio.file.Paths

data class SessionInfo(
    val host: String,
    val token: String
) {
    val baseUrl: String get() = "http://$host"
    val uiUrl: String get() = "http://$host/#$token"
}

data class QuickStatus(
    val totalCount: Int,
    val downloadingCount: Int,
    val totalSpeedBytes: Double
) {
    fun formattedSpeed(): String {
        var n = totalSpeedBytes
        val units = arrayOf("B/s", "KB/s", "MB/s", "GB/s")
        var idx = 0
        while (n >= 1024.0 && idx < units.lastIndex) {
            n /= 1024.0
            idx++
        }
        return if (idx == 0) "${n.toLong()} ${units[idx]}" else "%.1f %s".format(n, units[idx])
    }
}

object SessionDiscovery {
    fun defaultDataDir(): Path {
        val os = System.getProperty("os.name").lowercase()
        val home = System.getProperty("user.home")
        return when {
            os.contains("win") -> {
                val appData = System.getenv("APPDATA") ?: home
                Paths.get(appData, "ZDM")
            }
            os.contains("mac") -> Paths.get(home, "Library", "Application Support", "ZDM")
            else -> {
                val xdg = System.getenv("XDG_CONFIG_HOME") ?: Paths.get(home, ".config").toString()
                Paths.get(xdg, "ZDM")
            }
        }
    }

    fun readRunningSession(dataDir: Path = defaultDataDir()): SessionInfo? {
        val running = dataDir.resolve("running")
        if (!Files.isRegularFile(running)) return null
        val content = Files.readString(running).trim()
        val parts = content.split(" ", limit = 2)
        if (parts.size != 2 || !parts[0].startsWith("127.0.0.1:") || parts[1].isBlank()) {
            return null
        }
        return SessionInfo(host = parts[0], token = parts[1])
    }
}
