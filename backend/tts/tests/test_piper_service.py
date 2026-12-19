"""SB-70 service tests with a fake engine in a real spawned worker process.

No voice model, Piper installation or network access is needed. Numbers in the
comments refer to the scenarios in section 8 of the SB-68 contract. Scenarios 11,
12, 13, 15, 16 and 17 need the browser client (SB-71); only the server side is
tested here.
"""
import asyncio
import hashlib
import io
import json
import logging
import os
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import wave
from pathlib import Path
from unittest import mock

import aiohttp

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import fake_engine  # noqa: E402
import piper_service  # noqa: E402
import piper_worker  # noqa: E402

ORIGIN = "http://127.0.0.1:4173"
TEXT = "Hastaneye gitmek istiyorum."
RID = "b6f1c0e2-7a34-4c1e-9d1b-2f0a5c8e1a11"


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).digest()


def audio(body):
    """Return (sample rate, channels, sample width, text digest, loads, syntheses)."""
    with wave.open(io.BytesIO(body), "rb") as wav:
        frames = wav.readframes(wav.getnframes())
        loads, syntheses = struct.unpack("<HH", frames[32:36])
        return wav.getframerate(), wav.getnchannels(), wav.getsampwidth(), frames[:32], loads, syntheses


class ServiceCase(unittest.IsolatedAsyncioTestCase):
    factory = staticmethod(fake_engine.load)
    deadline = 3.0
    startup_limit = 20.0
    wait_ready = True

    async def asyncSetUp(self):
        sock = piper_service.bind(0)
        self.port = sock.getsockname()[1]
        config = piper_service.Config(model="fake-voice.onnx", port=self.port, origin=ORIGIN,
                                      deadline=self.deadline, startup_limit=self.startup_limit)
        self.service, self.runner = await piper_service.start(config, sock, self.factory)
        self.http = aiohttp.ClientSession()
        if self.wait_ready:
            await self.wait_for("ready")

    async def asyncTearDown(self):
        await self.http.close()
        await piper_service.stop(self.service, self.runner)
        self.assertFalse(self.service.process.is_alive())

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    async def request(self, method, path, headers=None, data=None):
        async with self.http.request(method, self.url(path), headers=headers or {}, data=data) as response:
            return response.status, response.headers.copy(), await response.read()

    async def health(self, origin=None):
        return await self.request("GET", "/v1/health", {"Origin": origin} if origin else None)

    async def wait_for(self, status, timeout=15):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if json.loads((await self.health())[2])["status"] == status:
                return
            await asyncio.sleep(0.05)
        self.fail(f"service did not become {status}")

    async def post(self, body, origin=ORIGIN, content_type="application/json; charset=utf-8"):
        headers = {}
        if origin is not None:
            headers["Origin"] = origin
        if content_type is not None:
            headers["Content-Type"] = content_type
        data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        return await self.request("POST", "/v1/speech", headers, data)

    async def speak(self, text, request_id=RID):
        return await self.post({"requestId": request_id, "text": text})

    def assert_error(self, result, status, code, request_id=None):
        got_status, headers, body = result
        self.assertEqual(got_status, status)
        self.assertTrue(headers["Content-Type"].startswith("application/json"))
        self.assertEqual(json.loads(body), {"error": {
            "code": code, "message": piper_service.MESSAGES[code], "requestId": request_id}})
        self.assertEqual(headers.get("X-Request-Id"), request_id)

    def assert_cors(self, headers):
        self.assertEqual(headers["Access-Control-Allow-Origin"], ORIGIN)
        self.assertEqual(headers["Access-Control-Expose-Headers"], "X-Request-Id")

    def assert_no_cors(self, headers):
        self.assertFalse([name for name in headers if name.lower().startswith("access-control-")])

    def assert_audio(self, result, text, request_id=RID):
        status, headers, body = result
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "audio/wav")
        self.assertEqual(headers["X-Request-Id"], request_id)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assert_cors(headers)
        rate, channels, width, text_digest, loads, syntheses = audio(body)
        self.assertEqual((rate, channels, width), (fake_engine.SAMPLE_RATE, 1, 2))
        self.assertEqual(text_digest, digest(text))
        self.assertEqual(loads, 1)
        return syntheses


class RequestContractTests(ServiceCase):
    async def test_01_valid_request_returns_wav(self):
        self.assertEqual(self.assert_audio(await self.speak(TEXT), TEXT), 2)  # warm-up was 1

    async def test_02_turkish_characters_are_preserved(self):
        text = "Çiğdem, ılık ışık İzmir'de; ÖĞÜŞ çöşü."
        self.assert_audio(await self.speak("  " + text + "\n"), text)

    async def test_03_empty_or_whitespace_text(self):
        for text in ("", "   ", "\n\t 　"):
            result = await self.speak(text)
            self.assert_error(result, 400, "empty_text", RID)
            self.assert_cors(result[1])

    async def test_04_05_length_counts_code_points_outside_the_bmp(self):
        text = "ğ😀" * 250  # 500 code points, 750 UTF-16 units
        self.assert_audio(await self.speak(" " + text + " "), text)
        result = await self.speak(text + "😀")
        self.assert_error(result, 413, "text_too_long", RID)
        self.assert_cors(result[1])

    async def test_06_invalid_json(self):
        for raw in (b"{not json", b'"text"', b"[]", b"\xff\xfe", b"[" * 50000, b"\xef\xbb\xbf{}"):
            result = await self.post(raw)
            self.assert_error(result, 400, "invalid_request")
            self.assert_cors(result[1])

    async def test_07_invalid_request_id(self):
        for request_id in ("abcdefg", "a" * 65, "abcdefg_", "abcdefgh\n", "abcdefg٣",
                           "abcdefgＡ", 12345678, None):
            self.assert_error(await self.post({"requestId": request_id, "text": TEXT}),
                              400, "invalid_request")
        self.assert_error(await self.post({"text": TEXT}), 400, "invalid_request")
        for request_id in ("a" * 8, "A-9" * 21 + "z"):
            self.assert_audio(await self.speak(TEXT, request_id), TEXT, request_id)

    async def test_text_must_be_a_string_without_lone_surrogates(self):
        for body in ({"requestId": RID}, {"requestId": RID, "text": 5}, {"requestId": RID, "text": None}):
            self.assert_error(await self.post(body), 400, "invalid_request", RID)
        raw = ('{"requestId": "%s", "text": "a\\ud800b"}' % RID).encode("ascii")
        self.assert_error(await self.post(raw), 400, "invalid_request", RID)

    async def test_content_type(self):
        for content_type in ("text/plain", "application/x-www-form-urlencoded", None):
            result = await self.post({"requestId": RID, "text": TEXT}, content_type=content_type)
            self.assert_error(result, 415, "unsupported_media_type")
            self.assert_cors(result[1])
        for content_type in ("application/json", "Application/JSON; charset=UTF-8"):
            result = await self.post({"requestId": RID, "text": TEXT}, content_type=content_type)
            self.assert_audio(result, TEXT)

    async def test_raw_body_limit(self):
        body = json.dumps({"requestId": RID, "text": "a" * (70 * 1024)}).encode()
        result = await self.post(body)
        self.assert_error(result, 413, "text_too_long")
        self.assert_cors(result[1])

    async def test_08_origin_rules_and_check_order(self):
        for origin in (None, "null", "http://localhost:4173", ORIGIN + "/", "http://127.0.0.1:5173"):
            result = await self.post(b"{not json", origin=origin, content_type="text/plain")
            self.assert_error(result, 403, "origin_not_allowed")
            self.assert_no_cors(result[1])
        # Content-Type before JSON, JSON/id before text checks, text checks before readiness.
        self.assert_error(await self.post(b"{not json", content_type="text/plain"),
                          415, "unsupported_media_type")
        self.assert_error(await self.post({"requestId": "bad", "text": ""}), 400, "invalid_request")
        # None of the rejected requests reached the engine: this is synthesis 2.
        self.assertEqual(self.assert_audio(await self.speak(TEXT), TEXT), 2)

    async def test_14_cors_on_json_errors_and_unknown_routes(self):
        for result, status, code, request_id in (
                (await self.speak("fail " + TEXT), 500, "synthesis_failed", RID),
                (await self.request("GET", "/nope", {"Origin": ORIGIN}), 404, "not_found", None),
                (await self.request("GET", "/v1/speech", {"Origin": ORIGIN}), 405,
                 "method_not_allowed", None)):
            self.assert_error(result, status, code, request_id)
            self.assert_cors(result[1])

    async def test_unexpected_error_is_json_with_cors(self):
        with mock.patch.object(piper_service, "parse_body", side_effect=ValueError("secret detail")):
            result = await self.speak(TEXT)
        self.assert_error(result, 500, "synthesis_failed")
        self.assert_cors(result[1])
        self.assertNotIn(b"secret", result[2])

    async def test_engine_error_or_no_audio_keeps_the_worker_usable(self):
        for text in ("fail " + TEXT, "silent " + TEXT, "silent"):
            result = await self.speak(text)
            self.assert_error(result, 500, "synthesis_failed", RID)
            self.assertNotIn(b"engine error", result[2])
        self.assert_audio(await self.speak(TEXT), TEXT)

    async def test_double_brackets_are_not_read_as_phonemes(self):
        text = "Ali [[ hʌˈlo ]] gel [[[x]]]"
        self.assert_audio(await self.speak(text), piper_worker.neutralise(text))
        self.assertNotIn("[[", piper_worker.neutralise(text))

    async def test_19_health(self):
        status, headers, body = await self.health()
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"status": "ready", "voice": "fake-voice",
                                            "sampleRate": fake_engine.SAMPLE_RATE})
        self.assert_no_cors(headers)
        status, headers, _ = await self.health(ORIGIN)
        self.assertEqual(status, 200)
        self.assert_cors(headers)
        for origin in ("null", "http://localhost:4173"):
            result = await self.health(origin)
            self.assert_error(result, 403, "origin_not_allowed")
            self.assert_no_cors(result[1])

    async def test_20_preflight(self):
        headers = {"Origin": ORIGIN, "Access-Control-Request-Method": "POST",
                   "Access-Control-Request-Headers": "content-type"}
        status, got, _ = await self.request("OPTIONS", "/v1/speech", headers)
        self.assertEqual(status, 204)
        self.assertEqual(got["Access-Control-Allow-Origin"], ORIGIN)
        self.assertEqual(got["Access-Control-Allow-Methods"], "GET, POST, OPTIONS")
        self.assertEqual(got["Access-Control-Allow-Headers"], "Content-Type")
        for origin in (None, "null", "http://localhost:4173"):
            bad = {**headers, "Origin": origin} if origin else {"Access-Control-Request-Method": "POST"}
            result = await self.request("OPTIONS", "/v1/speech", bad)
            self.assert_error(result, 403, "origin_not_allowed")
            self.assert_no_cors(result[1])
        result = await self.request("OPTIONS", "/v1/speech", {"Origin": ORIGIN})
        self.assert_error(result, 400, "invalid_request")
        self.assertEqual(self.assert_audio(await self.speak(TEXT), TEXT), 2)  # no synthesis

    async def test_model_loads_once(self):
        for number in range(3):
            self.assertEqual(self.assert_audio(await self.speak(f"{TEXT} {number}"),
                                               f"{TEXT} {number}"), number + 2)

    async def test_listens_on_loopback_only(self):
        self.assertEqual(self.runner.addresses, [("127.0.0.1", self.port)])

    async def test_client_disconnect_does_not_leak_audio(self):
        with self.assertRaises(TimeoutError):
            async with asyncio.timeout(0.3):
                await self.speak("sleep:1 old text", "request-A-0001")
        result = await self.speak("new text", "request-B-0001")
        self.assert_audio(result, "new text", "request-B-0001")


class QueueTests(ServiceCase):
    deadline = 1.5

    async def timed(self, text, request_id):
        start = time.monotonic()
        result = await self.speak(text, request_id)
        return result, time.monotonic() - start

    async def test_18_stuck_request_does_not_block_a_later_deadline(self):
        first = asyncio.create_task(self.timed("hang forever", "request-A-0001"))
        await asyncio.sleep(0.3)
        second = asyncio.create_task(self.timed(TEXT, "request-B-0001"))
        await asyncio.sleep(0.2)
        async with asyncio.timeout(2):  # health still answers while A is stuck
            status, _, body = await self.health()
        self.assertEqual((status, json.loads(body)["status"]), (200, "ready"))
        (result_b, elapsed_b), (result_a, _) = await second, await first
        for result, request_id in ((result_a, "request-A-0001"), (result_b, "request-B-0001")):
            self.assert_error(result, 504, "synthesis_timeout", request_id)
            self.assert_cors(result[1])
        self.assertGreaterEqual(elapsed_b, self.deadline - 0.05)  # B's own deadline...
        self.assertLess(elapsed_b, self.deadline + 1.0)  # ...not A's (A never finishes)
        self.assertEqual(self.service.active.text, "hang forever")  # worker still busy with A
        self.assertEqual(len(self.service.queue), 0)  # B was removed and never starts

    async def test_late_result_is_discarded_and_expired_request_never_starts(self):
        first = asyncio.create_task(self.timed("sleep:2.2 A text", "request-A-0001"))
        await asyncio.sleep(0.2)
        second = asyncio.create_task(self.timed("B text", "request-B-0001"))
        result_a, _ = await first
        self.assert_error(result_a, 504, "synthesis_timeout", "request-A-0001")
        self.assertIsNotNone(self.service.active)  # A still occupies the worker
        result_b, _ = await second  # expires while waiting behind A
        self.assert_error(result_b, 504, "synthesis_timeout", "request-B-0001")
        # The client reuses A's id; the internal job number still keeps results apart.
        result_c, _ = await self.timed("C text", "request-A-0001")
        syntheses = self.assert_audio(result_c, "C text", "request-A-0001")
        self.assertEqual(syntheses, 3)  # warm-up, A, C: B never reached the engine


class LoadingTests(ServiceCase):
    factory = staticmethod(fake_engine.load_slow_warmup)
    wait_ready = False

    async def test_09_21_loading_until_warm_up_finishes(self):
        status, _, body = await self.health()
        self.assertEqual((status, json.loads(body)), (200, {"status": "loading"}))
        result = await self.speak(TEXT)
        self.assert_error(result, 503, "service_not_ready", RID)
        self.assert_cors(result[1])
        self.assert_error(await self.speak("a" * 501), 413, "text_too_long", RID)
        self.assert_error(await self.speak(" "), 400, "empty_text", RID)
        await self.wait_for("ready")
        # The warm-up was synthesis 1 and its audio was never returned.
        self.assertEqual(self.assert_audio(await self.speak(TEXT), TEXT), 2)


class FailedLoadTests(ServiceCase):
    factory = staticmethod(fake_engine.load_failing)
    wait_ready = False

    async def test_10_failed_load(self):
        await self.wait_for("failed")
        status, _, body = await self.health()
        self.assertEqual(json.loads(body), {"status": "failed", "error": "model_load_failed"})
        result = await self.speak(TEXT)
        self.assert_error(result, 503, "model_load_failed", RID)
        self.assert_cors(result[1])


class SilentWarmupTests(ServiceCase):
    factory = staticmethod(fake_engine.load_silent_warmup)
    wait_ready = False

    async def test_21_warm_up_without_audio_fails(self):
        await self.wait_for("failed")


class StartupLimitTests(ServiceCase):
    factory = staticmethod(fake_engine.load_hanging)
    startup_limit = 0.5
    wait_ready = False

    async def test_startup_limit_reports_failed_and_stops_the_worker(self):
        status, _, body = await self.health()
        self.assertEqual(json.loads(body)["status"], "loading")
        await self.wait_for("failed", timeout=5)
        self.assertFalse(self.service.process.is_alive())
        self.assert_error(await self.speak(TEXT), 503, "model_load_failed", RID)


class WorkerDeathTests(ServiceCase):
    async def test_worker_death(self):
        dying = asyncio.create_task(self.speak("die now", "request-A-0001"))
        await asyncio.sleep(0.1)
        waiting = asyncio.create_task(self.speak(TEXT, "request-B-0001"))
        self.assert_error(await dying, 500, "synthesis_failed", "request-A-0001")
        self.assert_error(await waiting, 503, "model_load_failed", "request-B-0001")
        status, _, body = await self.health()
        self.assertEqual(json.loads(body), {"status": "failed", "error": "model_load_failed"})
        self.assert_error(await self.speak(TEXT), 503, "model_load_failed", RID)


class UnitTests(unittest.TestCase):
    def test_neutralise(self):
        self.assertEqual(piper_worker.neutralise("a [[ b ]] c"), "a [ [ b ]] c")
        self.assertEqual(piper_worker.neutralise("[[[["), "[ [ [ [")
        self.assertEqual(piper_worker.neutralise("[a] b"), "[a] b")

    def test_piper_text_log_is_silenced_with_root_at_debug(self):
        names = ("piper_tts", "piper", "piper_tts.voice")
        saved = [(logging.getLogger(n).level, logging.getLogger(n).propagate,
                  logging.getLogger(n).disabled, list(logging.getLogger(n).handlers)) for n in names]
        root = logging.getLogger()
        stream, old_level = io.StringIO(), root.level
        handler = logging.StreamHandler(stream)
        root.addHandler(handler)
        root.setLevel(logging.DEBUG)
        try:
            piper_worker.silence_engine_logs()
            logging.getLogger("piper_tts.voice").debug("text=%s", "gizli metin")
            logging.getLogger("piper_tts.voice").setLevel(logging.DEBUG)
            logging.getLogger("piper_tts.voice").debug("text=%s", "gizli metin")
            logging.getLogger("piper_tts").error("text=%s", "gizli metin")
            logging.getLogger("control").debug("control line")
        finally:
            root.removeHandler(handler)
            root.setLevel(old_level)
            for name, (level, propagate, disabled, handlers) in zip(names, saved):
                logger = logging.getLogger(name)
                logger.setLevel(level)
                logger.propagate, logger.disabled, logger.handlers = propagate, disabled, handlers
        self.assertNotIn("gizli", stream.getvalue())
        self.assertIn("control line", stream.getvalue())

    def test_load_piper_rejects_unpinned_files(self):
        with tempfile.TemporaryDirectory() as root:
            model = Path(root) / "voice.onnx"
            with self.assertRaises(piper_worker.LoadError):
                piper_worker.load_piper(model)  # missing
            model.write_bytes(b"not the pinned model")
            Path(str(model) + ".json").write_text("{}", encoding="utf-8")
            with self.assertRaises(piper_worker.LoadError):
                piper_worker.load_piper(model)

    def test_http_process_never_imports_piper(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import piper_service; "
                "print(sorted(m for m in sys.modules if m.split('.')[0] in "
                "('piper_tts', 'piper', 'onnxruntime')))")
        output = subprocess.run([sys.executable, "-c", code, str(HERE.parent)],
                                capture_output=True, text=True, check=True).stdout
        self.assertEqual(output.strip(), "[]")

    def test_config_from_env(self):
        with tempfile.TemporaryDirectory() as root:
            model = str(Path(root) / "voice.onnx")
            Path(model).write_bytes(b"x")
            Path(model + ".json").write_text("{}", encoding="utf-8")
            config = piper_service.config_from_env({"SIGNBRIDGE_TTS_MODEL": model})
            self.assertEqual((config.port, config.origin, config.deadline, config.startup_limit),
                             (8001, "http://127.0.0.1:4173", 10.0, 60.0))
            bad = ({}, {"SIGNBRIDGE_TTS_MODEL": model + ".missing"},
                   {"SIGNBRIDGE_TTS_PORT": "0"}, {"SIGNBRIDGE_TTS_PORT": "80a"},
                   {"SIGNBRIDGE_TTS_PORT": "٨٠"},
                   {"SIGNBRIDGE_TTS_ORIGIN": "http://127.0.0.1:4173/"},
                   {"SIGNBRIDGE_TTS_ORIGIN": "*"},
                   {"SIGNBRIDGE_TTS_DEADLINE_SECONDS": "0"},
                   {"SIGNBRIDGE_TTS_DEADLINE_SECONDS": "nan"},
                   {"SIGNBRIDGE_TTS_STARTUP_LIMIT_SECONDS": "-1"})
            for extra in bad:
                env = {"SIGNBRIDGE_TTS_MODEL": model, **extra} if extra else {}
                with self.subTest(extra=extra), self.assertRaises(piper_service.ConfigError):
                    piper_service.config_from_env(env)


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def http(port, path, body=None, timeout=10):
    headers = {"Origin": ORIGIN, "Content-Type": "application/json"}
    data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


@unittest.skipIf(sys.platform == "win32", "sends SIGINT; check Ctrl+C manually on Windows")
class ProcessTests(unittest.TestCase):
    """The real entry point in a child process: logs, Ctrl+C and the port check."""
    SECRET = "Özel cümle XQ4471 çağrı"

    def launch(self, factory, port, model=None, extra_env=None):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        if model is None:
            model = str(Path(self.tmp.name) / "fake-voice.onnx")
            Path(model).write_bytes(b"x")
            Path(model + ".json").write_text("{}", encoding="utf-8")
        env = {**os.environ, "SIGNBRIDGE_TTS_MODEL": model, "SIGNBRIDGE_TTS_PORT": str(port),
               "SIGNBRIDGE_TTS_DEADLINE_SECONDS": "2", **(extra_env or {})}
        self.out = open(Path(self.tmp.name) / "out.txt", "w+", encoding="utf-8")
        self.addCleanup(self.out.close)
        process = subprocess.Popen([sys.executable, str(HERE / "run_service.py"), factory],
                                   env=env, stdout=self.out, stderr=subprocess.STDOUT)
        self.addCleanup(lambda: process.poll() is None and process.kill())
        return process

    def output(self):
        self.out.seek(0)
        return self.out.read()

    def wait_ready(self, port, timeout=30):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                if json.loads(http(port, "/v1/health", timeout=1)[1])["status"] == "ready":
                    return
            except (OSError, ValueError):
                pass
            time.sleep(0.1)
        self.fail("service did not become ready")

    def stop_and_check(self, process):
        process.send_signal(signal.SIGINT)
        self.assertEqual(process.wait(timeout=15), 0)
        output = self.output()
        pids = [int(line.rsplit(" ", 1)[1]) for line in output.splitlines()
                if "fake worker pid" in line]
        self.assertEqual(len(pids), 1)
        end = time.monotonic() + 5
        while pid_alive(pids[0]) and time.monotonic() < end:
            time.sleep(0.1)
        self.assertFalse(pid_alive(pids[0]), "worker outlived the service")
        return output

    def exercise(self, port):
        statuses = [
            http(port, "/v1/speech", {"requestId": "request-log-01", "text": self.SECRET})[0],
            http(port, "/v1/speech", {"requestId": "request-log-02", "text": "fail " + self.SECRET})[0],
            http(port, "/v1/speech", {"requestId": "request-log-03", "text": self.SECRET * 30})[0],
            http(port, "/v1/speech", ('{"text": "%s", oops' % self.SECRET).encode())[0],
            http(port, "/v1/speech", {"requestId": "bad id", "text": self.SECRET})[0],
        ]
        return statuses

    def test_logs_hold_no_request_text_and_ctrl_c_stops_the_worker(self):
        port = free_port()
        process = self.launch("load_debug", port)
        self.wait_ready(port)
        self.assertEqual(self.exercise(port), [200, 500, 413, 400, 400])
        output = self.stop_and_check(process)
        self.assertNotIn(self.SECRET, output)
        self.assertNotIn("XQ4471", output)
        self.assertIn("fake synthesis of", output)  # the worker's root logger is at DEBUG
        self.assertIn("speech requestId=request-log-01 chars=23 status=200", output)
        self.assertIn("speech requestId=request-log-02 chars=28 status=500", output)
        self.assertIn("speech requestId=- chars=- status=400", output)

    def test_ctrl_c_stops_a_stuck_worker(self):
        port = free_port()
        process = self.launch("load_debug", port)
        self.wait_ready(port)
        thread = threading.Thread(target=http, daemon=True,
                                  args=(port, "/v1/speech", {"requestId": "request-hang-1",
                                                             "text": "hang " + self.SECRET}))
        thread.start()
        time.sleep(0.5)
        self.stop_and_check(process)

    def test_busy_port_fails_clearly(self):
        # 0.0.0.0: on macOS a 127.0.0.1 bind with SO_REUSEADDR succeeds next to it.
        for address in ("127.0.0.1", "0.0.0.0"):
            with self.subTest(address=address), socket.socket() as busy:
                busy.bind((address, 0))
                busy.listen()
                process = self.launch("load_debug", busy.getsockname()[1])
                self.assertEqual(process.wait(timeout=15), 1)
                output = self.output()
                self.assertIn("already in use", output)
                self.assertNotIn("fake worker pid", output)  # no worker was started

    def test_missing_model_fails_clearly(self):
        process = self.launch("load_debug", free_port(), model="")
        self.assertEqual(process.wait(timeout=15), 2)
        self.assertIn("SIGNBRIDGE_TTS_MODEL is required", self.output())


if __name__ == "__main__":
    unittest.main()
