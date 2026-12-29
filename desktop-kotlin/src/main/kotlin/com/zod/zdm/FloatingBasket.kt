package com.zod.zdm

import java.awt.Color
import java.awt.Cursor
import java.awt.Font
import java.awt.Point
import java.awt.datatransfer.DataFlavor
import java.awt.dnd.DnDConstants
import java.awt.dnd.DropTarget
import java.awt.dnd.DropTargetAdapter
import java.awt.dnd.DropTargetDropEvent
import java.awt.event.MouseAdapter
import java.awt.event.MouseEvent
import javax.swing.BorderFactory
import javax.swing.JLabel
import javax.swing.JWindow
import javax.swing.SwingConstants

/**
 * Always-on-top draggable Floating Drop Basket for ZOD Download Manager.
 * Users can drag any URL from a browser onto this floating pill to queue it immediately.
 */
class FloatingBasket(private val client: ZdmApiClient) : JWindow() {
    private val label = JLabel("⬇ ZDM", SwingConstants.CENTER)
    private var dragOrigin: Point? = null

    init {
        isAlwaysOnTop = true
        background = Color(0x1A, 0x0D, 0x2E)
        setSize(128, 42)
        setLocation(40, 40)

        label.foreground = Color.WHITE
        label.font = Font("SansSerif", Font.BOLD, 13)
        label.border = BorderFactory.createLineBorder(Color(0x80, 0x3C, 0xFF), 2)
        label.cursor = Cursor.getPredefinedCursor(Cursor.MOVE_CURSOR)
        contentPane.background = Color(0x1A, 0x0D, 0x2E)
        contentPane.add(label)

        val dragListener = object : MouseAdapter() {
            override fun mousePressed(e: MouseEvent) {
                dragOrigin = e.point
            }

            override fun mouseDragged(e: MouseEvent) {
                val origin = dragOrigin ?: return
                val loc = location
                setLocation(loc.x + e.x - origin.x, loc.y + e.y - origin.y)
            }

            override fun mouseClicked(e: MouseEvent) {
                if (e.clickCount == 2) runCatching { client.showWebUi() }
            }
        }
        label.addMouseListener(dragListener)
        label.addMouseMotionListener(dragListener)

        DropTarget(this, object : DropTargetAdapter() {
            override fun drop(dtde: DropTargetDropEvent) {
                runCatching {
                    dtde.acceptDrop(DnDConstants.ACTION_COPY)
                    val text = dtde.transferable.getTransferData(DataFlavor.stringFlavor) as? String ?: return
                    val links = text.lines().map { it.trim() }
                        .filter { it.startsWith("http://") || it.startsWith("https://") || it.startsWith("ftp://") || it.startsWith("magnet:?") }
                    if (links.isNotEmpty()) {
                        client.addUrl(links.joinToString("\n"))
                        label.text = "✓ +${links.size}"
                    }
                }
            }
        })
    }

    fun updateSpeed(speedText: String) {
        label.text = "⬇ $speedText"
    }
}
