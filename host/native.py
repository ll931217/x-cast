"""Owned, synchronous transport for Blood operations used by Qt and providers."""

import atexit
import json
import os
import socket
import subprocess
import threading
from pathlib import Path

_BINARY = Path(__file__).resolve().parents[1] / "xcast"
_LIMIT = 64 * 1024 * 1024
_lock = threading.Lock()
_child = None
_channel = None


@atexit.register
def close():
    global _channel, _child
    if _channel is not None:
        _channel.close()
        _channel = None
    if _child is not None:
        try:
            _child.wait(timeout=0.5)
        except subprocess.TimeoutExpired:
            _child.kill()
            _child.wait()
        _child = None


def _connect():
    global _channel, _child
    parent, child = socket.socketpair()
    with child, parent:
        parent.settimeout(5)
        _child = subprocess.Popen([_BINARY, "core"], stdin=child, stdout=child)
        _channel = parent.makefile("rwb")


def request(method, payload):
    """Pass compact JSON directly from QML without reparsing large candidate lists."""
    if not method.isidentifier() or "\n" in payload or "\r" in payload:
        raise ValueError("Expected one operation and one line of JSON")
    frame = f"{method} {payload}\n".encode()
    if len(frame) > _LIMIT:
        raise ValueError("Blood request exceeds 64 MiB")
    with _lock:
        if _child is None or _child.poll() is not None:
            close()
            _connect()
        try:
            _channel.write(frame)
            _channel.flush()
            reply = _channel.readline(_LIMIT + 1)
            if not reply.endswith(b"\n") or len(reply) > _LIMIT:
                raise RuntimeError("Incomplete or oversized reply from Blood")
            return reply.decode()
        except (OSError, RuntimeError, UnicodeError):
            close()
            raise


def invoke(method, payload):
    result = json.loads(request(method, json.dumps(payload, ensure_ascii=False)))
    if isinstance(result, dict) and "error" in result:
        if result.get("type") == "TypeError":
            raise TypeError(result["error"])
        if result.get("type") == "ValueError":
            raise ValueError(result["error"])
    return result


def config_directory():
    """Read only path variables, including overrides changed after startup."""
    env = {
        "HOME": str(Path.home()),
        "XDG_CONFIG_HOME": os.environ.get("XDG_CONFIG_HOME", ""),
        "X_CAST_CONFIG_DIR": os.environ.get("X_CAST_CONFIG_DIR", ""),
    }
    return Path(invoke("paths", {"op": "config", "args": [env]}))
