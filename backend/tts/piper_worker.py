"""SB-70 worker process: load the Piper voice once and synthesise one text at a time.

Only this process imports Piper. It writes no audio, text or exception details to
disk or logs, and it never prints a traceback (one could quote the request text).
Messages to the HTTP process: ("ready", info), ("failed",), ("done", job, wav) and
("error", job).
"""
import hashlib
import io
import logging
import multiprocessing
import os
import re
import signal
import threading
import wave
from pathlib import Path

# Pinned voice from SB-69: tr_TR-dfki-medium, piper-voices revision 58a8b940.
MODEL_SHA256 = "2a1eeca0c95bbd0b941544c78f2e70403c12498f6f19a6b61c3f95aa2fed8e25"
CONFIG_SHA256 = "78a1d043af1f005527a76cccdde27bd628264db66069f179631288cfc7c92094"

# Fixed, non-user text for the warm-up synthesis; its audio is discarded.
WARMUP_TEXT = "Merhaba."

# Piper reads "[[ ... ]]" as raw phonemes. The contract interprets no markup, so
# a space is put between two opening brackets in the text given to the engine.
_DOUBLE_BRACKET = re.compile(r"\[(?=\[)")


class LoadError(Exception):
    """The voice files are missing or do not match the pinned checksums."""


class NoAudio(Exception):
    """The engine produced no audio frames (for example, only punctuation)."""


def neutralise(text):
    return _DOUBLE_BRACKET.sub("[ ", text)


def silence_engine_logs():
    """Piper logs the full input text at DEBUG level; never let that through."""
    for name in ("piper_tts", "piper"):
        logger = logging.getLogger(name)
        logger.setLevel(logging.CRITICAL + 1)
        logger.propagate = False
        if not logger.handlers:
            logger.addHandler(logging.NullHandler())
    logging.getLogger("piper_tts.voice").disabled = True


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_piper(model_path):
    """Default engine factory: check the pinned files, then load them from disk."""
    model = Path(model_path)
    config = Path(str(model) + ".json")
    try:
        matches = sha256(model) == MODEL_SHA256 and sha256(config) == CONFIG_SHA256
    except OSError:
        matches = False
    if not matches:
        raise LoadError("voice files missing or checksum mismatch")
    import onnxruntime
    if hasattr(onnxruntime, "disable_telemetry_events"):
        onnxruntime.disable_telemetry_events()
    from piper_tts import PiperVoice
    return PiperVoice.load(model, config_path=config)


def synthesize(engine, text):
    """Return a complete WAV in memory; raise NoAudio if nothing was generated."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        engine.synthesize_wav(text, wav)
    data = buffer.getvalue()
    with wave.open(io.BytesIO(data), "rb") as wav:
        if wav.getnframes() == 0:
            raise NoAudio()
    return data


def wav_format(data):
    with wave.open(io.BytesIO(data), "rb") as wav:
        return wav.getframerate()


def voice_name(model_path):
    name = Path(model_path).name
    return name[:-len(".onnx")] if name.endswith(".onnx") else name


def _exit_with_parent():
    """End this process if the HTTP process disappears without stopping it."""
    parent = multiprocessing.parent_process()
    if parent is None:
        return

    def watch():
        parent.join()
        os._exit(0)
    threading.Thread(target=watch, daemon=True).start()


def run(conn, factory, model_path):
    """Worker entry point (spawned). Ctrl+C is handled by the HTTP process."""
    try:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        _exit_with_parent()
        _serve(conn, factory, model_path)
    except BaseException:
        pass  # never print a traceback: it could quote the request text


def _serve(conn, factory, model_path):
    silence_engine_logs()
    try:
        engine = factory(model_path)
        silence_engine_logs()
        sample_rate = wav_format(synthesize(engine, WARMUP_TEXT))
    except Exception:
        conn.send(("failed",))
        return
    conn.send(("ready", {"voice": voice_name(model_path), "sampleRate": sample_rate}))
    while True:
        try:
            job = conn.recv()
        except (EOFError, OSError):
            return
        if job is None:
            return
        number, text = job
        try:
            message = ("done", number, synthesize(engine, neutralise(text)))
        except Exception:
            message = ("error", number)
        conn.send(message)
