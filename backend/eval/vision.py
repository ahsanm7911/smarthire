"""Facial analysis evaluation (Module 5).

    uv run python -m eval.vision                       # server latency / throughput of the emotion model on CPU
    uv run python -m eval.vision --images DIR          # + accuracy on labelled face images

DIR holds one sub-folder per emotion (angry, disgust, fear, happy, sad, surprise, neutral) with face images, e.g. a
sample of FER-2013 or your own photos. Results are written to eval/vision_report.md.

The ≥15 fps real-time target applies to the browser tracker (MediaPipe); its measured fps is stored with every
interview (`avg_fps` in the facial summary). The server only classifies ~2 face crops per second per candidate, so
here we check that it handles that load with a wide margin.
"""

import argparse
import asyncio
import platform
import statistics
import time
from pathlib import Path

import numpy as np

from app.vision.emotion import DeepFaceEmotion
from app.vision.metrics import EMOTIONS

REPORT = Path(__file__).with_name("vision_report.md")
CROPS_PER_SECOND_PER_CANDIDATE = 2


def synthetic_crops(n: int) -> list[np.ndarray]:
    rng = np.random.default_rng(0)
    return [rng.integers(60, 200, (96, 96, 3), dtype=np.uint8) for _ in range(n)]


def load_labelled(root: Path) -> list[tuple[np.ndarray, str]]:
    import cv2

    items = []
    for label in EMOTIONS:
        for p in sorted((root / label).glob("*")):
            img = cv2.imread(str(p), cv2.IMREAD_COLOR)
            if img is not None:
                items.append((cv2.resize(img, (96, 96)), label))
    return items


async def main(images: Path | None, n: int) -> None:
    model = DeepFaceEmotion()
    t0 = time.perf_counter()
    await asyncio.to_thread(model.load)
    load_s = time.perf_counter() - t0

    crops = synthetic_crops(n)
    lat = []
    for c in crops:
        t = time.perf_counter()
        await model.classify([c])
        lat.append((time.perf_counter() - t) * 1000)
    t = time.perf_counter()
    await model.classify(crops)
    batch_ms = (time.perf_counter() - t) * 1000
    per_crop = batch_ms / n
    capacity = 1000 / per_crop / CROPS_PER_SECOND_PER_CANDIDATE

    lines = [
        "# Facial analysis evaluation (Module 5)",
        "",
        f"- Machine: {platform.processor() or platform.machine()} · {platform.system()} · CPU (TensorFlow)",
        f"- Model load (incl. TensorFlow import): {load_s:.1f} s",
        f"- Emotion latency per crop: median {statistics.median(lat):.1f} ms, p95 "
        f"{sorted(lat)[int(len(lat) * 0.95) - 1]:.1f} ms (n={n})",
        f"- Throughput: {1000 / per_crop:.0f} crops/s → about **{capacity:.0f} concurrent candidates** at "
        f"{CROPS_PER_SECOND_PER_CANDIDATE} crops/s each",
        "- Browser tracking fps (MediaPipe, ≥15 target): measured per interview, see `avg_fps` in the facial summary",
    ]

    if images:
        data = load_labelled(images)
        if data:
            preds = await model.classify([img for img, _ in data])
            pred_labels = [max(p, key=p.get) for p in preds]
            correct = sum(p == y for p, (_, y) in zip(pred_labels, data, strict=True))
            lines += ["", f"## Accuracy on {len(data)} labelled images ({images})", "",
                      f"- Overall: **{correct / len(data):.1%}**", "", "| Emotion | n | Recall |", "|---|---|---|"]
            for e in EMOTIONS:
                idx = [i for i, (_, y) in enumerate(data) if y == e]
                if idx:
                    rec = sum(pred_labels[i] == e for i in idx) / len(idx)
                    lines.append(f"| {e} | {len(idx)} | {rec:.0%} |")
        else:
            lines += ["", f"No labelled images found under {images}."]

    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\nWrote {REPORT}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--images", type=Path, help="folder with one sub-folder of face images per emotion")
    ap.add_argument("--n", type=int, default=100, help="synthetic crops for the latency test")
    args = ap.parse_args()
    asyncio.run(main(args.images, args.n))
