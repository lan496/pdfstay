"""Preview a local PDF in a browser and follow changes to the file."""

import argparse
import hashlib
import io
import json
import os
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import ClassVar
from urllib.parse import quote
from urllib.request import urlopen
from zipfile import ZipFile

VERSION = "6.5.438"
SHA256 = "55138aa33b5f1f6f68809895338b947f395f344eb6381d424b2420d6daa6a844"
CACHE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "pdfstay"
VIEWER = CACHE / f"pdfjs-{VERSION}"


def prepare_viewer():
    if (VIEWER / "web/viewer.html").exists():
        return
    url = f"https://github.com/mozilla/pdf.js/releases/download/v{VERSION}/pdfjs-{VERSION}-legacy-dist.zip"
    with urlopen(url, timeout=60) as response:
        archive = response.read()
    if hashlib.sha256(archive).hexdigest() != SHA256:
        raise ValueError("Unexpected SHA-256 for the PDF.js release")
    CACHE.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=CACHE) as tmp, ZipFile(io.BytesIO(archive)) as files:
        files.extractall(tmp)
        try:
            Path(tmp).rename(VIEWER)
        except OSError:
            # Another instance may have finished the same download first.
            if not (VIEWER / "web/viewer.html").is_file():
                raise


class Preview(SimpleHTTPRequestHandler):
    extensions_map: ClassVar[dict[str, str]] = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".mjs": "text/javascript",
    }

    def __init__(self, *args, pdf, view_key, **kwargs):
        self.pdf = pdf
        self.view_key = view_key
        super().__init__(*args, directory=VIEWER, **kwargs)

    def do_GET(self):
        if self.path == "/config.json":
            data = json.dumps(
                {"filename": self.pdf.name, "key": self.view_key}
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
            return
        super().do_GET()

    def end_headers(self):
        route = self.path.partition("?")[0]
        if route == "/viewer.js":
            # Installed files can share one mtime, so revalidation misses upgrades.
            self.send_header("Cache-Control", "no-store")
        elif route == "/main.pdf":
            name = quote(self.pdf.name)
            self.send_header("Content-Disposition", f"inline; filename*=UTF-8''{name}")
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def translate_path(self, path):
        route = path.partition("?")[0]
        if route == "/":
            return str(Path(__file__).with_suffix(".html"))
        if route == "/viewer.js":
            return str(Path(__file__).with_suffix(".js"))
        if route == "/main.pdf" and self.pdf.is_file():
            return str(self.pdf)
        return super().translate_path(path)

    def do_HEAD(self):
        # A second-resolution Last-Modified can miss consecutive saves.
        if self.path != "/main.pdf":
            return super().do_HEAD()
        try:
            info = self.pdf.stat()
        except FileNotFoundError:
            self.send_response_only(404)
        else:
            self.send_response_only(200)
            self.send_header("ETag", f'"{info.st_mtime_ns}-{info.st_size}"')
        self.end_headers()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="PDF to watch, which may not exist yet")
    parser.add_argument(
        "--port",
        type=int,
        default=8002,
        help="local port (default 8002, 0 for any free port)",
    )
    parser.add_argument(
        "--view-key", help="browser storage key for the reading position"
    )
    args = parser.parse_args()
    pdf = args.file.expanduser().absolute()
    if pdf.suffix.lower() != ".pdf" or (pdf.exists() and not pdf.is_file()):
        parser.error("expected a PDF file")
    if not 0 <= args.port <= 65535:
        parser.error("port must be between 0 and 65535")
    view_key = args.view_key or "pdfstay:" + hashlib.sha256(bytes(pdf)).hexdigest()
    prepare_viewer()
    handler = partial(Preview, pdf=pdf, view_key=view_key)
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as server:
        print(f"Preview at http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
