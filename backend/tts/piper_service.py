"""SB-70: local Piper text-to-speech service.

Implements docs/SB-68_Piper_TTS_Service_Contract.md. This HTTP process never
imports Piper: one spawned worker process (piper_worker.py) loads the voice once
and synthesises one request at a time. Start it with:

    python backend/tts/piper_service.py

Configuration (environment variables) is documented in docs/SB-70_Local_Piper_Service.md.
"""
import asyncio
import collections
import itertools
import json
import logging
import math
import multiprocessing
import os
import re
import socket
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

from aiohttp import web

import piper_worker

HOST = "127.0.0.1"  # fixed; never configurable
MAX_TEXT = 500  # Unicode code points after trimming
MAX_BODY = 64 * 1024  # raw body bytes; far above any valid request
REQUEST_ID = re.compile(r"[A-Za-z0-9-]{8,64}")
LOG = logging.getLogger("signbridge.tts")

MESSAGES = {
    "invalid_request": "Request body is not valid.",
    "empty_text": "Text is empty after trimming.",
    "text_too_long": "Text exceeds 500 Unicode code points.",
    "unsupported_media_type": "Content-Type must be application/json.",
    "origin_not_allowed": "Origin is not allowed.",
    "service_not_ready": "Voice model is still loading.",
    "model_load_failed": "Voice model is not available.",
    "synthesis_failed": "Speech could not be generated.",
    "synthesis_timeout": "Speech was not generated before the deadline.",
    "not_found": "Unknown path.",
    "method_not_allowed": "Method not allowed.",
}


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Config:
    model: str
    port: int = 8001
    origin: str = "http://127.0.0.1:4173"
    deadline: float = 10.0  # agreed starting value (SB-70 document)
    startup_limit: float = 60.0  # agreed starting value (SB-70 document)


def _seconds(env, name, default):
    raw = env.get(name)
    if raw is None:
        return default
    try:
        value = float(raw)
    except ValueError:
        value = math.nan
    if not (math.isfinite(value) and value > 0):
        raise ConfigError(f"{name} must be a positive number of seconds")
    return value


def config_from_env(env=os.environ):
    model = env.get("SIGNBRIDGE_TTS_MODEL")
    if not model:
        raise ConfigError("SIGNBRIDGE_TTS_MODEL is required (path to the .onnx voice)")
    if not Path(model).is_file() or not Path(model + ".json").is_file():
        raise ConfigError("SIGNBRIDGE_TTS_MODEL must name an existing .onnx file "
                          "with its .onnx.json next to it")
    port = env.get("SIGNBRIDGE_TTS_PORT", "8001")
    if not (port.isascii() and port.isdigit() and 1 <= int(port) <= 65535):
        raise ConfigError("SIGNBRIDGE_TTS_PORT must be a port number")
    origin = env.get("SIGNBRIDGE_TTS_ORIGIN", Config.origin)
    if not re.fullmatch(r"https?://[^/*\s]+", origin):
        raise ConfigError("SIGNBRIDGE_TTS_ORIGIN must be one exact origin such as "
                          "http://127.0.0.1:4173 (no path, no trailing slash, no *)")
    return Config(model=model, port=int(port), origin=origin,
                  deadline=_seconds(env, "SIGNBRIDGE_TTS_DEADLINE_SECONDS", Config.deadline),
                  startup_limit=_seconds(env, "SIGNBRIDGE_TTS_STARTUP_LIMIT_SECONDS",
                                         Config.startup_limit))


class Job:
    def __init__(self, number, text, deadline, future):
        self.number, self.text, self.deadline, self.future = number, text, deadline, future


class Service:
    """Owns the worker process, its state and the sequential job queue."""

    def __init__(self, config, engine_factory=piper_worker.load_piper):
        self.config = config
        self.engine_factory = engine_factory
        self.state = "loading"
        self.info = None
        self.queue = collections.deque()
        self.active = None  # the job the worker is busy with, even after its 504
        self.numbers = itertools.count(1)
        self.process = None
        self.stopping = False

    def start(self):
        self.loop = asyncio.get_running_loop()
        self.started_at = self.loop.time()
        context = multiprocessing.get_context("spawn")
        self.conn, child = context.Pipe()
        self.process = context.Process(target=piper_worker.run, name="piper-worker", daemon=True,
                                       args=(child, self.engine_factory, self.config.model))
        self.process.start()
        child.close()
        self.reader = threading.Thread(target=self._read, name="piper-reader", daemon=True)
        self.reader.start()
        self.startup_timer = self.loop.call_later(self.config.startup_limit, self._startup_expired)

    def _read(self):
        """Blocking reads happen here, never on the event loop."""
        while True:
            try:
                message = self.conn.recv()
            except Exception:
                message = ("exit",)
            try:
                self.loop.call_soon_threadsafe(self._on_message, message)
            except RuntimeError:
                return  # event loop already closed
            if message[0] == "exit":
                return

    def _on_message(self, message):
        kind = message[0]
        if kind == "ready" and self.state == "loading":
            self.state, self.info = "ready", message[1]
            self.startup_timer.cancel()
            LOG.info("voice ready after %.2f s (sample rate %d Hz)",
                     self.loop.time() - self.started_at, self.info["sampleRate"])
            self._dispatch()
        elif kind in ("done", "error"):
            job = self.active
            if job is None or job.number != message[1]:
                return
            self.active = None
            if not job.future.done():  # a timed-out or abandoned job's result is discarded
                job.future.set_result(message[2] if kind == "done" else "synthesis_failed")
            self._dispatch()
        elif kind in ("failed", "exit") and not self.stopping:
            self._fail("worker stopped" if kind == "exit" else "voice could not be loaded")

    def _fail(self, reason):
        if self.state != "failed":
            LOG.error("service failed: %s; restart the service", reason)
        self.state, self.info = "failed", None
        self.startup_timer.cancel()
        if self.active is not None and not self.active.future.done():
            self.active.future.set_result("synthesis_failed")
        self.active = None
        while self.queue:
            job = self.queue.popleft()
            if not job.future.done():
                job.future.set_result("model_load_failed")

    def _startup_expired(self):
        if self.state == "loading":
            self._fail("startup limit exceeded")
            self._stop_worker(graceful=False)

    def _dispatch(self):
        while self.active is None and self.queue and self.state == "ready":
            job = self.queue.popleft()
            # Recheck right before sending: an expired or abandoned job never starts.
            if job.future.done() or self.loop.time() >= job.deadline:
                continue
            self.active = job
            try:
                self.conn.send((job.number, job.text))
            except Exception:
                self._fail("worker stopped")

    async def synthesize(self, text, deadline):
        """Return WAV bytes or an error code; raise TimeoutError at the deadline."""
        job = Job(next(self.numbers), text, deadline, self.loop.create_future())
        self.queue.append(job)
        self._dispatch()
        try:
            async with asyncio.timeout_at(deadline):
                return await job.future
        finally:
            if job in self.queue:
                self.queue.remove(job)

    def health(self):
        if self.state == "ready":
            return {"status": "ready", **self.info}
        if self.state == "failed":
            return {"status": "failed", "error": "model_load_failed"}
        return {"status": "loading"}

    def _stop_worker(self, graceful=True):
        process = self.process
        if process is None or process.exitcode is not None:
            return
        if graceful:
            try:
                self.conn.send(None)
            except Exception:
                pass
            process.join(1)
        if process.is_alive():
            process.terminate()  # stuck in synthesis or loading
            process.join(2)
        if process.is_alive():
            process.kill()
            process.join()

    async def stop(self):
        self.stopping = True
        if self.process is None:
            return
        self.startup_timer.cancel()
        await asyncio.to_thread(self._stop_worker)  # joins without blocking the loop
        await asyncio.to_thread(self.reader.join, 2)
        self.conn.close()
        for job in [self.active, *self.queue]:
            if job is not None and not job.future.done():
                job.future.set_result("model_load_failed")


def error(status, code, request_id=None):
    body = {"error": {"code": code, "message": MESSAGES[code], "requestId": request_id}}
    response = web.json_response(body, status=status)
    if request_id is not None:
        response.headers["X-Request-Id"] = request_id
    return response


async def read_body(request):
    """Return the raw body, or None if it is larger than MAX_BODY."""
    if request.content_length is not None and request.content_length > MAX_BODY:
        return None
    chunks, size = [], 0
    while chunk := await request.content.readany():
        size += len(chunk)
        if size > MAX_BODY:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


def parse_body(raw):
    """Return (requestId or None, text or None). Anything malformed gives None."""
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None, None
    if not isinstance(data, dict):
        return None, None
    request_id = data.get("requestId")
    if not (isinstance(request_id, str) and REQUEST_ID.fullmatch(request_id)):
        return None, None
    text = data.get("text")
    if not isinstance(text, str):
        return request_id, None
    try:
        text.encode("utf-8")  # rejects lone surrogates such as "\ud800"
    except UnicodeEncodeError:
        return request_id, None
    return request_id, text


SERVICE = web.AppKey("service", Service)
RECEIVED = web.RequestKey("received", float)  # loop time when the request arrived
REQUEST_ID_KEY = web.RequestKey("request_id", str)  # set once a valid id was read
CHARS = web.RequestKey("chars", int)  # trimmed text length, for the log


async def speech(request):
    service = request.app[SERVICE]
    if request.headers.get("Origin") != service.config.origin:
        return error(403, "origin_not_allowed")
    if request.content_type != "application/json":
        return error(415, "unsupported_media_type")
    deadline = request[RECEIVED] + service.config.deadline
    try:
        async with asyncio.timeout_at(deadline):
            raw = await read_body(request)
    except TimeoutError:
        return error(504, "synthesis_timeout")
    if raw is None:
        return error(413, "text_too_long")
    request_id, text = parse_body(raw)
    if request_id is None:
        return error(400, "invalid_request")
    request[REQUEST_ID_KEY] = request_id
    if text is None:
        return error(400, "invalid_request", request_id)
    text = text.strip()
    request[CHARS] = len(text)
    if not text:
        return error(400, "empty_text", request_id)
    if len(text) > MAX_TEXT:
        return error(413, "text_too_long", request_id)
    if service.state != "ready":
        code = "service_not_ready" if service.state == "loading" else "model_load_failed"
        return error(503, code, request_id)
    try:
        result = await service.synthesize(text, deadline)
    except TimeoutError:
        return error(504, "synthesis_timeout", request_id)
    if result == "model_load_failed":
        return error(503, result, request_id)
    if result == "synthesis_failed":
        return error(500, result, request_id)
    return web.Response(body=result, content_type="audio/wav",
                        headers={"X-Request-Id": request_id, "Cache-Control": "no-store"})


async def speech_preflight(request):
    if request.headers.get("Origin") != request.app[SERVICE].config.origin:
        return error(403, "origin_not_allowed")
    if request.headers.get("Access-Control-Request-Method") != "POST":
        return error(400, "invalid_request")
    return web.Response(status=204, headers={"Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                                             "Access-Control-Allow-Headers": "Content-Type"})


async def health(request):
    service = request.app[SERVICE]
    origin = request.headers.get("Origin")
    if origin is not None and origin != service.config.origin:
        return error(403, "origin_not_allowed")
    return web.json_response(service.health())


@web.middleware
async def contract_middleware(request, handler):
    """Deadline start, JSON errors only, CORS for the allowed origin, payload-free logs."""
    loop = asyncio.get_running_loop()
    request[RECEIVED] = loop.time()  # before the body is read
    status = "aborted"
    try:
        try:
            response = await handler(request)
        except web.HTTPException as exc:
            code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status, "invalid_request")
            response = error(exc.status if exc.status in (404, 405) else 400, code)
        except Exception:
            response = error(500, "synthesis_failed", request.get(REQUEST_ID_KEY))
        if request.headers.get("Origin") == request.app[SERVICE].config.origin:
            response.headers["Access-Control-Allow-Origin"] = request.headers["Origin"]
            response.headers["Access-Control-Expose-Headers"] = "X-Request-Id"
        status = response.status
        return response
    finally:
        if request.method == "POST" and request.path == "/v1/speech":
            LOG.info("speech requestId=%s chars=%s status=%s duration_ms=%d",
                     request.get(REQUEST_ID_KEY, "-"), request.get(CHARS, "-"), status,
                     (loop.time() - request[RECEIVED]) * 1000)


def create_app(service):
    app = web.Application(middlewares=[contract_middleware], client_max_size=MAX_BODY)
    app[SERVICE] = service
    app.router.add_get("/v1/health", health)
    app.router.add_post("/v1/speech", speech)
    app.router.add_route("OPTIONS", "/v1/speech", speech_preflight)
    return app


def bind(port):
    """Bind 127.0.0.1 only; fail instead of choosing another port."""
    if port:
        # Something already answers here, possibly bound to 0.0.0.0: on macOS the
        # bind below would otherwise succeed next to it.
        try:
            socket.create_connection((HOST, port), timeout=1).close()
        except OSError:
            pass
        else:
            raise OSError("port in use")
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:  # allow a quick restart despite TIME_WAIT connections
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((HOST, port))
        sock.listen(128)
    except OSError:
        sock.close()
        raise
    sock.setblocking(False)
    return sock


async def start(config, sock, engine_factory=piper_worker.load_piper):
    service = Service(config, engine_factory)
    runner = web.AppRunner(create_app(service), access_log=None,
                           handler_cancellation=True, shutdown_timeout=1.0)
    await runner.setup()
    service.start()
    await web.SockSite(runner, sock).start()
    return service, runner


async def stop(service, runner):
    await service.stop()
    await runner.cleanup()


async def serve(config, sock, engine_factory):
    service, runner = await start(config, sock, engine_factory)
    LOG.info("listening on http://%s:%d (allowed origin %s, deadline %.1f s, startup limit %.1f s)",
             HOST, sock.getsockname()[1], config.origin, config.deadline, config.startup_limit)
    try:
        await asyncio.Event().wait()
    finally:
        LOG.info("stopping")
        await stop(service, runner)


def quiet_framework_logs():
    """Framework error logs can include tracebacks; keep them out of the output."""
    for name in ("aiohttp", "asyncio"):
        logging.getLogger(name).setLevel(logging.CRITICAL)


def main(engine_factory=piper_worker.load_piper):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    quiet_framework_logs()
    try:
        config = config_from_env()
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        sock = bind(config.port)
    except OSError:
        print(f"error: port {config.port} on {HOST} is already in use. Stop the program "
              "using it or set SIGNBRIDGE_TTS_PORT; no other port is chosen.", file=sys.stderr)
        return 1
    try:
        asyncio.run(serve(config, sock, engine_factory))
    except KeyboardInterrupt:
        pass
    LOG.info("stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
