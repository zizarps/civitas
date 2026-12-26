"""In-memory Redis for development without Docker: python -m devtools.redis_server.

Never used in production or CI, which run a real Redis.
"""

import select
import sys
from typing import Any

from fakeredis import TcpFakeServer
from fakeredis._clients._tcp_server import TCPFakeRequestHandler


class _PollingReader:
    """fakeredis needs non-blocking reads to deliver Pub/Sub, and gets them through
    fcntl, which Windows lacks. Polling the unbuffered socket has the same effect."""

    def __init__(self, reader: Any) -> None:
        self._reader = reader

    def readline(self) -> bytes:
        readable, _, _ = select.select([self._reader], [], [], 0)
        return self._reader.readline() if readable else b""

    def __getattr__(self, name: str) -> Any:
        return getattr(self._reader, name)


class _WindowsHandler(TCPFakeRequestHandler):
    rbufsize = 0

    def setup(self) -> None:
        super().setup()
        self.rfile = _PollingReader(self.rfile)


def create_server(port: int) -> TcpFakeServer:
    server = TcpFakeServer(("127.0.0.1", port), server_type="redis")
    server.daemon_threads = True  # Open connections must not keep the process alive.
    if sys.platform == "win32":
        server.RequestHandlerClass = _WindowsHandler
    return server


if __name__ == "__main__":
    print("In-memory Redis on 127.0.0.1:6379", flush=True)
    create_server(6379).serve_forever()
