/**
 * The parts of the PDF.js viewer used here, declared by hand to match the pinned version.
 *
 * @typedef {{ div: HTMLElement }} PageView
 * @typedef {{
 *   container: HTMLElement,
 *   currentPageNumber: number,
 *   currentScaleValue: string,
 *   getPageView(index: number): PageView,
 * }} PDFViewer
 * @typedef {{
 *   on(name: "textlayerrendered", listener: (event: { pageNumber: number }) => void): void,
 *   on(name: "documentinit" | "updateviewarea" | "pagesdestroy", listener: () => void): void,
 * }} EventBus
 * @typedef {{
 *   initializedPromise: Promise<void>,
 *   isInitialViewSet: boolean,
 *   pagesCount: number,
 *   eventBus: EventBus,
 *   pdfViewer: PDFViewer,
 *   viewsManager: { visibleView: number, switchView(view: number, forceOpen?: boolean): void },
 *   open(args: { url: string }): Promise<void>,
 * }} PDFViewerApplication
 *
 * @typedef {{ page: number, offset: number, left: number, scale: string, sidebar: number }} SavedView
 */

/** @type {{ filename: string, key: string }} */
const { filename, key } = await fetch("/config.json", { cache: "no-store" }).then(r => r.json());
document.title = filename + " — pdfstay";
/** @type {HTMLElement} */ (document.querySelector("p")).textContent = "Waiting for " + filename + "…";
const frame = /** @type {HTMLIFrameElement} */ (document.querySelector("iframe"));
/** @type {Promise<PDFViewerApplication>} */
const loaded = new Promise(resolve => {
  document.addEventListener("webviewerloaded", event => {
    resolve(/** @type {CustomEvent} */ (event).detail.source.PDFViewerApplication);
  }, { once: true });
});
frame.src = "/web/viewer.html?file=";
const app = await loaded;
await app.initializedPromise;
const { eventBus, pdfViewer, viewsManager } = app;
const container = pdfViewer.container;

// Copy a citation on selection. PDF.js still handles ordinary Copy.
const doc = /** @type {Document} */ (frame.contentDocument);
const quote = /** @type {HTMLButtonElement} */ (document.querySelector("button"));
const quoteLabel = /** @type {HTMLElement} */ (quote.querySelector("span"));
const quoteKeys = /** @type {HTMLElement} */ (quote.querySelector("kbd"));
const notice = /** @type {HTMLOutputElement} */ (document.querySelector("output"));
quoteKeys.textContent = /Mac/.test(navigator.platform) ? "⌘↵" : "Ctrl+Enter";
/** @type {number | undefined} */
let dismiss;

/** @param {string} location */
async function copyReference(location, text = "", automatic = false) {
  clearTimeout(dismiss);
  notice.textContent = "";
  quote.hidden = true;
  try {
    await navigator.clipboard.writeText(filename + " " + location + (text ? "\n> " + text : "") + "\n");
    notice.textContent = "Copied " + location;
  } catch {
    if (automatic) {
      quoteLabel.textContent = "Quote " + location;
      quote.hidden = false;
      return;
    }
    notice.textContent = "Could not copy. Check the browser's clipboard permission.";
  }
  dismiss = setTimeout(() => { notice.textContent = ""; }, 1800);
}

// Detect line and equation numbers in the margins of single-column drafts.
const style = doc.createElement("style");
style.textContent = `
  .textLayer [data-ref] { cursor: copy; }
  .textLayer [data-ref]::before { content: ""; position: absolute; inset: -0.35em -0.5em; }
  .textLayer [data-ref]:hover::before { background: #1976d32b; border-radius: 3px; }
`;
doc.head.append(style);
eventBus.on("textlayerrendered", ({ pageNumber }) => {
  const page = pdfViewer.getPageView(pageNumber - 1).div;
  /** @type {NodeListOf<HTMLElement>} */
  const spans = page.querySelectorAll(".textLayer span:not(.markedContent)");
  for (const span of spans) {
    const left = parseFloat(span.style.left);
    const label = span.textContent;
    if (label === String(pageNumber) && parseFloat(span.style.top) > 92) {
      span.dataset.footer = "";
      continue;
    }
    if (left < 11 && /^\d+$/.test(label)) span.dataset.ref = "L" + label;
    else if (left > 84 && /^\(\d+\)$/.test(label)) span.dataset.ref = "Eq. " + label;
    else continue;
    span.title = "Copy " + span.dataset.ref;
  }
});

/** @param {Element} element */
function pageNumberOf(element) {
  return /** @type {HTMLElement} */ (element.closest(".page")).dataset.pageNumber;
}

container.addEventListener("click", event => {
  /** @type {HTMLElement | null} */
  const label = /** @type {Element} */ (event.target).closest("[data-ref]");
  if (!label) return;
  copyReference("p." + pageNumberOf(label) + " " + label.dataset.ref);
});

function copySelection(automatic = false) {
  const selection = doc.getSelection();
  if (!selection || selection.isCollapsed) return;
  const range = selection.getRangeAt(0);
  const first = range.startContainer.parentElement?.closest(".textLayer");
  const last = range.endContainer.parentElement?.closest(".textLayer");
  if (!first || !last) return;
  const rect = range.getBoundingClientRect();
  let location = "p." + pageNumberOf(first);
  if (first !== last) {
    location += "–" + pageNumberOf(last);
  } else {
    /** @type {NodeListOf<HTMLElement>} */
    const labels = first.querySelectorAll("[data-ref]");
    const refs = [...labels].filter(label => {
      const box = label.getBoundingClientRect();
      return box.bottom > rect.top && box.top < rect.bottom;
    });
    const lines = refs.filter(el => el.dataset.ref?.startsWith("L"));
    if (lines.length) {
      location += " " + lines[0].dataset.ref;
      if (lines.length > 1) location += "–" + lines[lines.length - 1].textContent;
    } else if (refs.length === 1) {
      location += " " + refs[0].dataset.ref;
    }
  }
  const fragment = range.cloneContents();
  for (const el of fragment.querySelectorAll('[data-ref^="L"], [data-footer], br')) el.replaceWith(" ");
  const text = fragment.textContent.replace(/\s+/g, " ").trim();
  if (text) copyReference(location, text, automatic);
}
quote.addEventListener("mousedown", event => event.preventDefault());
quote.addEventListener("click", () => copySelection());
// Wait for a completed selection. Clicking the toolbar or dismissing an
// existing selection must not write that selection to the clipboard again.
/** @type {Range | null} */
let before = null;
container.addEventListener("pointerdown", () => {
  const selection = doc.getSelection();
  before = selection?.rangeCount ? selection.getRangeAt(0) : null;
});
container.addEventListener("pointerup", event => {
  const selection = doc.getSelection();
  if (event.button === 0 && selection && !selection.isCollapsed && selection.getRangeAt(0) !== before) {
    copySelection(true);
  }
});
doc.addEventListener("keydown", event => {
  if ((event.metaKey || event.ctrlKey) && event.key === "Enter" && !event.isComposing) {
    copySelection();
  }
});
const hideQuote = () => { quote.hidden = true; };
doc.addEventListener("pointerdown", hideQuote);
doc.addEventListener("selectionchange", () => { if (doc.getSelection()?.isCollapsed) hideQuote(); });
container.addEventListener("scroll", hideQuote);
eventBus.on("pagesdestroy", hideQuote);

// PDF.js normally remembers positions by PDF fingerprint, which changes on build.
/** @type {SavedView | null} */
let saved = JSON.parse(localStorage.getItem(key) ?? "null");
let restoring = true;
eventBus.on("documentinit", () => {
  if (saved) {
    viewsManager.switchView(saved.sidebar, true);
    pdfViewer.currentScaleValue = saved.scale;
    const page = pdfViewer.getPageView(Math.min(saved.page, app.pagesCount) - 1).div;
    container.scrollTo(saved.left, page.offsetTop + saved.offset * page.offsetHeight);
  }
  frame.style.visibility = "visible";
  restoring = false;
});
eventBus.on("updateviewarea", () => {
  if (restoring || !app.isInitialViewSet) return;
  const page = pdfViewer.getPageView(pdfViewer.currentPageNumber - 1).div;
  saved = {
    page: pdfViewer.currentPageNumber,
    offset: (container.scrollTop - page.offsetTop) / page.offsetHeight,
    left: container.scrollLeft,
    scale: pdfViewer.currentScaleValue,
    sidebar: viewsManager.visibleView,
  };
  localStorage.setItem(key, JSON.stringify(saved));
});

/** @type {string | undefined} */
let revision;
async function refresh() {
  try {
    if (document.hidden) return;
    const result = await fetch("/main.pdf", { method: "HEAD", cache: "no-store" });
    const next = result.headers.get("ETag");
    if (!result.ok || !next || next === revision) return;
    restoring = true;
    await app.open({ url: "/main.pdf?v=" + encodeURIComponent(next) });
    revision = next;
  } catch (error) {
    console.warn("Could not refresh", filename, error);
  } finally {
    setTimeout(refresh, 300);
  }
}
refresh();
