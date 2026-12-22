// Aufteilung des eigenen Depots nach Sektoren, für den Hinweis an Kandidaten: Was macht ein Kauf mit der Streuung?
import { api } from "./api.js";
import * as F from "./format.js";

const QUOTES_MAX = 100; // Grenze von /api/quotes
export const HEAVY = 0.3; // ab diesem Anteil gilt ein Sektor als stark vertreten

// null, solange das Depot leer ist oder keine Kurse da sind
export async function depotMix() {
  const lots = await api.depot();
  if (!lots.length) return null;
  const shares = new Map();
  for (const l of lots) shares.set(l.symbol, (shares.get(l.symbol) || 0) + l.shares);
  const symbols = [...shares.keys()].slice(0, QUOTES_MAX);
  const [quotes, rows] = await Promise.all([api.quotes(symbols).catch(() => []), api.worldStocks(symbols).catch(() => ({}))]);
  const value = new Map();
  const sectors = new Map();
  let total = 0;
  for (const q of quotes) {
    if (q.currency !== "EUR" || !F.isNum(q.price)) continue;
    const v = shares.get(q.symbol) * q.price;
    if (!(v > 0)) continue;
    total += v;
    value.set(q.symbol, v);
    const s = rows[q.symbol]?.sector || "ohne Sektor";
    sectors.set(s, (sectors.get(s) || 0) + v);
  }
  if (!total) return null;
  return { total, value, sectors, average: total / value.size, positions: shares.size };
}

// Hinweis für eine Aktie: { kind: "own" | "heavy" | "new", text } oder null, wenn es nichts zu sagen gibt.
// Gerechnet wird mit einer Position in der bisher üblichen Größe.
export function mixNote(mix, stock) {
  if (!mix) return null;
  const own = mix.value.get(stock.symbol);
  if (own) return { kind: "own", text: `schon im Depot (${F.pct(own / mix.total, 0)})` };
  if (!stock.sector) return null;
  const now = mix.sectors.get(stock.sector) || 0;
  if (!now) return { kind: "new", text: "neuer Sektor für Ihr Depot" };
  const before = now / mix.total;
  const after = (now + mix.average) / (mix.total + mix.average);
  if (after < HEAVY) return null;
  return { kind: "heavy", text: `${stock.sector} stiege von ${F.pct(before, 0)} auf ${F.pct(after, 0)} Ihres Depots` };
}
