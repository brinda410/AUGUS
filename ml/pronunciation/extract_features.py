"""Extract run-time pronunciation features for speechocean762 utterances.

Each utterance goes through the *same* code the live app uses: Whisper (verbatim settings)
→ Praat prosody → `pronunciation_features`. Output: one Parquet file per split with the
features plus the expert scores (accuracy, fluency, prosodic, completeness, total).

Speed: Whisper always encodes a 30-second window, so a 3-second clip costs as much as a
30-second one. Clips are therefore *packed*: up to ~25 s of clips separated by 1 s of silence
go through Whisper together, and each word is assigned back to its clip by timestamp.
This is ~5x faster and mirrors serving, where long answers fill whole 30 s windows.

    python ml/pronunciation/extract_features.py --split train --stride 2
    python ml/pronunciation/extract_features.py --split test  --stride 2

`--stride 2` keeps every second utterance (all speakers still present). Resumable.
"""

import argparse
import io
import os
import sys
import time
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
# Large downloads live outside the repository (and outside synced folders)
CACHE = Path(os.environ.get("AUGUS_CACHE", Path.home() / ".cache" / "augus"))
CACHE.mkdir(parents=True, exist_ok=True)

LABELS = ["accuracy", "fluency", "prosodic", "completeness", "total"]
SR = 16_000
GAP_S = 1.0
PACK_S = 25.0


def _parquet_path(split: str) -> Path:
    from huggingface_hub import hf_hub_download

    return Path(hf_hub_download("mispeech/speechocean762", f"data/{split}-00000-of-00001.parquet", repo_type="dataset", cache_dir=str(CACHE)))


_transcriber = None


def _init(threads: int) -> None:
    global _transcriber
    from faster_whisper import WhisperModel

    from app.config import get_settings
    from app.speech.transcriber import Transcriber

    s = get_settings()
    t = Transcriber()
    t._model = WhisperModel(s.whisper_model, device="cpu", compute_type=s.whisper_compute_type, cpu_threads=threads)
    _transcriber = t


def _decode(audio_bytes: bytes):
    import numpy as np
    import soundfile as sf

    data, rate = sf.read(io.BytesIO(audio_bytes), dtype="float32")
    if data.ndim > 1:
        data = data.mean(axis=1)
    if rate != SR:
        idx = np.linspace(0, len(data) - 1, int(len(data) * SR / rate))
        data = np.interp(idx, np.arange(len(data)), data).astype(np.float32)
    return data


def _process_pack(pack: list[dict]) -> list[dict]:
    import numpy as np

    from app.analysis.fluency import Word
    from app.analysis.pronunciation import pronunciation_features
    from app.analysis.prosody import prosody_metrics

    clips = [_decode(r["audio"]["bytes"]) for r in pack]
    gap = np.zeros(int(GAP_S * SR), dtype=np.float32)
    pieces, spans, cursor = [], [], 0.0
    for clip in clips:
        spans.append((cursor, cursor + len(clip) / SR))
        pieces += [clip, gap]
        cursor += len(clip) / SR + GAP_S
    result = _transcriber.transcribe_array(np.concatenate(pieces))

    out = []
    for row, clip, (start, end) in zip(pack, clips, spans):
        words = [
            Word(text=w.text, start=w.start - start, end=w.end - start, probability=w.probability)
            for w in result.words
            if start - 0.2 <= (w.start + w.end) / 2 <= end + 0.2
        ]
        features = pronunciation_features(words, prosody_metrics(clip))
        out.append({
            "utt_id": row["_id"],
            "speaker": str(row.get("speaker", "")),
            "text": row.get("text", ""),
            "asr_text": " ".join(w.text for w in words),
            **features,
            **{label: float(row[label]) for label in LABELS},
        })
    return out


def _packs(rows: list[dict]) -> list[list[dict]]:
    packs, current, length = [], [], 0.0
    for r in rows:
        # 16-bit mono WAV: bytes / 2 / SR ≈ seconds
        dur = max(len(r["audio"]["bytes"]) - 44, 0) / 2 / SR
        if current and length + dur + GAP_S > PACK_S:
            packs.append(current)
            current, length = [], 0.0
        current.append(r)
        length += dur + GAP_S
    if current:
        packs.append(current)
    return packs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["train", "test"], required=True)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--threads", type=int, default=5)
    ap.add_argument("--stride", type=int, default=1, help="keep every n-th utterance")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    import pandas as pd
    import pyarrow.parquet as pq

    out = CACHE / f"features_{args.split}.parquet"
    done = set(pd.read_parquet(out)["utt_id"]) if out.exists() else set()
    source = pq.ParquetFile(_parquet_path(args.split))
    total = source.metadata.num_rows
    wanted = len(range(0, total, args.stride))
    budget = min(args.limit or wanted, wanted)
    print(f"{args.split}: {total} rows, using {budget}, {len(done)} already done", flush=True)

    columns = ["audio", "text", "speaker", *LABELS]
    start, processed, index = time.time(), 0, 0
    with Pool(args.workers, initializer=_init, initargs=(args.threads,)) as pool:
        for batch in source.iter_batches(batch_size=96, columns=columns):
            todo = []
            for r in batch.to_pylist():
                r["_id"] = f"{args.split}-{index:05d}"
                keep = index % args.stride == 0
                index += 1
                if keep and r["_id"] not in done and processed + len(todo) < budget:
                    todo.append(r)
            if todo:
                results = [rec for pack in pool.map(_process_pack, _packs(todo)) for rec in pack]
                processed += len(results)
                frame = pd.DataFrame(results)
                if out.exists():
                    frame = pd.concat([pd.read_parquet(out), frame], ignore_index=True)
                frame.to_parquet(out, index=False)
                rate = processed / (time.time() - start)
                print(f"  {processed}/{budget - len(done)}  {rate:.2f} utt/s  eta {(budget - len(done) - processed) / rate / 60:.1f} min", flush=True)
            if processed + len(done) >= budget:
                break


if __name__ == "__main__":
    main()
