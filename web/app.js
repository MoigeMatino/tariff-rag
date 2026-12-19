// Front end for the tariff guide assistant. It calls the API on the same server:
// GET /health for the edition, POST /ask for answers, GET /chunks/{id} for the source text.
//
// Everything that comes from the server (answers, labels, chunk text) is written with
// textContent, never innerHTML, so nothing in a reply can add markup or script to the page.
"use strict";

const MAX_CHARS = 500;

// What each fallback kind means to a reader. The API's fallback_kind values are fixed:
// not_covered, declined and unverified (see answering.py).
const FALLBACKS = {
  not_covered: {
    title: "The guide doesn't cover this",
    body: "The tariff guide lists NCBA's fees and charges. It has nothing on this question. " +
      "Try asking about a specific fee or service.",
  },
  declined: {
    title: "This question wasn't answered",
    body: "The assistant only answers questions about fees and charges in the guide. " +
      "Try asking about a specific fee or service.",
  },
  unverified: {
    title: "No answer we could check",
    body: "An answer was drafted, but it could not be matched to the guide, so it isn't shown. " +
      "Try rephrasing the question, or check the guide directly.",
  },
};

const UNAVAILABLE = "The answering service is unavailable right now. Please try again later.";

const form = document.getElementById("ask-form");
const input = document.getElementById("question");
const button = document.getElementById("ask-button");
const count = document.getElementById("question-count");
const result = document.getElementById("result");
const edition = document.getElementById("edition");
const answerTemplate = document.getElementById("answer-template");

// Source text by chunk id, so a second click doesn't fetch again.
const chunkCache = new Map();

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function updateCount() {
  const n = input.value.length;
  count.textContent = `${n} / ${MAX_CHARS}`;
  count.classList.toggle("count-full", n >= MAX_CHARS);
}

function setBusy(busy) {
  button.disabled = busy;
  button.textContent = busy ? "Checking the guide…" : "Ask";
  result.setAttribute("aria-busy", String(busy));
}

function showMessage(kind, title, body) {
  const box = el("div", `message message-${kind}`);
  box.append(el("h2", "message-title", title));
  if (body) box.append(el("p", "message-body", body));
  result.replaceChildren(box);
}

async function loadEdition() {
  try {
    const r = await fetch("/health");
    if (!r.ok) throw new Error(String(r.status));
    const health = await r.json();
    edition.textContent = `Edition: ${health.edition}`;
  } catch {
    edition.textContent = "The guide's edition could not be loaded.";
  }
}

async function toggleSource(citation, toggle, panel) {
  const open = toggle.getAttribute("aria-expanded") === "true";
  toggle.setAttribute("aria-expanded", String(!open));
  panel.hidden = open;
  if (open || panel.dataset.loaded) return;

  panel.replaceChildren(el("p", "source-status", "Loading the source text…"));
  try {
    let chunk = chunkCache.get(citation.chunk_id);
    if (!chunk) {
      const r = await fetch(`/chunks/${encodeURIComponent(citation.chunk_id)}`);
      if (!r.ok) throw new Error(String(r.status));
      chunk = await r.json();
      chunkCache.set(citation.chunk_id, chunk);
    }
    panel.replaceChildren(
      el("p", "source-where", `${chunk.section_title}, page ${chunk.page} of the guide`),
      el("pre", "source-text", chunk.text),
    );
    panel.dataset.loaded = "true";
  } catch {
    panel.replaceChildren(el("p", "source-status", "The source text could not be loaded."));
  }
}

function showAnswer(reply) {
  if (reply.fallback) {
    const info = FALLBACKS[reply.fallback_kind] || FALLBACKS.unverified;
    showMessage(`fallback fallback-${reply.fallback_kind || "unverified"}`, info.title, info.body);
    return;
  }

  const card = answerTemplate.content.firstElementChild.cloneNode(true);
  card.querySelector(".answer-text").textContent = reply.answer;
  const list = card.querySelector(".citations");
  reply.citations.forEach((citation, i) => {
    const item = el("li", "citation");
    const toggle = el("button", "citation-toggle", citation.label);
    const panel = el("div", "source");
    const panelId = `source-${reply.request_id}-${i}`;
    toggle.type = "button";
    toggle.setAttribute("aria-expanded", "false");
    toggle.setAttribute("aria-controls", panelId);
    panel.id = panelId;
    panel.hidden = true;
    toggle.addEventListener("click", () => toggleSource(citation, toggle, panel));
    item.append(toggle, panel);
    list.append(item);
  });
  result.replaceChildren(card);
}

async function ask(question) {
  setBusy(true);
  showMessage("pending", "Checking the guide…");
  try {
    const r = await fetch("/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    if (r.ok) {
      showAnswer(await r.json());
    } else if (r.status === 429) {
      const wait = Number.parseInt(r.headers.get("Retry-After") || "", 10);
      const when = Number.isFinite(wait) ? `in ${wait} second${wait === 1 ? "" : "s"}` : "in a minute";
      showMessage("error", "Too many questions", `Please wait and try again ${when}.`);
    } else if (r.status === 422) {
      showMessage("error", "Check your question", `Questions must be 1 to ${MAX_CHARS} characters.`);
    } else {
      showMessage("error", "Service unavailable", UNAVAILABLE);
    }
  } catch {
    showMessage("error", "Service unavailable", UNAVAILABLE);
  } finally {
    setBusy(false);
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const question = input.value.trim();
  if (!question) {
    showMessage("error", "Type a question first", "Or pick one of the examples below the box.");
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

updateCount();
loadEdition();
