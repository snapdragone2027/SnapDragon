package com.snapdragon.customer.extractor

data class FormatOption(
    val candidate: MediaCandidate, val width: Int?, val height: Int?, val bitrate: Long?,
    val audioOnly: Boolean, val videoOnly: Boolean
)
object FormatSelector {
    fun best(options: List<FormatOption>, maxHeight: Int? = null): FormatOption? =
        options.asSequence().filter { !it.audioOnly }
            .filter { maxHeight == null || it.height == null || it.height <= maxHeight }
            .maxWithOrNull(compareBy<FormatOption> { it.height ?: 0 }.thenBy { it.bitrate ?: 0L })
    fun ordered(options: List<FormatOption>): List<FormatOption> =
        options.sortedWith(compareByDescending<FormatOption> { it.height ?: 0 }.thenByDescending { it.bitrate ?: 0L })
}
