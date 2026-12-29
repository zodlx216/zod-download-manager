package com.zod.zdm

import java.net.URI
import java.net.http.HttpClient
import java.net.http.HttpRequest
import java.net.http.HttpResponse
import java.time.Duration

/**
 * Zero-dependency Kotlin HTTP client supporting both local ZDM daemon control
 * and PIN-protected LAN Remote mode.
 */
class ZdmApiClient(
    private val baseUrl: String,
    private val authHeaderName: String,
    private val authHeaderValue: String,
    private val isLanRemote: Boolean = false
) {
    constructor(session: SessionInfo) : this(
        baseUrl = session.baseUrl,
        authHeaderName = "X-Token",
        authHeaderValue = session.token,
        isLanRemote = false
    )

    private val http: HttpClient = HttpClient.newBuilder()
        .connectTimeout(Duration.ofSeconds(3))
        .build()

    private fun post(path: String, jsonBody: String = "{}"): String {
        val req = HttpRequest.newBuilder()
            .uri(URI.create("$baseUrl$path"))
            .timeout(Duration.ofSeconds(5))
            .header(authHeaderName, authHeaderValue)
            .header("Content-Type", "application/json")
            .POST(HttpRequest.BodyPublishers.ofString(jsonBody))
            .build()

        val res = http.send(req, HttpResponse.BodyHandlers.ofString())
        if (res.statusCode() !in 200..299) {
            throw IllegalStateException("ZDM API error (${res.statusCode()}): ${res.body()}")
        }
        return res.body()
    }

    fun addUrl(url: String, folder: String = "", connections: Int = 0) {
        val endpoint = if (isLanRemote) "/remote/add" else "/api/add"
        val payload = buildString {
            append("""{"urls":${jsonEscape(url)}""")
            if (!isLanRemote && folder.isNotBlank()) append(""","folder":${jsonEscape(folder)}""")
            if (!isLanRemote && connections in 1..32) append(""","connections":$connections""")
            append("}")
        }
        post(endpoint, payload)
    }

    fun refreshLink(id: Int, newUrl: String) {
        require(!isLanRemote) { "refreshLink requires local session" }
        post("/api/refresh-link", """{"id":$id,"url":${jsonEscape(newUrl)}}""")
    }

    fun boostPriority(id: Int) {
        require(!isLanRemote) { "boostPriority requires local session" }
        post("/api/priority", """{"id":$id,"move":"top"}""")
    }

    fun showWebUi() {
        if (!isLanRemote) post("/api/show")
    }

    fun clearCompleted() {
        if (!isLanRemote) post("/api/clear")
    }

    fun exitDaemon() {
        if (!isLanRemote) post("/api/exit")
    }

    fun fetchQuickStatus(): QuickStatus {
        val raw = post(if (isLanRemote) "/remote/state" else "/api/state")
        val statusMatches = Regex(""""Status"\s*:\s*"([^"]+)"""").findAll(raw).toList()
        val speedMatches = Regex(""""Speed"\s*:\s*([0-9]+(?:\.[0-9]+)?)""").findAll(raw).toList()
        val downloading = statusMatches.count { it.groupValues[1] == "downloading" }
        val totalSpeed = speedMatches.sumOf { it.groupValues[1].toDoubleOrNull() ?: 0.0 }
        return QuickStatus(
            totalCount = statusMatches.size,
            downloadingCount = downloading,
            totalSpeedBytes = totalSpeed
        )
    }

    companion object {
        fun forLanRemote(lanHost: String, pin: String): ZdmApiClient =
            ZdmApiClient(
                baseUrl = lanHost.trimEnd('/'),
                authHeaderName = "X-Pin",
                authHeaderValue = pin,
                isLanRemote = true
            )

        private fun jsonEscape(value: String): String = buildString {
            append('"')
            for (ch in value) {
                when (ch) {
                    '"' -> append("\\\"")
                    '\\' -> append("\\\\")
                    '\n' -> append("\\n")
                    '\r' -> append("\\r")
                    '\t' -> append("\\t")
                    else -> append(ch)
                }
            }
            append('"')
        }
    }
}
