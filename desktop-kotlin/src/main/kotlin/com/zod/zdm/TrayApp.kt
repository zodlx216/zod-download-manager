package com.zod.zdm

import java.awt.Color
import java.awt.Graphics2D
import java.awt.MenuItem
import java.awt.PopupMenu
import java.awt.RenderingHints
import java.awt.SystemTray
import java.awt.Toolkit
import java.awt.TrayIcon
import java.awt.datatransfer.DataFlavor
import java.awt.image.BufferedImage
import javax.swing.JOptionPane
import javax.swing.SwingUtilities
import javax.swing.Timer

/**
 * ZDM Desktop Companion (Kotlin / JVM)
 * Provides a native OS system tray icon, live speed tooltip, clipboard quick-add,
 * and one-click control over the local ZDM daemon.
 */
fun main() {
    val session = SessionDiscovery.readRunningSession()
    if (session == null) {
        System.err.println("ZDM daemon is not running (no active session found in ${SessionDiscovery.defaultDataDir()}).")
        return
    }
    val client = ZdmApiClient(session)

    if (!SystemTray.isSupported()) {
        val status = client.fetchQuickStatus()
        println("ZDM Active | Downloads: ${status.totalCount} | Downloading: ${status.downloadingCount} | Speed: ${status.formattedSpeed()}")
        return
    }

    SwingUtilities.invokeLater {
        val tray = SystemTray.getSystemTray()
        val menu = PopupMenu()

        val statusItem = MenuItem("ZDM: Connecting…").apply { isEnabled = false }
        val openUi = MenuItem("Open ZDM Window").apply {
            addActionListener { runCatching { client.showWebUi() } }
        }
        val quickAdd = MenuItem("Quick Add URL…").apply {
            addActionListener { promptAddUrl(client) }
        }
        val basket = FloatingBasket(client)
        val toggleBasket = MenuItem("Toggle Drop Basket").apply {
            addActionListener { basket.isVisible = !basket.isVisible }
        }
        val clearDone = MenuItem("Clear Completed").apply {
            addActionListener { runCatching { client.clearCompleted() } }
        }
        val exitAll = MenuItem("Exit ZDM").apply {
            addActionListener {
                runCatching { client.exitDaemon() }
                System.exit(0)
            }
        }

        menu.add(statusItem)
        menu.addSeparator()
        menu.add(openUi)
        menu.add(quickAdd)
        menu.add(toggleBasket)
        menu.add(clearDone)
        menu.addSeparator()
        menu.add(exitAll)

        val icon = TrayIcon(createTrayBadge(), "ZOD Download Manager", menu).apply {
            isImageAutoSize = true
            addActionListener { runCatching { client.showWebUi() } }
        }
        tray.add(icon)

        Timer(1500) {
            runCatching { client.fetchQuickStatus() }
                .onSuccess { st ->
                    val label = "${st.downloadingCount} active · ${st.formattedSpeed()} (${st.totalCount} total)"
                    statusItem.label = label
                    icon.toolTip = "ZOD Download Manager — $label"
                    if (basket.isVisible) basket.updateSpeed(st.formattedSpeed())
                }
                .onFailure {
                    statusItem.label = "ZDM Offline"
                    icon.toolTip = "ZOD Download Manager — Offline"
                }
        }.start()
    }
}

private fun promptAddUrl(client: ZdmApiClient) {
    val clipboard = runCatching {
        Toolkit.getDefaultToolkit().systemClipboard.getData(DataFlavor.stringFlavor) as? String
    }.getOrNull()?.trim().orEmpty()
    val defaultUrl = if (clipboard.startsWith("http://") || clipboard.startsWith("https://")) clipboard else ""

    val input = JOptionPane.showInputDialog(
        null,
        "Enter HTTP/HTTPS link to download with ZDM:",
        "ZDM Quick Add",
        JOptionPane.PLAIN_MESSAGE,
        null,
        null,
        defaultUrl
    ) as? String ?: return

    val url = input.trim()
    if (url.isEmpty()) return
    runCatching { client.addUrl(url) }.onFailure { err ->
        JOptionPane.showMessageDialog(null, err.message, "ZDM Error", JOptionPane.ERROR_MESSAGE)
    }
}

private fun createTrayBadge(): BufferedImage {
    val img = BufferedImage(32, 32, BufferedImage.TYPE_INT_ARGB)
    val g: Graphics2D = img.createGraphics()
    g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON)
    g.color = Color(0x80, 0x3C, 0xFF)
    g.fillRoundRect(2, 2, 28, 28, 8, 8)
    g.color = Color.WHITE
    g.fillRect(14, 7, 4, 11)
    g.fillPolygon(intArrayOf(9, 23, 16), intArrayOf(16, 16, 25), 3)
    g.dispose()
    return img
}
