"""Speech-to-text evaluation: WER, speed, and filler detection.

    uv run python -m eval.speech fetch            # once: 50 English + 50 Urdu FLEURS clips (~ a few MB, CC-BY 4.0)
    uv run python -m eval.speech run              # transcribe with this machine's Whisper settings → report
    uv run python -m eval.speech run --limit 10   # quick check

Datasets
- eval/speech_data/{en,ur}/  Google FLEURS test clips (read speech) with reference transcripts.
- eval/speech_real/{en,ur}/  Your own recordings (any of .webm .m4a .ogg .wav) + a same-named .txt reference.
  Record natural interview answers *with* the fillers you actually said ("um", "you know", "یعنی") written into the
  reference: these measure conversational WER and filler detection, which read speech can't.

Each run saves eval/speech_results/<device>-<model>.json; the report (eval/speech_report.md) has one row per
machine/model, so running it on the laptop and on the GPU machine gives the CPU vs GPU comparison.
"""

import argparse
import asyncio
import csv
import io
import json
import platform
import statistics
import tarfile
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import httpx

from app.core.config import get_settings
from app.speech.audio import decode
from app.speech.metrics import detect_fillers, normalise_for_wer
from app.speech.stt import WhisperTranscriber

ROOT = Path(__file__).parent
DATA = ROOT / "speech_data"
REAL = ROOT / "speech_real"
RESULTS = ROOT / "speech_results"
REPORT = ROOT / "speech_report.md"
FLEURS = {"en": "en_us", "ur": "ur_pk"}
BASE = "https://huggingface.co/datasets/google/fleurs/resolve/main/data"
AUDIO_EXT = {".webm", ".m4a", ".mp4", ".ogg", ".wav", ".flac"}


# ----------------------------------------------------------------------------- fetch


def fetch(n: int) -> None:
    """Stream the FLEURS test archive and keep the first `n` clips (stops downloading as soon as it has them)."""
    with httpx.Client(follow_redirects=True, timeout=60) as client:
        for lang, code in FLEURS.items():
            out = DATA / lang
            out.mkdir(parents=True, exist_ok=True)
            tsv = client.get(f"{BASE}/{code}/test.tsv").raise_for_status().text
            refs = {row[1]: row[2] for row in csv.reader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE)
                    if len(row) > 2}
            got = 0
            with client.stream("GET", f"{BASE}/{code}/audio/test.tar.gz") as r:
                r.raise_for_status()
                with tarfile.open(fileobj=_Stream(r.iter_bytes()), mode="r|gz") as tar:
                    for member in tar:
                        name = Path(member.name).name
                        if not member.isfile() or name not in refs:
                            continue
                        (out / name).write_bytes(tar.extractfile(member).read())
                        (out / name).with_suffix(".txt").write_text(refs[name], encoding="utf-8")
                        got += 1
                        if got >= n:
                            break
            print(f"{lang}: {got} clips → {out}")


class _Stream(io.RawIOBase):
    """File-like wrapper over an iterator of byte chunks (for streaming tarfile)."""

    def __init__(self, chunks):
        self._chunks, self._buf = iter(chunks), b""

    def readable(self):
        return True

    def readinto(self, b):
        while not self._buf:
            try:
                self._buf = next(self._chunks)
            except StopIteration:
                return 0
        n = min(len(b), len(self._buf))
        b[:n], self._buf = self._buf[:n], self._buf[n:]
        return n


# ----------------------------------------------------------------------------- run


def clips(folder: Path, limit: int | None) -> list[tuple[Path, str]]:
    items = sorted(p for p in folder.glob("*") if p.suffix.lower() in AUDIO_EXT and p.with_suffix(".txt").exists())
    return [(p, p.with_suffix(".txt").read_text(encoding="utf-8").strip()) for p in items[:limit]]


def filler_tokens(text: str, lang: str) -> Counter:
    raw = text.split()
    hes, verbal = detect_fillers(raw, lang)
    return Counter([normalise_for_wer(raw[i], lang) for i in hes] + [p for _, _, p in verbal])


async def evaluate(t: WhisperTranscriber, items, lang: str) -> dict:
    import jiwer

    refs, hyps, rtfs, secs, samples = [], [], [], [], []
    fill_ref, fill_hyp, fill_hit = 0, 0, 0
    for path, ref in items:
        audio = decode(path.read_bytes(), 600)
        res = await t.transcribe(audio, lang)
        refs.append(normalise_for_wer(ref, lang) or "-")
        hyps.append(normalise_for_wer(res.text, lang))
        rtfs.append(res.processing_ms / 1000 / res.duration_s)
        secs.append(res.processing_ms / 1000)
        fr, fh = filler_tokens(ref, lang), filler_tokens(res.text, lang)
        fill_ref += sum(fr.values())
        fill_hyp += sum(fh.values())
        fill_hit += sum((fr & fh).values())
        if len(samples) < 3:
            samples.append({"ref": ref, "hyp": res.text})
    out = jiwer.process_words(refs, hyps)
    return {
        "clips": len(items),
        "wer": round(out.wer, 4),
        "substitutions": out.substitutions, "deletions": out.deletions, "insertions": out.insertions,
        "ref_words": sum(len(r.split()) for r in refs),
        "median_seconds": round(statistics.median(secs), 2),
        "mean_rtf": round(statistics.mean(rtfs), 3),
        "fillers": {"in_reference": fill_ref, "detected": fill_hyp,
                    "recall": round(fill_hit / fill_ref, 3) if fill_ref else None,
                    "precision": round(fill_hit / fill_hyp, 3) if fill_hyp else None},
        "samples": samples,
    }


async def run(limit: int | None) -> None:
    s = get_settings()
    t = WhisperTranscriber(s.whisper_model, s.whisper_device, s.whisper_compute_type, s.whisper_beam_size,
                           download_root=str(s.whisper_model_dir) if s.whisper_model_dir else None)
    await asyncio.to_thread(t.load)
    engine = t.status()
    print(f"Whisper: {engine}")
    result = {"engine": engine, "machine": f"{platform.node()} · {platform.processor() or platform.machine()}",
              "date": datetime.now(UTC).strftime("%Y-%m-%d"), "sets": {}}
    for label, base in (("FLEURS", DATA), ("Real recordings", REAL)):
        for lang in ("en", "ur"):
            items = clips(base / lang, limit)
            if not items:
                continue
            t0 = time.perf_counter()
            r = await evaluate(t, items, lang)
            result["sets"][f"{label} · {lang}"] = r
            print(f"{label} {lang}: WER {r['wer']:.1%} on {r['clips']} clips, median {r['median_seconds']}s/clip, "
                  f"RTF {r['mean_rtf']} ({time.perf_counter() - t0:.0f}s total)")
    if not result["sets"]:
        raise SystemExit("No clips found. Run `uv run python -m eval.speech fetch` first.")
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{engine['device']}-{engine['model']}.json").write_text(json.dumps(result, ensure_ascii=False,
                                                                                    indent=2), encoding="utf-8")
    write_report()


def write_report() -> None:
    runs = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(RESULTS.glob("*.json"))]
    lines = ["# Speech-to-text evaluation", "",
             "Target (proposal): English WER ≤ 10%. WER = (substitutions + deletions + insertions) / reference words,",
             "after lower-casing and removing punctuation (Urdu: Arabic letter variants and diacritics folded).",
             "RTF = processing time / audio length (0.5 = transcribes twice as fast as real time).", "",
             "| Machine | Engine | Set | Clips | WER | Median s/clip | RTF | Filler recall | Filler precision |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in runs:
        e = r["engine"]
        eng = f"{e['model']} · {e['device']} · {e['compute_type']} · beam {e['beam_size']}"
        for name, m in r["sets"].items():
            f = m["fillers"]
            pct = lambda v: "–" if v is None else f"{v:.0%}"  # noqa: E731
            lines.append(f"| {r['machine']} ({r['date']}) | {eng} | {name} | {m['clips']} | **{m['wer']:.1%}** | "
                         f"{m['median_seconds']} | {m['mean_rtf']} | {pct(f['recall'])} | {pct(f['precision'])} |")
    lines += ["", "FLEURS is read speech without fillers, so filler columns apply to the real recordings only.", "",
              "## Sample transcripts", ""]
    for r in runs:
        for name, m in r["sets"].items():
            lines.append(f"**{r['engine']['model']} · {name}**")
            for smp in m["samples"]:
                lines += [f"- ref: {smp['ref']}", f"  - hyp: {smp['hyp']}"]
            lines.append("")
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Report: {REPORT}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("--n", type=int, default=50)
    r = sub.add_parser("run")
    r.add_argument("--limit", type=int, default=None)
    args = ap.parse_args()
    if args.cmd == "fetch":
        fetch(args.n)
    else:
        asyncio.run(run(args.limit))


if __name__ == "__main__":
    main()
