"""Evaluate a local Piper voice on fixed Turkish demo phrases."""
import argparse
import csv
import hashlib
import importlib.metadata
import json
import platform
import sys
import time
import wave
from datetime import datetime, timezone
from pathlib import Path

PHRASES = (
    ("word", "HASTANE"),
    ("word", "DOKTOR"),
    ("word", "YARDIM"),
    ("sentence", "Hastane burada."),
    ("sentence", "Doktor burada."),
    ("sentence", "Yardıma ihtiyacım var."),
)


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def package_version(name):
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return "unavailable"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="New private output directory")
    args = parser.parse_args()
    config = Path(str(args.model) + ".json")
    if not args.model.is_file() or not config.is_file():
        parser.error("Model and corresponding .onnx.json config must exist.")
    if args.out.exists():
        parser.error("Output directory already exists; choose a new path.")
    from piper_tts import PiperVoice
    start = time.perf_counter()
    voice = PiperVoice.load(args.model, config_path=config)
    load_seconds = time.perf_counter() - start
    args.out.mkdir(parents=True, exist_ok=False)
    rows = []
    for index, (kind, phrase) in enumerate(PHRASES, 1):
        wav_path = args.out / f"sample-{index}.wav"
        start = time.perf_counter()
        with wave.open(str(wav_path), "wb") as wav:
            voice.synthesize_wav(phrase, wav)
        elapsed = time.perf_counter() - start
        with wave.open(str(wav_path), "rb") as wav:
            duration = wav.getnframes() / wav.getframerate()
        rows.append({"sample": index, "type": kind, "text": phrase,
                     "generation_seconds": round(elapsed, 6),
                     "audio_seconds": round(duration, 6),
                     "real_time_factor": round(elapsed / duration, 6) if duration else None})
    report = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "os": platform.platform(), "machine": platform.machine(),
        "processor": platform.processor(), "python": sys.version.split()[0],
        "piper_tts": package_version("piper-tts"),
        "onnxruntime": package_version("onnxruntime"),
        "model_sha256": sha256(args.model), "config_sha256": sha256(config),
        "model_load_seconds": round(load_seconds, 6),
        "method": "CPU; one model load, then one synthesis per phrase including WAV write",
        "samples": rows,
    }
    (args.out / "metrics.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    with (args.out / "listener-review.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["listener", "sample", "intelligible_yes_no", "heard_text", "pronunciation_notes"])
        for listener in ("A", "B"):
            for index in range(1, len(PHRASES) + 1):
                writer.writerow([listener, index, "", "", ""])
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
