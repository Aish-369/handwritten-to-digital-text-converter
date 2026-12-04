"""End-to-end tests for the PHP public gateway using a deterministic mock worker.

These tests exercise PHP's real HTTP upload/JSON handling and cURL forwarding.
They do not load or validate the Bodhan OCR model.
"""
from __future__ import annotations

import base64
import json
import os
import shutil
import socket
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
PHP_ENTRYPOINT = ROOT / "backend" / "public" / "index.php"
API_TOKEN = "integration-api-token"
WORKER_TOKEN = "integration-worker-token"


class MockWorkerHandler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802
        if self.headers.get("Authorization") != f"Bearer {WORKER_TOKEN}":
            self.send_error(401)
            return
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        if self.path == "/internal/ocr":
            if b'name="file"' not in body or b'name="content_type"' not in body:
                self.send_error(400, "multipart upload fields missing")
                return
            payload = {
                "conversion_id": "mock-conversion",
                "status": "review_required",
                "review_required": True,
                "pages": [],
                "document": {"schema_version": "1.0", "pages": []},
            }
        elif self.path == "/internal/export":
            request = json.loads(body.decode("utf-8"))
            if request.get("approved") is not True:
                self.send_error(422)
                return
            payload = {"status": "generated", "files": [{"format": "pdf", "filename": "mock.pdf"}]}
        else:
            self.send_error(404)
            return
        encoded = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, format: str, *args: object) -> None:
        return


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture(scope="module")
def running_services():
    php = shutil.which("php")
    if php is None:
        pytest.skip("PHP CLI is required for the PHP gateway integration tests.")
    if not PHP_ENTRYPOINT.is_file():
        pytest.fail(f"PHP entrypoint not found: {PHP_ENTRYPOINT}")

    worker = ThreadingHTTPServer(("127.0.0.1", 0), MockWorkerHandler)
    worker_thread = threading.Thread(target=worker.serve_forever, daemon=True)
    worker_thread.start()

    php_port = _free_port()
    env = os.environ.copy()
    env.update({
        "API_ACCESS_TOKEN": API_TOKEN,
        "OCR_WORKER_TOKEN": WORKER_TOKEN,
        "OCR_WORKER_URL": f"http://127.0.0.1:{worker.server_port}",
        "MAX_UPLOAD_MB": "2",
    })
    process = subprocess.Popen(
        [php, "-S", f"127.0.0.1:{php_port}", str(PHP_ENTRYPOINT)],
        cwd=str(PHP_ENTRYPOINT.parent),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base_url = f"http://127.0.0.1:{php_port}"
    try:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if process.poll() is not None:
                pytest.fail("PHP development server exited before becoming ready.")
            try:
                response = httpx.post(
                    f"{base_url}/api/export",
                    headers={"Authorization": f"Bearer {API_TOKEN}"},
                    json={"approved": False, "text": "probe", "formats": ["pdf"]},
                    timeout=1,
                )
                if response.status_code == 422:
                    break
            except httpx.HTTPError:
                time.sleep(0.1)
        else:
            pytest.fail("PHP development server did not become ready.")
        yield base_url
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
        worker.shutdown()
        worker.server_close()
        worker_thread.join(timeout=2)


def test_php_convert_upload_reaches_authenticated_worker(running_services: str) -> None:
    # Valid 1x1 PNG; PHP's fileinfo and is_uploaded_file checks run for real.
    png = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/"
        "l6sAAAAASUVORK5CYII="
    )
    response = httpx.post(
        f"{running_services}/api/convert",
        headers={"Authorization": f"Bearer {API_TOKEN}"},
        files={"file": ("sample.png", png, "image/png")},
        timeout=10,
    )
    assert response.status_code == 200, response.text
    payload = response.json()["data"]
    assert payload["conversion_id"] == "mock-conversion"
    assert payload["status"] == "review_required"
    assert payload["review_required"] is True


def test_php_export_forwards_only_explicitly_approved_content(running_services: str) -> None:
    response = httpx.post(
        f"{running_services}/api/export",
        headers={"Authorization": f"Bearer {API_TOKEN}"},
        json={"approved": True, "text": "Reviewed sample text", "formats": ["pdf"]},
        timeout=10,
    )
    assert response.status_code == 200, response.text
    payload = response.json()["data"]
    assert payload["status"] == "generated"
    assert payload["files"][0]["filename"] == "mock.pdf"


def test_php_export_rejects_unapproved_content(running_services: str) -> None:
    response = httpx.post(
        f"{running_services}/api/export",
        headers={"Authorization": f"Bearer {API_TOKEN}"},
        json={"approved": False, "text": "Do not export", "formats": ["pdf"]},
        timeout=10,
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "approval_required"
