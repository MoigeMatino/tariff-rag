// Front end for the tariff guide assistant. It calls the API on the same server:
// GET /health for the edition, POST /ask for answers, GET /chunks/{id} for the source text.
//
// Everything that comes from the server (answers, labels, chunk text) is written with
// textContent or built with createElement, never parsed as HTML, so nothing in a reply can add
// markup or script to the page.
"use strict";

const MAX_CHARS = 500;
const SVG_NS = "http://www.w3.org/2000/svg";

// What each fallback kind means to a reader. The API's fallback_kind values are fixed:
// not_covered, declined and unverified (see answering.py).
const FALLBACKS = {
  not_covered: {
    title: "The guide doesn't cover this",
    body: "NCBA's tariff guide lists fees and charges, and it has nothing on this question. " +
      "Try asking about a specific fee or service.",
  },
  declined: {
    title: "This question wasn't answered",
    body: "The assistant only answers questions about the fees and charges in the guide. " +
      "Try asking about a specific fee or service.",
  },
  unverified: {
    title: "No answer we could check",
    body: "An answer was drafted, but its figures couldn't be matched to the guide, so it isn't " +
      "shown. Try rephrasing the question.",
  },
};

const UNAVAILABLE = "The answering service is unavailable right now. Please try again later.";

// Icons as path data; drawn with createElementNS (see svgIcon).
const ICONS = {
  info: ["M12 8h.01", "M11 12h1v5h1", "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z"],
  alert: ["M12 9v4", "M12 17h.01", "M10.3 3.9 2.4 18a2 2 0 0 0 1.7 3h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"],
  clock: ["M12 7v5l3 2", "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z"],
  edit: ["M4 20h4L18.5 9.5a2.1 2.1 0 0 0-4-4L4 16z"],
  doc: ["M6 3h9l4 4v14H6z", "M9 11h7M9 15h7"],
  key: ["M8 19a4 4 0 1 0 0-8 4 4 0 0 0 0 8z", "m10.8 12.2 8.7-8.7", "M16 7l3 3", "M14 9l2 2"],
  chevron: ["m6 9 6 6 6-6"],
};

// Amounts in an answer, highlighted so the figure stands out: "KES. 5,500", "USD 30", "0.5%".
const AMOUNT = /(?:\b(?:KES|Kshs?|USD|EUR|GBP)\.?\s?\d[\d,]*(?:\.\d+)?)|(?:\d+(?:\.\d+)?\s?%)/gi;

const form = document.getElementById("ask-form");
const input = document.getElementById("question");
const button = document.getElementById("ask-button");
const buttonText = button.querySelector(".ask-button-text");
const count = document.getElementById("question-count");
const result = document.getElementById("result");
const edition = document.getElementById("edition");
const answerTemplate = document.getElementById("answer-template");
const pendingTemplate = document.getElementById("pending-template");

// Source text by chunk id, so a second click doesn't fetch again.
const chunkCache = new Map();
let pendingTimers = [];

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function svgIcon(name, className) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  if (className) svg.setAttribute("class", className);
  for (const d of ICONS[name]) {
    const path = document.createElementNS(SVG_NS, "path");
    path.setAttribute("d", d);
    svg.append(path);
  }
  return svg;
}

function updateCount() {
  // Grow the box with the question instead of showing a resize handle.
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, 240)}px`;
  const n = input.value.length;
  count.textContent = `${n} / ${MAX_CHARS}`;
  count.classList.toggle("count-full", n >= MAX_CHARS);
}

function clearPendingTimers() {
  pendingTimers.forEach(clearTimeout);
  pendingTimers = [];
}

function setBusy(busy) {
  button.disabled = busy;
  buttonText.textContent = busy ? "Checking…" : "Ask";
  result.setAttribute("aria-busy", String(busy));
}

function showPending() {
  const card = pendingTemplate.content.firstElementChild.cloneNode(true);
  const status = card.querySelector(".pending-status");
  result.replaceChildren(card);
  // The free hosting plan sleeps when idle and takes minutes to wake, so say so if it's slow.
  pendingTimers.push(setTimeout(() => { status.textContent = "Still checking the guide…"; }, 8000));
  pendingTimers.push(setTimeout(() => {
    card.append(el("p", "pending-hint",
      "This is taking longer than usual. If nobody has asked a question for a while, the " +
      "service has to wake up first, which can take a few minutes. Your question is still on its way."));
  }, 20000));
}

function showMessage(kind, icon, title, body) {
  const card = el("article", `card message message-${kind}`);
  const iconBox = el("div", "message-icon");
  iconBox.append(svgIcon(icon));
  const text = el("div", "message-text");
  text.append(el("h2", "message-title", title));
  if (body) text.append(el("p", "message-body", body));
  card.append(iconBox, text);
  result.replaceChildren(card);
}

// Writes the answer as text, wrapping each amount in <strong class="amount">.
function writeAnswer(target, text) {
  let last = 0;
  for (const match of text.matchAll(AMOUNT)) {
    if (match.index > last) target.append(text.slice(last, match.index));
    target.append(el("strong", "amount", match[0]));
    last = match.index + match[0].length;
  }
  if (last < text.length) target.append(text.slice(last));
}

// Figures that tie an answer to a row of its source: numbers of three or more digits (commas
// dropped) and percentages, as the server's amount check counts them.
function figures(text) {
  const found = new Set();
  for (const m of text.matchAll(/\d[\d,]*(?:\.\d+)?\s?%?/g)) {
    const value = m[0].replace(/[,\s]/g, "").replace(/\.0+(?=%?$)/, "");
    if (value.endsWith("%") || value.replace(/\..*/, "").length >= 3) found.add(value);
  }
  return found;
}

// Chunk text is "Section: ...", "Columns: A | B", optional "Note: ..." lines, then one row per
// line as "A: value | B: value" (empty cells are left out). Returns null if it doesn't fit.
function parseChunk(text) {
  const lines = text.split("\n").filter((line) => line.trim());
  const columnsLine = lines.find((line) => line.startsWith("Columns: "));
  if (!columnsLine) return null;
  const columns = columnsLine.slice("Columns: ".length).split(" | ");
  const notes = [];
  const rows = [];
  for (const line of lines) {
    if (line.startsWith("Section: ") || line === columnsLine) continue;
    if (line.startsWith("Note: ")) { notes.push(line.slice("Note: ".length)); continue; }
    const cells = new Array(columns.length).fill("");
    let matched = 0;
    for (const part of line.split(" | ")) {
      const i = columns.findIndex((column) => part.startsWith(`${column}: `));
      if (i === -1) return null;
      cells[i] = part.slice(columns[i].length + 2);
      matched += 1;
    }
    if (matched) rows.push(cells);
  }
  return rows.length ? { columns, rows, notes } : null;
}

function sourceTable(parsed, answerFigures) {
  const table = el("table", "source-table");
  if (parsed.columns.length > 3) table.classList.add("wide");
  const head = el("thead");
  const headRow = el("tr");
  parsed.columns.forEach((column) => {
    const th = el("th", null, column);
    th.scope = "col";
    headRow.append(th);
  });
  head.append(headRow);
  const body = el("tbody");
  let highlighted = 0;
  parsed.rows.forEach((cells) => {
    const tr = el("tr");
    let matches = false;
    cells.forEach((cell, i) => {
      const td = el(i === 0 ? "th" : "td", null, cell || "–");
      if (i === 0) td.scope = "row";
      if (i > 0 && cell.length <= 14) td.classList.add("nowrap");
      if ([...figures(cell)].some((f) => answerFigures.has(f))) {
        td.classList.add("match");
        matches = true;
      }
      tr.append(td);
    });
    if (matches) {
      tr.classList.add("row-match");
      highlighted += 1;
    }
    body.append(tr);
  });
  table.append(head, body);
  const scroll = el("div", "table-scroll");
  scroll.tabIndex = 0;  // lets keyboard users scroll a wide table
  scroll.setAttribute("role", "region");
  scroll.setAttribute("aria-label", "Source table");
  scroll.append(table);
  const box = el("div", "source-body");
  if (highlighted) box.append(el("p", "source-legend", "Highlighted: the lines holding the figures in the answer."));
  box.append(scroll);
  if (parsed.columns.length > 3) box.append(el("p", "source-hint", "Scroll sideways to see every column."));
  return box;
}

// Whether this is the hosted service (from /health). Visitors there can't set up a key, so the
// bring-your-own-key steps are only for local copies.
let hosted = false;

// Demo mode (/?demo): answers recorded by scripts/record_demo.py, read from web/demo/ instead of
// the API. The search and the checks were real when they were recorded; the answers were
// scripted, and the page says so. Everything below the three calls runs exactly as it does live.
const DEMO = new URLSearchParams(location.search).has("demo");
const demoFiles = {};
async function demoFile(name) {
  if (!demoFiles[name]) demoFiles[name] = fetch(`demo/${name}.json`).then((r) => r.json());
  return demoFiles[name];
}
function demoResponse(data, status = 200) {
  return new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });
}
async function call(path, options) {
  if (!DEMO) return fetch(path, options);
  if (path === "/health") return demoResponse({ ...(await demoFile("health")), hosted: true });
  if (path.startsWith("/chunks/")) {
    const chunk = (await demoFile("chunks"))[decodeURIComponent(path.slice(8))];
    return chunk ? demoResponse(chunk) : demoResponse({ detail: "Not found" }, 404);
  }
  const question = JSON.parse(options.body).question;
  const answer = (await demoFile("answers"))[question];
  await new Promise((done) => setTimeout(done, 900)); // long enough to see it working
  return answer ? demoResponse(answer) : demoResponse({ code: "demo_only" }, 503);
}

// Bring your own key: someone running the project locally has not set up a Claude API key yet.
function showByok() {
  document.getElementById("byok").hidden = false;
}

async function loadEdition() {
  try {
    const r = await call("/health");
    if (!r.ok) throw new Error(String(r.status));
    const health = await r.json();
    edition.textContent = `Tariff guide · edition ${health.edition}`;
    hosted = health.hosted === true;
    if (health.claude_key === false && !hosted) showByok();
  } catch {
    // Keep the default text; the edition is a nicety, not needed to ask.
  }
}

async function toggleSource(citation, toggle, panel, answerFigures) {
  const open = toggle.getAttribute("aria-expanded") === "true";
  toggle.setAttribute("aria-expanded", String(!open));
  panel.hidden = open;
  if (open || panel.dataset.loaded) return;

  panel.replaceChildren(el("p", "source-status", "Loading the source…"));
  try {
    let chunk = chunkCache.get(citation.chunk_id);
    if (!chunk) {
      const r = await call(`/chunks/${encodeURIComponent(citation.chunk_id)}`);
      if (!r.ok) throw new Error(String(r.status));
      chunk = await r.json();
      chunkCache.set(citation.chunk_id, chunk);
    }
    const where = el("p", "source-where");
    where.append(el("strong", null, chunk.section_title), `, page ${chunk.page} of the guide`);
    const parsed = parseChunk(chunk.text);
    const body = parsed ? sourceTable(parsed, answerFigures) : el("pre", "source-text", chunk.text);
    panel.replaceChildren(where, body);
    if (parsed) parsed.notes.forEach((note) => panel.append(el("p", "source-note", note)));
    panel.dataset.loaded = "true";
  } catch {
    panel.replaceChildren(el("p", "source-status", "The source could not be loaded."));
  }
}

function showAnswer(reply) {
  if (reply.fallback) {
    const info = FALLBACKS[reply.fallback_kind] || FALLBACKS.unverified;
    showMessage("fallback", "info", info.title, info.body);
    return;
  }

  const card = answerTemplate.content.firstElementChild.cloneNode(true);
  writeAnswer(card.querySelector(".answer-text"), reply.answer);
  const answerFigures = figures(reply.answer);
  const list = card.querySelector(".citations");
  reply.citations.forEach((citation, i) => {
    const item = el("li", "citation");
    const toggle = el("button", "citation-toggle");
    const iconBox = el("span", "citation-icon");
    iconBox.append(svgIcon("doc"));
    toggle.append(iconBox, el("span", "citation-label", citation.label), svgIcon("chevron", "chevron"));
    const panel = el("div", "source");
    const panelId = `source-${reply.request_id}-${i}`;
    toggle.type = "button";
    toggle.setAttribute("aria-expanded", "false");
    toggle.setAttribute("aria-controls", panelId);
    panel.id = panelId;
    panel.hidden = true;
    toggle.addEventListener("click", () => toggleSource(citation, toggle, panel, answerFigures));
    item.append(toggle, panel);
    list.append(item);
  });
  result.replaceChildren(card);
}

// The error code in a JSON error body, or null when there is none.
async function errorCode(response) {
  try {
    return (await response.json()).code || null;
  } catch {
    return null;
  }
}

async function ask(question) {
  setBusy(true);
  showPending();
  try {
    const r = await call("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    clearPendingTimers();
    if (r.ok) {
      showAnswer(await r.json());
    } else if (r.status === 429) {
      const wait = Number.parseInt(r.headers.get("Retry-After") || "", 10);
      const when = Number.isFinite(wait) ? `in ${wait} second${wait === 1 ? "" : "s"}` : "in a minute";
      showMessage("error", "clock", "Too many questions", `Please wait and try again ${when}.`);
    } else if (r.status === 422) {
      showMessage("error", "edit", "Check your question", `Questions must be 1 to ${MAX_CHARS} characters.`);
    } else if (DEMO && r.status === 503) {
      showMessage("fallback", "key", "The demo has four answers",
        "This demo replays recorded answers, so pick one of the questions below the box. " +
        "Live answers from Claude come once the API key is set up.");
    } else if (r.status === 503 && !hosted && (await errorCode(r)) === "no_api_key") {
      showByok();
      showMessage("fallback", "key", "Bring your own key first",
        "This copy has no Claude API key yet. Follow the three steps above the question box, " +
        "then ask again.");
    } else {
      showMessage("error", "alert", "Service unavailable", UNAVAILABLE);
    }
  } catch {
    clearPendingTimers();
    showMessage("error", "alert", "Service unavailable", UNAVAILABLE);
  } finally {
    setBusy(false);
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const question = input.value.trim();
  if (!question) {
    showMessage("error", "edit", "Type a question first", "Or pick one of the popular questions below the box.");
    input.focus();
    return;
  }
  if (!button.disabled) ask(question);
});

// Enter asks; Shift+Enter adds a new line.
input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    form.requestSubmit();
  }
});

input.addEventListener("input", updateCount);

// Examples fill the box rather than asking straight away: each question is a paid call.
document.querySelectorAll(".example").forEach((example) => {
  example.addEventListener("click", () => {
    input.value = example.textContent.trim();
    updateCount();
    input.focus();
  });
});

// Links to #question (the skip link, "Ask a question") put the cursor in the box, not just
// scroll to it.
document.querySelectorAll('a[href="#question"]').forEach((link) => {
  link.addEventListener("click", (event) => {
    event.preventDefault();
    input.scrollIntoView({ behavior: "smooth", block: "center" });
    input.focus({ preventScroll: true });
  });
});

// In the demo, the popular questions are the ones recorded.
async function startDemo() {
  document.getElementById("demo-note").hidden = false;
  const list = document.querySelector(".examples-list");
  const questions = Object.keys(await demoFile("answers"));
  list.replaceChildren(...questions.map((q) => {
    const item = el("li");
    const example = el("button", "example", q);
    example.type = "button";
    example.addEventListener("click", () => {
      input.value = q;
      updateCount();
      input.focus();
    });
    item.append(example);
    return item;
  }));
}

updateCount();
loadEdition();
if (DEMO) startDemo();
