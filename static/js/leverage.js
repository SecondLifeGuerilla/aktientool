// Hebelprodukte (Optionsscheine, Knock-outs, Call/Put-Rechner) im Menü und im Profil zeigen? Voreingestellt aus: Das Tool soll
// vor allem Aktien finden. Die Seiten selbst funktionieren immer (Lesezeichen, Links); es geht nur um Menü und Profil.
// Umschalten unter „Meine Daten“ oder auf dem Handy unter „Mehr“. Die Wahl bleibt im Browser.
const KEY = "hebelprodukte";

function read() {
  try {
    const v = localStorage.getItem(KEY);
    if (v != null) return v === "1";
    // wer sich eine der Seiten in die Tab-Leiste gelegt hat, benutzt sie
    return /"(hebel|callput)"/.test(localStorage.getItem("handyTabs") || "");
  } catch (e) { return false; }
}

let on = read();
const apply = () => { document.documentElement.dataset.hebel = on ? "1" : "0"; };
apply();

export const showLeverage = () => on;

export function setShowLeverage(value) {
  on = Boolean(value);
  try { localStorage.setItem(KEY, on ? "1" : "0"); } catch (e) { /* ohne Speicher gilt die Wahl nur bis zum Neuladen */ }
  apply();
}
