package com.heimdall.sensor

import java.time.Instant
import java.time.format.DateTimeFormatter

/** ISO 8601 UTC timestamp, e.g. "2026-07-07T21:29:00Z" — the format the backend expects. */
fun nowIso(): String = DateTimeFormatter.ISO_INSTANT.format(Instant.now())

fun epochMsToIso(epochMs: Long): String =
    DateTimeFormatter.ISO_INSTANT.format(Instant.ofEpochMilli(epochMs))
