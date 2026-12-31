# pdfstay

Read a PDF in your browser while you edit its source. When the file changes,
pdfstay reopens it at the same page, scroll position and zoom level. Select
text to copy a passage with its location for a review comment.

![Editing a Typst draft while pdfstay keeps the page in place, then selecting a sentence to copy it with its page and line numbers](docs/demo.gif)

## Run

From this checkout, with Python 3.10 or later and [uv](https://docs.astral.sh/uv/), run

```sh
uvx --from . pdfstay path/to/draft.pdf
```

Open [http://127.0.0.1:8002/](http://127.0.0.1:8002/) and keep your usual
build command running separately. You can start pdfstay before the first
build. Press Ctrl+C in the terminal to stop the server.

To use the command from any directory, install it from this checkout.

```sh
uv tool install .
pdfstay draft.pdf --port 0
```

Use `--port 0` to pick a free port, or specify a fixed port to reuse the
same browser storage across sessions. The browser saves the view per PDF
path and port. Pass `--view-key draft` to keep the same view if you rename
the PDF. If the text moves to a different page, the viewer stays at the
saved page and relative offset.

On first use, pdfstay downloads a pinned [PDF.js](https://github.com/mozilla/pdf.js)
release from GitHub, verifies its SHA-256 checksum and caches it under
`$XDG_CACHE_HOME/pdfstay` (default `~/.cache/pdfstay`). The server listens
on `127.0.0.1` and serves the selected PDF locally.

## Copy a reference

Drag to select text. The viewer copies the filename, page and selected
passage to the clipboard. For example, a line-numbered draft might give

```text
draft.pdf p.2 L42
> Selected passage
```

If your browser blocks automatic copying, click the button that appears
or press Ctrl+Enter (⌘+Enter on macOS). You can also click a detected
line or equation number to copy just the reference. Detection relies on
numbers in the left margin and parenthesized numbers in the right margin
of a single-column PDF with selectable text.

## Test

The browser tests generate their own PDFs in Chromium and use a mock clipboard.

```sh
uv run --no-project --with playwright playwright install chromium
uv run --no-project --with . --with playwright python -m unittest discover -s tests -v
```

With Node.js installed, type-check the browser script, which carries its types
in JSDoc comments and needs no build step.

```sh
npx -p typescript@7.1.2 tsc -p .
```
