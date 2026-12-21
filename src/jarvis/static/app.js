// Interface de Jarvis, en JavaScript sans framework (ADR 0007).
// Elle appelle l'API du serveur (/api/…) et affiche la réponse au fur et à mesure.

"use strict";

const $ = (id) => document.getElementById(id);

const state = {
  conversationId: null,
  folders: [], // dossiers thématiques choisis ; vide = tous
  busy: false,
};

// --- Petits outils -----------------------------------------------------------

function escapeHtml(text) {
  return text.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

async function api(path, options = {}) {
  const response = await fetch(path, options);
  if (!response.ok) throw new Error(`${response.status} ${await response.text()}`);
  return response;
}

// Mise en forme minimale de la réponse : paragraphes, listes, gras et citations [n].
function renderAnswer(text, sources, invalid = []) {
  const blocks = escapeHtml(text.trim()).split(/\n{2,}/);
  const html = blocks.map((block) => {
    const lines = block.split("\n");
    if (lines.every((l) => /^\s*([-*•]|\d+[.)])\s+/.test(l))) {
      const ordered = /^\s*\d/.test(lines[0]);
      const items = lines.map((l) => `<li>${l.replace(/^\s*([-*•]|\d+[.)])\s+/, "")}</li>`).join("");
      return ordered ? `<ol>${items}</ol>` : `<ul>${items}</ul>`;
    }
    return `<p>${lines.join("<br>")}</p>`;
  }).join("");
  return html
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/\[(\d+(?:\s*[,;]\s*\d+)*)\]/g, (_, group) =>
      group.split(/[,;]/).map((part) => {
        const n = Number(part.trim());
        const known = sources.some((s) => s.n === n) && !invalid.includes(n);
        return `<button type="button" class="cite${known ? "" : " invalid"}" data-n="${n}">${n}</button>`;
      }).join(""));
}

// --- Fil de la conversation --------------------------------------------------

function addTurn(question) {
  $("welcome")?.remove();
  const turn = el("div", "turn");
  turn.append(el("div", "question", question));
  const answer = el("div", "answer pending");
  turn.append(answer);
  $("thread").append(turn);
  return { turn, answer };
}

function scrollDown() {
  const thread = $("thread");
  thread.scrollTop = thread.scrollHeight;
}

function showResult(view, result) {
  const { turn, answer } = view;
  const sources = result.sources || [];
  answer.classList.remove("pending");
  turn.querySelector(".status")?.remove();

  if (result.refused) {
    answer.innerHTML = "";
    const box = el("div", "refusal");
    box.append(el("div", "", "Je ne trouve pas cette information dans tes documents."));
    if (result.nearest && result.nearest.length) {
      box.append(el("div", "muted", "Documents les plus proches :"));
      const list = el("ul");
      for (const path of result.nearest) {
        const item = el("li");
        const link = el("a", "", path);
        link.href = `/api/original?path=${encodeURIComponent(path)}`;
        link.target = "_blank";
        item.append(link);
        list.append(item);
      }
      box.append(list);
    }
    answer.append(box);
  } else {
    answer.innerHTML = renderAnswer(result.answer, sources, result.invalid || []);
    const cited = sources.filter((s) => (result.cited || []).includes(s.n));
    if (cited.length) {
      const chips = el("div", "sources");
      for (const source of cited) {
        const chip = el("button", "source-chip", `[${source.n}] ${source.document_path} · p. ${source.page}`);
        chip.type = "button";
        chip.dataset.n = source.n;
        chips.append(chip);
      }
      turn.append(chips);
    }
  }
  if (result.search_seconds !== undefined) {
    const total = (result.search_seconds || 0) + (result.answer_seconds || 0);
    turn.append(el("div", "timing", `Réponse en ${total.toFixed(1)} s`));
  }
  turn.sources = sources;
}

function renderConversation(conversation) {
  $("thread").innerHTML = "";
  for (const t of conversation.turns) {
    const view = addTurn(t.question);
    if (t.standalone_question) {
      view.turn.insertBefore(el("div", "reformulated", `Compris comme : ${t.standalone_question}`), view.answer);
    }
    showResult(view, t);
  }
  scrollDown();
}

// --- Questions ---------------------------------------------------------------

async function ask(question) {
  state.busy = true;
  $("send").disabled = true;
  const view = addTurn(question);
  const status = el("div", "status", "Recherche…");
  view.turn.insertBefore(status, view.answer);
  scrollDown();

  let text = "";
  let sources = [];
  try {
    const response = await api("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, conversation_id: state.conversationId, folders: state.folders }),
    });
    // La réponse arrive par morceaux : une ligne JSON par événement.
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop();
      for (const line of lines.filter(Boolean)) {
        const event = JSON.parse(line);
        if (event.type === "conversation") {
          state.conversationId = event.id;
        } else if (event.type === "reformulated") {
          view.turn.insertBefore(el("div", "reformulated", `Compris comme : ${event.question}`), view.answer);
        } else if (event.type === "sources") {
          sources = event.sources;
          status.textContent = "Rédaction…";
        } else if (event.type === "token") {
          status.remove();
          text += event.text;
          view.answer.innerHTML = renderAnswer(text, sources);
          scrollDown();
        } else if (event.type === "done") {
          showResult(view, event);
        } else if (event.type === "error") {
          throw new Error(event.message);
        }
      }
    }
  } catch (error) {
    view.answer.classList.remove("pending");
    status.remove();
    view.answer.append(el("div", "error", `Erreur : ${error.message}`));
  } finally {
    state.busy = false;
    $("send").disabled = false;
    scrollDown();
    loadConversations();
  }
}

// --- Panneau des sources -----------------------------------------------------

function openSource(source) {
  $("source-title").textContent = `${source.document_path} · p. ${source.page}`;
  $("source-context").textContent = source.header;
  $("source-body").textContent = source.body;
  const path = encodeURIComponent(source.document_path);
  const original = $("source-original");
  original.href = `/api/original?path=${path}` + (source.document_path.toLowerCase().endsWith(".pdf") ? `#page=${source.page}` : "");
  const image = $("source-image");
  const hasImage = /\.(pdf|png|jpe?g)$/i.test(source.document_path);
  image.hidden = !hasImage;
  if (hasImage) image.src = `/api/page?path=${path}&page=${source.page}`;
  $("source-panel").hidden = false;
}

document.addEventListener("click", (event) => {
  const target = event.target.closest(".cite:not(.invalid), .source-chip");
  if (!target) return;
  const turn = target.closest(".turn");
  const source = (turn?.sources || []).find((s) => s.n === Number(target.dataset.n));
  if (source) openSource(source);
});
$("close-source").addEventListener("click", () => { $("source-panel").hidden = true; });

// --- Conversations, dossiers et documents ------------------------------------

async function loadConversations() {
  const list = $("conversations");
  const conversations = await (await api("/api/conversations")).json();
  list.innerHTML = "";
  for (const c of conversations) {
    const item = el("li", c.id === state.conversationId ? "active" : "");
    const open = el("button", "open", c.title);
    open.type = "button";
    open.addEventListener("click", () => openConversation(c.id));
    const remove = el("button", "delete", "✕");
    remove.type = "button";
    remove.title = "Supprimer";
    remove.addEventListener("click", async () => {
      if (!confirm("Supprimer cette conversation ?")) return;
      await api(`/api/conversations/${c.id}`, { method: "DELETE" });
      if (state.conversationId === c.id) newConversation();
      loadConversations();
    });
    item.append(open, remove);
    list.append(item);
  }
}

async function openConversation(id) {
  const conversation = await (await api(`/api/conversations/${id}`)).json();
  state.conversationId = id;
  setFolders(conversation.folders || []);
  showView("chat");
  renderConversation(conversation);
  loadConversations();
  $("sidebar").classList.remove("open");
}

function newConversation() {
  state.conversationId = null;
  $("thread").innerHTML = "";
  const welcome = el("div", "welcome");
  welcome.id = "welcome";
  welcome.append(el("h1", "", "Que veux-tu retrouver aujourd'hui ?"));
  const summary = el("p", "welcome-summary");
  summary.id = "welcome-summary";
  welcome.append(summary);
  $("thread").append(welcome);
  loadSummary();
  showView("chat");
  loadConversations();
  $("sidebar").classList.remove("open");
  $("question").focus();
}

function setFolders(folders) {
  state.folders = folders;
  for (const box of $("folders-list").querySelectorAll("input[data-folder]")) {
    box.checked = folders.includes(box.dataset.folder);
  }
  $("folders-summary").textContent = folders.length ? folders.join(", ") : "Tous les dossiers";
}

async function loadFolders() {
  const folders = await (await api("/api/folders")).json();
  const list = $("folders-list");
  list.innerHTML = "";
  if (!folders.length) list.append(el("div", "muted", "Aucun dossier thématique"));
  for (const folder of folders) {
    const label = el("label");
    label.style.paddingLeft = `${(folder.split("/").length - 1) * 1.1}rem`;
    const box = el("input");
    box.type = "checkbox";
    box.dataset.folder = folder;
    box.addEventListener("change", () => {
      const chosen = [...list.querySelectorAll("input:checked")].map((b) => b.dataset.folder);
      setFolders(chosen);
    });
    label.append(box, " ", folder.split("/").pop());
    list.append(label);
  }
}

// Sous-titre de l'accueil : ce que contient l'index (« 7 documents · Administratif, Cours, Voiture »).
async function loadSummary() {
  const [documents, folders] = await Promise.all([
    api("/api/documents").then((r) => r.json()),
    api("/api/folders").then((r) => r.json()),
  ]);
  const count = documents.filter((d) => d.status === "indexed").length;
  const parts = [count === 1 ? "1 document" : `${count} documents`];
  const topFolders = folders.filter((f) => !f.includes("/"));
  if (topFolders.length) parts.push(topFolders.join(", "));
  const summary = $("welcome-summary");
  if (summary) summary.textContent = count ? parts.join(" · ") : "Aucun document indexé pour l'instant.";
}

const STATUS_LABELS = { pending: "en attente", processing: "en cours", indexed: "indexé", error: "erreur" };

async function loadDocuments() {
  const documents = await (await api("/api/documents")).json();
  const body = $("documents-body");
  body.innerHTML = "";
  if (!documents.length) {
    const row = el("tr");
    const cell = el("td", "muted", "Aucun document indexé.");
    cell.colSpan = 3;
    row.append(cell);
    body.append(row);
  }
  for (const d of documents) {
    const row = el("tr");
    const name = el("td");
    const link = el("a", "", d.path);
    link.href = `/api/original?path=${encodeURIComponent(d.path)}`;
    link.target = "_blank";
    name.append(link);
    if (d.error) name.append(el("div", "muted", d.error));
    const status = el("td");
    status.append(el("span", `badge ${d.status}`, STATUS_LABELS[d.status] || d.status));
    row.append(name, status, el("td", "muted", d.indexed_at ? new Date(d.indexed_at).toLocaleString("fr-FR") : "—"));
    body.append(row);
  }
}

function showView(name) {
  $("chat-view").hidden = name !== "chat";
  $("documents-view").hidden = name !== "documents";
}

// --- Démarrage ---------------------------------------------------------------

$("ask-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const question = $("question").value.trim();
  if (!question || state.busy) return;
  $("question").value = "";
  $("question").style.height = "";
  ask(question);
});
$("question").addEventListener("keydown", (event) => {
  // Entrée envoie ; Maj + Entrée passe à la ligne.
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    $("ask-form").requestSubmit();
  }
});
$("question").addEventListener("input", (event) => {
  event.target.style.height = "";
  event.target.style.height = `${event.target.scrollHeight}px`;
});
$("new-conversation").addEventListener("click", newConversation);
$("show-documents").addEventListener("click", () => {
  showView("documents");
  loadDocuments();
  $("sidebar").classList.remove("open");
});
$("toggle-sidebar").addEventListener("click", () => $("sidebar").classList.toggle("open"));

loadFolders();
loadConversations();
loadSummary();
