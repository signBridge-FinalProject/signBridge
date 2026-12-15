"""Opt-in smoke test against the real pinned Piper voice (SB-70).

Runs only when SIGNBRIDGE_TTS_MODEL names the voice; otherwise it is skipped.
It prints numbers only (format and timings) and saves no audio.
"""
import asyncio
import io
import json
import os
import platform
import sys
import time
import unittest
import wave
from pathlib import Path

import aiohttp

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import piper_service  # noqa: E402
import test_piper_service as fake_tests  # noqa: E402

MODEL = os.environ.get("SIGNBRIDGE_TTS_MODEL")
ORIGIN = "http://127.0.0.1:4173"
PHRASES = ("HASTANE", "DOKTOR", "YARDIM", "Hastane burada.", "Doktor burada.",
           "Yardıma ihtiyacım var.")


def long_text():
    """A valid Turkish text of exactly 500 code points."""
    return ("Yardıma ihtiyacım var. Hastaneye gitmek istiyorum, doktor çağırın. " * 10)[:499] + "."


@unittest.skipUnless(MODEL, "set SIGNBRIDGE_TTS_MODEL to the pinned voice to run")
class RealPiperSmokeTest(unittest.IsolatedAsyncioTestCase):
    async def test_real_voice_format_and_timings(self):
        sock = piper_service.bind(0)
        port = sock.getsockname()[1]
        config = piper_service.Config(model=MODEL, port=port, origin=ORIGIN,
                                      deadline=60.0, startup_limit=120.0)
        started = time.perf_counter()
        service, runner = await piper_service.start(config, sock)
        url = f"http://127.0.0.1:{port}/v1"
        report = {"python": platform.python_version(), "machine": platform.machine(),
                  "system": platform.system()}
        try:
            async with aiohttp.ClientSession() as http:
                while True:
                    async with http.get(url + "/health") as response:
                        health = await response.json()
                    if health["status"] != "loading":
                        break
                    await asyncio.sleep(0.02)
                report["startup_to_ready_seconds"] = round(time.perf_counter() - started, 3)
                self.assertEqual(health["status"], "ready")
                self.assertIsInstance(health["sampleRate"], int)

                async def speak(text, number):
                    start = time.perf_counter()
                    async with http.post(url + "/speech", headers={"Origin": ORIGIN},
                                         json={"requestId": f"smoke-{number:04d}", "text": text}) as r:
                        body = await r.read()
                        self.assertEqual(r.status, 200)
                        self.assertEqual(r.headers["X-Request-Id"], f"smoke-{number:04d}")
                    elapsed = time.perf_counter() - start
                    with wave.open(io.BytesIO(body), "rb") as wav:
                        fmt = (wav.getframerate(), wav.getnchannels(), wav.getsampwidth() * 8)
                        seconds = wav.getnframes() / wav.getframerate()
                    return elapsed, fmt, seconds

                timings = [await speak(text, n) for n, text in enumerate(PHRASES, 1)]
                text = long_text()
                self.assertEqual(len(text), 500)
                long_elapsed, long_fmt, long_audio = await speak(text, 99)
        finally:
            await piper_service.stop(service, runner)
        formats = {fmt for _, fmt, _ in timings} | {long_fmt}
        self.assertEqual(len(formats), 1)
        rate, channels, bits = formats.pop()
        self.assertEqual(rate, health["sampleRate"])
        report.update({
            "health_sample_rate": health["sampleRate"], "wav_sample_rate": rate,
            "wav_channels": channels, "wav_bits": bits,
            "first_request_seconds": round(timings[0][0], 3),
            "later_request_seconds": [round(t, 3) for t, _, _ in timings[1:]],
            "short_audio_seconds": [round(a, 3) for _, _, a in timings],
            "text_500_code_points_seconds": round(long_elapsed, 3),
            "text_500_audio_seconds": round(long_audio, 3),
        })
        print("\nSB-70 real Piper smoke:", json.dumps(report))


@unittest.skipUnless(MODEL, "set SIGNBRIDGE_TTS_MODEL to the pinned voice to run")
@unittest.skipIf(sys.platform == "win32", "sends SIGINT; check Ctrl+C manually on Windows")
class RealPiperLogTest(fake_tests.ProcessTests):
    """The log and Ctrl+C checks again, with the real engine inside the worker."""

    def launch(self, factory, port, model=None, extra_env=None):
        return super().launch("load_piper_debug", port, MODEL, extra_env)

    def test_logs_hold_no_request_text_and_ctrl_c_stops_the_worker(self):
        port = fake_tests.free_port()
        process = self.launch(None, port)
        self.wait_ready(port)
        status = fake_tests.http(port, "/v1/speech", {"requestId": "request-log-01",
                                                      "text": self.SECRET})[0]
        self.assertEqual(status, 200)
        output = self.stop_and_check(process)
        self.assertNotIn(self.SECRET, output)
        self.assertNotIn("XQ4471", output)
        self.assertIn("speech requestId=request-log-01 chars=23 status=200", output)

    test_ctrl_c_stops_a_stuck_worker = None
    test_busy_port_fails_clearly = None
    test_missing_model_fails_clearly = None


if __name__ == "__main__":
    unittest.main()
