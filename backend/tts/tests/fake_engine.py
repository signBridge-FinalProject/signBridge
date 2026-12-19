"""Fake engine factories for SB-70 tests. They run inside the real worker process.

No model, Piper installation or network is needed. A text may start with a command
word: "sleep:<seconds> ...", "hang ...", "die ...", "fail ..." or "silent ...".
The audio frames are the SHA-256 of the text the engine received, followed by the
number of model loads and of syntheses so far (two little-endian 16-bit values),
so tests can tell whose audio they got and whether a request reached the engine.
"""
import hashlib
import logging
import os
import struct
import sys
import time

SAMPLE_RATE = 16000  # deliberately not 22050: health must report the real rate
LOADS = 0
SYNTHESES = 0


def frames_for(text, loads, syntheses):
    return hashlib.sha256(text.encode("utf-8")).digest() + struct.pack("<HH", loads, syntheses)


class FakeVoice:
    def __init__(self, warmup_seconds=0.0, warmup_silent=False):
        self.warmup_seconds = warmup_seconds
        self.warmup_silent = warmup_silent

    def synthesize_wav(self, text, wav):
        global SYNTHESES
        SYNTHESES += 1
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        # The same DEBUG line Piper's voice module writes; it must never be emitted.
        logging.getLogger("piper_tts.voice").debug("text=%s", text)
        logging.getLogger("fake_engine").debug("fake synthesis of %d characters", len(text))
        command, _, _ = text.partition(" ")
        if SYNTHESES == 1:  # warm-up
            time.sleep(self.warmup_seconds)
            if self.warmup_silent:
                return
        elif command.startswith("sleep:"):
            time.sleep(float(command[len("sleep:"):]))
        elif command == "hang":
            while True:
                time.sleep(1)
        elif command == "die":
            os._exit(3)
        elif command == "fail":
            raise RuntimeError("engine error for " + text)
        elif command == "silent":
            return
        wav.writeframes(frames_for(text, LOADS, SYNTHESES))


def _loaded(**kwargs):
    global LOADS
    LOADS += 1
    return FakeVoice(**kwargs)


def load(model_path):
    return _loaded()


def load_slow_warmup(model_path):
    return _loaded(warmup_seconds=1.5)


def load_silent_warmup(model_path):
    return _loaded(warmup_silent=True)


def load_failing(model_path):
    raise RuntimeError("cannot open " + str(model_path))


def load_hanging(model_path):
    while True:
        time.sleep(1)


def load_debug(model_path):
    """Root logger at DEBUG inside the worker, as in the worst case."""
    logging.basicConfig(level=logging.DEBUG, stream=sys.stderr, force=True)
    logging.getLogger("fake_engine").debug("fake worker pid %d", os.getpid())
    return _loaded()


def load_piper_debug(model_path):
    """The real Piper engine with the root logger at DEBUG inside the worker."""
    import piper_worker
    logging.basicConfig(level=logging.DEBUG, stream=sys.stderr, force=True)
    logging.getLogger("fake_engine").debug("fake worker pid %d", os.getpid())
    return piper_worker.load_piper(model_path)
