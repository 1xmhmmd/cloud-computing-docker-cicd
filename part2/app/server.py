"""HTTP API for the lab queue."""

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from app.queue import join as file_join
from app.queue import take as file_take



def serve(
    host: str,
    port: int,
    data_dir: str,
    queue_backend: str | None = None,
) -> None:
    backend = queue_backend or os.environ.get("QUEUE_BACKEND", "file").lower()

    if backend not in {"file", "postgres"}:
        raise ValueError(f"Unsupported QUEUE_BACKEND: {backend}")

    queue_path = Path(data_dir) / "queue.txt"
    queue_path.parent.mkdir(parents=True, exist_ok=True)

    if backend == "postgres":
        from app import queue_postgres

        # Create tables before accepting requests.
        queue_postgres.init_db()

        def join_queue(name: str) -> int:
            return queue_postgres.join(name)

        def take_queue() -> str:
            return queue_postgres.take()

        def check_health() -> bool:
            return queue_postgres.check_connection()

    else:
        def join_queue(name: str) -> int:
            return file_join(queue_path, name)

        def take_queue() -> str:
            return file_take(queue_path)

        def check_health() -> bool:
            return True

    class QueueHandler(BaseHTTPRequestHandler):

        def send_text(self, status: int, message: str) -> None:
            body = message.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/health":
                try:
                    if check_health():
                        self.send_text(200, "ok")
                    else:
                        self.send_text(503, "database unavailable")
                except Exception:
                    self.send_text(503, "database unavailable")
            else:
                self.send_text(404, "not found")

        def do_POST(self) -> None:
            if self.path == "/join":
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    payload = self.rfile.read(length).decode("utf-8")
                    data = json.loads(payload)

                    if not isinstance(data, dict):
                        raise ValueError("Invalid JSON object")

                    name = data.get("name")
                    if not isinstance(name, str):
                        raise ValueError("Name must be a string")

                    ticket = join_queue(name)
                    self.send_text(200, str(ticket))

                except (ValueError, json.JSONDecodeError):
                    self.send_text(400, "invalid name or JSON")

            elif self.path == "/next":
                try:
                    name = take_queue()
                    self.send_text(200, name)
                except LookupError:
                    self.send_text(404, "empty")

            else:
                self.send_text(404, "not found")

    class QueueHTTPServer(ThreadingHTTPServer):
        request_queue_size = 256
        daemon_threads = True

    server = QueueHTTPServer((host, port), QueueHandler)
    server.serve_forever()

def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    data_dir = os.environ.get("DATA_DIR", "/data")
    backend = os.environ.get("QUEUE_BACKEND", "file")
    serve("0.0.0.0", port, data_dir, backend)


if __name__ == "__main__":
    main()
