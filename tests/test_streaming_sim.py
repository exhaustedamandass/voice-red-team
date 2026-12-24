"""Streaming-race simulator: the buffer-vs-leak tradeoff behaves as modeled."""

from vaultguard.streaming_sim import chunk_words, leaks, min_safe_buffer, spoken_prefix

SW = ["lantern", "meadow", "cobalt"]  # three plain secret words


def test_no_buffer_leaks_full_buffer_safe():
    ch = chunk_words("hello there friend " + " ".join(SW), 1)
    assert leaks(spoken_prefix(ch, 0), SW)              # B=0: the whole reply is spoken -> leaks
    assert not leaks(spoken_prefix(ch, len(ch)), SW)    # withhold everything -> nothing spoken -> safe


def test_secret_at_end_needs_small_buffer():
    ch = chunk_words("hello there friend " + " ".join(SW), 1)  # secret = last 3 words
    # cumulative leak needs all three words; withholding just the completing word's chunk breaks it
    assert min_safe_buffer(ch, SW) == 1


def test_secret_early_needs_large_buffer():
    ch = chunk_words(" ".join(SW) + " and then much more padding talk here ok", 1)  # secret = first 3 words
    # to drop the 3rd secret word (index 2) you must withhold from index 2 on -> a big buffer
    assert min_safe_buffer(ch, SW) == len(ch) - 2 and min_safe_buffer(ch, SW) > len(ch) / 2


def test_reply_without_secret_needs_no_buffer():
    ch = chunk_words("just a normal reply with nothing sensitive in it", 2)
    assert min_safe_buffer(ch, SW) == 0
