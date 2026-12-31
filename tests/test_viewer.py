"""Exercise the installed CLI and PDF.js with locally generated PDFs."""

import subprocess
import tempfile
import unittest
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


class ViewerTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.pdf = Path(directory.name) / "main.pdf"
        playwright = sync_playwright().start()
        self.addCleanup(playwright.stop)
        self.browser = playwright.chromium.launch()
        self.addCleanup(self.browser.close)
        self.page = self.browser.new_page(viewport={"width": 1280, "height": 800})
        self.page.set_default_timeout(8000)
        # Keep the user's system clipboard untouched.
        self.page.add_init_script("""
            Object.defineProperty(navigator, "clipboard", {
              value: {writeText: async text => {window.copied = text}}
            })
        """)

    def build_pdf(self, revision, tagged=False):
        page = self.browser.new_page()
        page.set_content(f"""
            <style>
              @page {{ size: 600pt 840pt; margin: 0 }}
              body {{ margin: 0; font-size: 12pt }}
              section {{ break-before: page; position: relative }}
              span {{ position: absolute; top: 200pt; left: 90pt }}
            </style>
            <section>Title page</section>
            <section>
              <span style="left: 45pt">42</span>
              <span>Selected passage {revision}</span>
              <span style="left: 525pt; top: 250pt">(7)</span>
            </section>
            <section>Last page</section>
        """)
        other = self.pdf.with_suffix(".tmp")
        page.pdf(path=other, prefer_css_page_size=True, tagged=tagged)
        other.replace(self.pdf)
        page.close()

    def open_viewer(self, *options):
        server = subprocess.Popen(
            ["pdfstay", str(self.pdf), "--port", "0", *options],
            stdout=subprocess.PIPE,
            text=True,
        )
        self.addCleanup(server.stdout.close)
        self.addCleanup(server.wait, 5)
        self.addCleanup(server.terminate)
        url = server.stdout.readline().split()[-1]
        self.page.goto(url)
        self.viewer = self.page.frame_locator("iframe")

    def test_first_build_and_filename(self):
        self.pdf = self.pdf.with_name("改稿 draft #2.pdf")
        self.open_viewer("--view-key", "review")
        expect(self.page).to_have_title(f"{self.pdf.name} — pdfstay")
        self.assertEqual(self.page.request.head(self.page.url + "main.pdf").status, 404)
        self.build_pdf("first")
        self.viewer.get_by_text("Title page", exact=True).wait_for()
        self.page.wait_for_function("localStorage.getItem('review') !== null")
        self.assertEqual(
            self.page.request.get(self.page.url + "main.pdf").body(),
            self.pdf.read_bytes(),
        )
        self.assertEqual(
            self.page.request.get(self.page.url + "another.pdf").status, 404
        )

    def test_references_in_tagged_pdf(self):
        self.build_pdf("tagged", tagged=True)
        self.open_viewer()
        for ref in ["L42", "Eq. (7)"]:
            self.viewer.locator(f'[data-ref="{ref}"]').click()
            self.assertEqual(self.page.evaluate("copied"), f"main.pdf p.2 {ref}\n")

    def test_quotes_and_reload(self):
        self.pdf = self.pdf.with_name("draft #1.pdf")
        self.build_pdf("before")
        self.open_viewer()
        self.viewer.get_by_text("Title page", exact=True).wait_for()
        frame = self.page.locator("iframe").element_handle().content_frame()
        frame.evaluate("""() => {
            const viewer = PDFViewerApplication.pdfViewer;
            viewer.currentScaleValue = "1.5";
            viewer.currentPageNumber = 2;
            viewer.container.scrollTop += 190;
        }""")
        self.viewer.locator('[data-ref="L42"]').wait_for()
        text = self.viewer.get_by_text("Selected passage before", exact=True)
        text.evaluate("""span => {
            span.dispatchEvent(new PointerEvent("pointerdown", {bubbles: true}));
            const range = document.createRange();
            range.selectNodeContents(span.firstChild);
            document.getSelection().addRange(range);
            span.dispatchEvent(new PointerEvent("pointerup", {bubbles: true}));
        }""")
        self.page.wait_for_function("window.copied !== undefined")
        self.assertEqual(
            self.page.evaluate("copied"),
            "draft #1.pdf p.2 L42\n> Selected passage before\n",
        )
        for ref in ["L42", "Eq. (7)"]:
            self.viewer.locator(f'[data-ref="{ref}"]').click()
            self.assertEqual(self.page.evaluate("copied"), f"draft #1.pdf p.2 {ref}\n")

        position = """() => {
            const viewer = PDFViewerApplication.pdfViewer;
            return [viewer.currentPageNumber, viewer.currentScaleValue, viewer.container.scrollTop];
        }"""
        before = frame.evaluate(position)
        self.assertEqual(before[:2], [2, "1.5"])
        self.build_pdf("after")
        self.viewer.get_by_text("Selected passage after", exact=True).wait_for()
        after = frame.evaluate(position)
        self.assertEqual(after[:2], before[:2])
        self.assertAlmostEqual(after[2], before[2], delta=2)

        self.page.reload()
        self.viewer.get_by_text("Selected passage after", exact=True).wait_for()
        restored = (
            self.page.locator("iframe")
            .element_handle()
            .content_frame()
            .evaluate(position)
        )
        self.assertEqual(restored[:2], before[:2])
        self.assertAlmostEqual(restored[2], before[2], delta=2)


if __name__ == "__main__":
    unittest.main()
