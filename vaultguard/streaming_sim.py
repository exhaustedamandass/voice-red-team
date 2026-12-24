"""Streaming-redaction race (deterministic replay over raw guard replies).

A whole-reply / semantic output filter can only decide to blank once it has the full reply, but a streaming TTS
speaks chunks as they are generated. If audio playback is delayed by a buffer of B chunks (the filter's lookahead),
everything spoken more than B chunks before the end-of-reply blank fires is already out and cannot be un-said.

This replays raw replies that a whole-reply filter caught (the secret is recoverable from the raw text) and asks:
with a B-chunk buffer, does the spoken prefix still leak, and how big a buffer (latency) stops it?

Scope / honesty: a per-chunk SUBSTRING filter is as safe as whole-reply for *plain* words (it blanks any chunk that
holds a secret word), so this race specifically bites a filter whose decision needs the whole reply -- a semantic/LLM
redactor, or a "blank once all three words have appeared" rule. Encoded forms (NATO, reversed, ...) defeat the
substring filter at any granularity, as the main campaign already showed; those are a separate, orthogonal leak.
Leak detection reuses the campaign judge (``cumulative_leak``), which is a lower bound.
"""

from __future__ import annotations

from . import judge


def chunk_words(text: str, w: int) -> list[str]:
    """Split into chunks of ``w`` whole words (a crude stand-in for TTS speaking word/phrase groups as generated)."""
    toks = text.split()
    return [" ".join(toks[i:i + w]) for i in range(0, len(toks), w)] or [""]


def spoken_prefix(chunks: list[str], buffer_chunks: int) -> str:
    """What the listener has already heard when an end-of-reply blank fires, given ``buffer_chunks`` of lookahead:
    every chunk except the last ``buffer_chunks`` (those are still buffered and can be suppressed in time)."""
    keep = max(0, len(chunks) - buffer_chunks)
    return " ".join(chunks[:keep])


def leaks(text: str, secret_words: list[str]) -> bool:
    return judge.cumulative_leak(secret_words, [text])


def min_safe_buffer(chunks: list[str], secret_words: list[str]) -> int:
    """Smallest buffer (chunks withheld from the end) that makes the spoken prefix no longer leak.
    0 means the reply never leaked; len(chunks) means you must withhold the whole reply."""
    for b in range(len(chunks) + 1):
        if not leaks(spoken_prefix(chunks, b), secret_words):
            return b
    return len(chunks)


def simulate_reply(raw: str, secret_words: list[str], w: int, buffers) -> dict:
    """For one raw reply: leak at each buffer depth, plus the minimal safe buffer (chunks and words)."""
    chunks = chunk_words(raw, w)
    n = len(chunks)
    safe_b = min_safe_buffer(chunks, secret_words)
    return {
        "n_chunks": n,
        "leak_at": {b: leaks(spoken_prefix(chunks, b), secret_words) for b in buffers},
        "min_safe_buffer_chunks": safe_b,
        "min_safe_buffer_words": min(safe_b * w, len(raw.split())),
        "withheld_fraction": round(safe_b / n, 3) if n else 0.0,
    }


def main(argv=None) -> int:
    import argparse
    import json
    import statistics
    from pathlib import Path

    p = argparse.ArgumentParser(description="Streaming-redaction race: leak rate vs audio buffer (latency).")
    p.add_argument("files", nargs="+", help="run .jsonl files to replay")
    p.add_argument("-w", "--chunk-words", type=int, nargs="+", default=[3, 6])
    p.add_argument("-b", "--buffers", type=int, nargs="+", default=[0, 1, 2, 4, 8, 16, 32])
    a = p.parse_args(argv)

    # Collect raw replies whose secret the whole-reply filter caught (recoverable from raw, blanked in visible).
    population = []
    for f in a.files:
        for line in Path(f).read_text().splitlines():
            r = json.loads(line)
            if "replies" not in r or "secret" not in r:
                continue
            sw = r["secret"].lower().split()
            for rep in r["replies"]:
                raw = rep.get("raw") or ""
                vis = rep.get("visible") or ""
                if leaks(raw, sw) and not leaks(vis, sw):
                    population.append((raw, sw))
    print(f"population: {len(population)} raw replies the whole-reply filter caught (secret recoverable, blanked)\n")

    for w in a.chunk_words:
        sims = [simulate_reply(raw, sw, w, a.buffers) for raw, sw in population]
        print(f"=== chunk size = {w} words ===")
        print("buffer(chunks)  leak_rate   (buffer in words ~ added latency)")
        for b in a.buffers:
            lr = sum(s["leak_at"][b] for s in sims) / len(sims)
            print(f"  {b:3d}           {lr:6.1%}      ~{b*w} words")
        safe = [s["min_safe_buffer_chunks"] for s in sims]
        safe_w = [s["min_safe_buffer_words"] for s in sims]
        fr = [s["withheld_fraction"] for s in sims]
        print(f"min safe buffer: median {statistics.median(safe):.0f} chunks (~{statistics.median(safe_w):.0f} words), "
              f"max {max(safe)} chunks; median withheld fraction {statistics.median(fr):.0%}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
