// Kandidaten: die kurze Liste. Aktien, die alle Pflichtkriterien erfüllen (Daten, Qualität, Preis, Rückenwind), mit den
// wichtigsten Gründen dafür und dagegen und dem Bezug zum eigenen Depot. Das Urteil rechnet der Server
// (aktientool/analysis/kandidat.py); hier wird nur gefiltert, gemischt und dargestellt.
import { api, getWatchlist } from "./api.js";
import { trackBrowse } from "./browse.js";
import { NOT_TR_TAG, setTrOnly, trOnly } from "./broker.js";
import { setStrategy, STRATEGY_LABELS, strategyKey } from "./checklist.js";
import { depotMix, HEAVY, mixNote } from "./depotmix.js";
import * as F from "./format.js";
import { term } from "./glossary.js";
import { flipWatch } from "./watch.js";

const esc = F.escapeHtml;
const PAGE = 15;
const PER_SECTOR = 3;
const MIX_KEY = "kandidatenMischen";

const TABS = [
  ["kandidaten", "Kandidaten", "Alle Pflichtkriterien sind erfüllt. Die Aktien mit den wenigsten Gegenargumenten stehen oben."],
  ["warten", "Abwarten", "Die Qualität stimmt, aber der Preis oder der Rückenwind noch nicht. Gut für die Watchlist und einen Alarm auf den fairen Wert."],
  ["kurz", "Kurze Historie", "Weniger als 5 Jahre Bilanzdaten, wie bei den meisten deutschen und asiatischen Aktien. Ein fairer Wert ist damit nicht belastbar; geprüft sind Kapitalrendite, Bilanz, Schätzungen, Kurstrend und der Preis im Sektorvergleich. Eine Vorauswahl zum Weiterlesen, kein Urteil."],
];

export function readMix() {
  try { return localStorage.getItem(MIX_KEY) !== "0"; } catch (e) { return true; }
}
function saveMix(on) {
  try { localStorage.setItem(MIX_KEY, on ? "1" : "0"); } catch (e) { /* nur Komfort */ }
}

// höchstens drei je Sektor, damit nicht eine Branche die Liste füllt; die übrigen folgen danach in ihrer Reihenfolge
export function mixSectors(list, perSector = PER_SECTOR) {
  const count = new Map();
  const first = [];
  const rest = [];
  for (const s of list) {
    const n = count.get(s.sector) || 0;
    count.set(s.sector, n + 1);
    (n < perSector ? first : rest).push(s);
  }
  return [...first, ...rest];
}

const noteTag = (n) => (n ? `<span class="tag mix-${n.kind}">${esc(n.text)}</span>` : "");
// ohne echtes Gegenargument steht dort das Kriterium, das die Aktie am knappsten erfüllt
export const weakText = (s) => (s.weak ? `Schwächster Punkt: ${esc(s.weak)}` : "in den Zahlen nichts Auffälliges");
const reasonList = (items, cls, sign, label, empty) => `<div class="cand-why ${cls}"><span class="cand-why-label">${label}</span>
  ${items.length ? `<ul>${items.map((t) => `<li><span aria-hidden="true">${sign}</span><span>${esc(t)}</span></li>`).join("")}</ul>` : `<p class="muted">${empty}</p>`}</div>`;

// eine Aktie als Zeile; auch von der Startseite genutzt (compact: ohne Stern)
export function candidateRow(s, { watch, mix, trFilter = true, compact = false } = {}) {
  const note = mixNote(mix, s);
  const on = watch?.has(s.symbol);
  const star = compact ? "" : `<button class="star ${on ? "on" : ""}" type="button" data-watch="${esc(s.symbol)}" title="${on ? "Aus Watchlist entfernen" : "Zur Watchlist"}"
    aria-label="${esc(s.name)}: ${on ? "aus Watchlist entfernen" : "zur Watchlist"}">${on ? "★" : "☆"}</button>`;
  const facts = [
    F.isNum(s.d_dev) ? `<span title="Kurs gegenüber dem fairen Wert"><b class="${s.d_dev <= -0.1 ? "good" : ""}">${F.signedPct(s.d_dev, 0)}</b> vs. fairer Wert</span>` : "",
    F.isNum(s.d_exp_lo) ? `<span title="Erwartete Rendite pro Jahr, vorsichtig gerechnet"><b>${F.signedPct(s.d_exp_lo, 0)}</b> p. a. vorsichtig</span>` : "",
  ].filter(Boolean).join("");
  return `<li class="cand${compact ? " compact" : ""}">
    <div class="cand-main">
      <div class="cand-name"><a href="#/aktie/${encodeURIComponent(s.symbol)}">${esc(s.name)}</a> <span class="sym">${esc(s.symbol)}</span>${star}</div>
      <div class="muted cand-meta">${esc([s.country_name, s.industry].filter(Boolean).join(" · "))}</div>
      ${facts ? `<div class="cand-facts num">${facts}</div>` : ""}
      ${noteTag(note)}${!trFilter && !s.tr ? NOT_TR_TAG : ""}
    </div>
    ${reasonList(s.pro, "pro", "+", "Dafür", "keine besonderen Stärken")}
    ${reasonList(s.contra, "contra", "−", "Dagegen", weakText(s))}
  </li>`;
}

function funnelHtml(f, tr) {
  const steps = [
    [f.alle, tr ? "handelbar bei Trade Republic" : "in der Weltauswahl"], [f.daten, "mit genug Bilanzdaten"], [f.qualitaet, "mit guter Qualität"],
    [f.preis, "zum passenden Preis"], [f.kandidat, "mit Rückenwind"],
  ];
  return `<ol class="cand-funnel" aria-label="So viele Aktien überstehen jede Prüfung">${steps.map(([n, l], i) => `<li${i === steps.length - 1 ? ' class="last"' : ""}><b class="num">${F.int(n)}</b> <span>${l}</span></li>`).join("")}</ol>`;
}

function depotLine(mix) {
  if (!mix) {
    return `<p class="muted cand-depot">Tragen Sie Ihre Käufe unter <a href="#/depot">Depot</a> ein, dann steht an jedem Kandidaten, was er mit Ihrer Streuung macht.</p>`;
  }
  const top = [...mix.sectors].sort((a, b) => b[1] - a[1]).slice(0, 4);
  return `<p class="cand-depot"><span class="muted">Ihr Depot:</span> ${top.map(([s, v]) => {
    const share = v / mix.total;
    return `<span class="${share >= HEAVY ? "heavy" : ""}">${esc(s)} ${F.pct(share, 0)}</span>`;
  }).join(" · ")}</p>`;
}

export async function renderCandidates(root, params, isCurrent) {
  document.title = "Kandidaten – Aktientool";
  const S = {
    tab: TABS.some(([k]) => k === params.get("liste")) ? params.get("liste") : "kandidaten",
    country: params.get("land") || "", tr: trOnly(), mixed: readMix(), limit: PAGE,
  };
  root.innerHTML = `
    <div class="page-head"><h1>Kandidaten</h1><p class="muted" id="ka-stand"></p></div>
    <p class="secondary" style="max-width:860px;margin-top:6px">Aus rund 6.000 Aktien bleiben die, bei denen ${term("kandidat", "alle Pflichtkriterien")} stimmen.
      Das ist eine Vorauswahl aus Zahlen, keine Kaufempfehlung.</p>
    <div class="toolbar cand-bar">
      <div class="segmented scroll" id="ka-strategy" role="group" aria-label="Strategie">
        ${Object.entries(STRATEGY_LABELS).map(([k, l]) => `<button type="button" data-k="${k}">${esc(l)}</button>`).join("")}</div>
      <span class="spacer"></span>
      <label class="check"><input type="checkbox" id="ka-tr"${S.tr ? " checked" : ""}> nur Trade Republic</label>
      <label class="check" title="Höchstens ${PER_SECTOR} Aktien je Sektor zuerst, die übrigen danach"><input type="checkbox" id="ka-mix"${S.mixed ? " checked" : ""}> Sektoren mischen</label>
      <label class="check" for="ka-country">Land <select id="ka-country" class="plain"></select></label>
    </div>
    <div id="ka-body"><div class="loading-block"><div class="spinner"></div>Lade Kandidaten …</div></div>`;
  const $ = (s) => root.querySelector(s);
  const body = $("#ka-body");
  let data = null;
  let shown = [];
  let watch = new Set();
  let mix = null;
  let seq = 0;

  const writeState = () => {
    const p = new URLSearchParams();
    if (S.tab !== "kandidaten") p.set("liste", S.tab);
    if (S.country) p.set("land", S.country);
    const qs = p.toString();
    history.replaceState(history.state, "", `#/kandidaten${qs ? `?${qs}` : ""}`);
  };
  const inTr = (s) => !S.tr || s.tr;
  const listOf = (tab) => (data?.[tab] || []).filter((s) => inTr(s) && (!S.country || s.country === S.country));

  function paintCountries() {
    const names = new Map();
    for (const [k] of TABS) for (const s of data[k]) if (inTr(s)) names.set(s.country, s.country_name || s.country);
    if (S.country && !names.has(S.country)) names.set(S.country, S.country);
    $("#ka-country").innerHTML = `<option value="">alle</option>${[...names].sort((a, b) => a[1].localeCompare(b[1], "de"))
      .map(([k, l]) => `<option value="${esc(k)}"${k === S.country ? " selected" : ""}>${esc(l)}</option>`).join("")}`;
  }

  function emptyText() {
    const where = [S.country ? "in diesem Land" : "", S.tr ? "bei Trade Republic" : ""].filter(Boolean).join(" ");
    if (S.tab === "kandidaten") {
      const other = TABS.filter(([k]) => k !== "kandidaten" && listOf(k).length).map(([k, l]) => `<button type="button" class="linklike" data-tab="${k}">${l} (${listOf(k).length})</button>`);
      return `Gerade erfüllt ${where ? `${where} ` : ""}keine Aktie alle Kriterien. Das kommt vor und ist kein Fehler.${other.length ? ` Schauen Sie unter ${other.join(" oder ")}.` : ""}`;
    }
    return `Hier steht ${where ? `${where} ` : ""}gerade keine Aktie.`;
  }

  function paint() {
    if (!data) return;
    root.querySelectorAll("#ka-strategy button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.k === data.strategy)));
    paintCountries();
    const all = listOf(S.tab);
    shown = S.mixed ? mixSectors(all) : all;
    const info = TABS.find(([k]) => k === S.tab);
    const visible = shown.slice(0, S.limit);
    body.innerHTML = `
      ${funnelHtml(S.tr ? data.funnel_tr : data.funnel, S.tr)}
      ${depotLine(mix)}
      <div class="segmented scroll cand-tabs" role="group" aria-label="Liste">
        ${TABS.map(([k, l]) => `<button type="button" data-tab="${k}" aria-pressed="${k === S.tab}">${l} <span class="num muted">${F.int(listOf(k).length)}</span></button>`).join("")}</div>
      <p class="muted cand-hint">${info[2]}</p>
      ${visible.length ? `<ul class="cand-list" id="ka-list">${visible.map((s) => candidateRow(s, { watch, mix, trFilter: S.tr })).join("")}</ul>`
        : `<div class="notice" id="ka-list" style="margin-top:12px">${emptyText()}</div>`}
      ${shown.length > S.limit ? `<div class="more"><button class="btn" type="button" id="ka-more">Weitere ${Math.min(PAGE, shown.length - S.limit)} von ${F.int(shown.length)} anzeigen</button></div>` : ""}
      <p class="muted cand-foot">Gerechnet mit den Daten der letzten Nacht. Was nicht in den Zahlen steht, etwa neue Konkurrenz oder KI als Risiko für
        Software-Firmen, prüft das Tool nicht. Mehr Filter bietet die <a href="#/welt">Weltauswahl</a>.</p>`;
    writeState();
  }

  async function load() {
    const my = ++seq;
    try {
      const d = await api.candidates(strategyKey());
      if (!isCurrent() || my !== seq) return;
      data = d;
      $("#ka-stand").textContent = d.built_at ? `Stand ${new Date(d.built_at).toLocaleString("de-DE", { dateStyle: "medium", timeStyle: "short" })} Uhr` : "";
      paint();
    } catch (e) {
      if (isCurrent() && my === seq) body.innerHTML = `<div class="error-block" style="margin-top:14px">${esc(e.message)}</div>`;
    }
  }

  root.addEventListener("click", kaClick);
  function kaClick(e) {
    if (!isCurrent()) { root.removeEventListener("click", kaClick); return; }
    const strat = e.target.closest("#ka-strategy button");
    const tab = e.target.closest("[data-tab]");
    const star = e.target.closest("#ka-list [data-watch]");
    if (strat) { setStrategy(strat.dataset.k); S.limit = PAGE; load(); }
    else if (tab && body.contains(tab)) { S.tab = tab.dataset.tab; S.limit = PAGE; paint(); }
    else if (e.target.closest("#ka-more")) { S.limit += PAGE; paint(); }
    else if (star) {
      const s = shown.find((x) => x.symbol === star.dataset.watch);
      flipWatch(star.dataset.watch, s?.name).catch(() => {});
    }
  }
  $("#ka-tr").addEventListener("change", (e) => { S.tr = e.target.checked; setTrOnly(S.tr); S.limit = PAGE; paint(); });
  $("#ka-mix").addEventListener("change", (e) => { S.mixed = e.target.checked; saveMix(S.mixed); S.limit = PAGE; paint(); });
  $("#ka-country").addEventListener("change", (e) => { S.country = e.target.value; S.limit = PAGE; paint(); });
  const onWatch = async () => {
    if (!body.isConnected) { document.removeEventListener("watchlist-changed", onWatch); return; }
    watch = await getWatchlist();
    paint();
  };
  document.addEventListener("watchlist-changed", onWatch);
  trackBrowse(body, () => TABS.find(([k]) => k === S.tab)[1], () => shown.map((s) => [s.symbol, s.name]));

  getWatchlist().then((w) => { watch = w; if (isCurrent()) paint(); }).catch(() => {});
  await load();
  // Kurse des Depots brauchen etwas länger: Die Liste steht schon, die Hinweise kommen nach
  depotMix().then((m) => { mix = m; if (m && isCurrent()) paint(); }).catch(() => {});
}
