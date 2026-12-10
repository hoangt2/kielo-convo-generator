"""Voices we never use again, and what replaces them.

Every voice pick (native pools, cast design) skips these ids, and the TTS step swaps a
banned id still sitting in an older script for its replacement, so a re-voice of an old
episode can't bring the voice back. Add a line here; don't delete the ElevenLabs voice,
or old episodes can't be compared.
"""

# banned voice_id -> (replacement voice_id, why)
BANNED_VOICES = {
    # ElevenLabs "Tommy Svensson" (sv, male, middle-aged). Tung, 2026-12-10: "Mikael sounds
    # so muted. Never use that voice id again". Measured: the dullest of 8 sv male voices
    # (spectral centroid 248 Hz). Replacement "Sven - Deep and steady": the clearest
    # (centroid 802 Hz), same gender and age band, transcribed word-perfect.
    "6eknYWL7D5Z4nRkDy15t": ("bV7jikEEhdB4L9kKI5lU", "muffled, sounds muted (Tung, 2026-12-10)"),
}


def is_banned(voice_id):
    return voice_id in BANNED_VOICES


def replacement_for(voice_id):
    """The voice to use instead: the id itself when it isn't banned."""
    seen = set()
    while voice_id in BANNED_VOICES and voice_id not in seen:
        seen.add(voice_id)
        voice_id = BANNED_VOICES[voice_id][0]
    return voice_id
