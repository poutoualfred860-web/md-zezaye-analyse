// Direct (v2) : score, minute, chrono et statistiques en temps réel (ajouté après app.js)
let LIVE = {};
let LIVE_RAISON = "";
let signatureLive = "{}";
let dernierLive = 0;
let minuteurLive = null;

document.head.insertAdjacentHTML("beforeend", `<style>
.stat-live{margin:10px 0}
.stat-lib{display:flex;justify-content:space-between;font-size:.85rem}
.stat-lib span{color:var(--gris)}
.barre{height:6px;background:#333;border-radius:3px;overflow:hidden;margin-top:4px}
.barre i{display:block;height:100%;background:linear-gradient(90deg,var(--or),var(--or-clair))}
</style>`);

function appliquerLive() {
  MATCHS_COURANTS.forEach(m => {
    const l = LIVE[m.id];
    if (l) {
      if (!m._base) m._base = {statut: m.statut, score_dom: m.score_dom,
        score_ext: m.score_ext, detail: m.detail};
      m.statut = l.fini ? "TERMINE" : "EN_DIRECT";
      m.minute = l.minute;
      m.libelle = l.libelle;
      m.secondes = l.secondes != null ? l.secondes : null;
      m.t0 = Date.now();
      if (l.detail) m.detail = l.detail;
      if (l.score_dom != null && l.score_ext != null) {
        m.score_dom = l.score_dom;
        m.score_ext = l.score_ext;
      }
    } else if (m._base) {
      m.statut = m._base.statut;
      m.score_dom = m._base.score_dom;
      m.score_ext = m._base.score_ext;
      m.detail = m._base.detail;
      delete m._base; delete m.minute; delete m.libelle; delete m.secondes; delete m.t0;
    }
  });
}

function rerendre() {
  const page = (location.hash || "#/").split("/")[1];
  if (page === "match") return;
  const y = window.scrollY;
  afficherOriginal();
  window.scrollTo(0, y);
}

async function chargerLive() {
  if (!pret || typeof API_URL !== "string" || !API_URL) return;
  if (!MATCHS_COURANTS.some(m => m.demo === false)) return;
  if (Date.now() - dernierLive < 30000) return;
  dernierLive = Date.now();
  try {
    const r = await fetch(API_URL + "/live");
    const d = await r.json();
    LIVE = d.disponible ? (d.matchs || {}) : {};
    LIVE_RAISON = d.disponible ? "" : (d.raison || "");
  } catch (e) { return; }
  appliquerLive();
  const sig = JSON.stringify(LIVE) + LIVE_RAISON;
  if (sig !== signatureLive) { signatureLive = sig; rerendre(); }
}

function barreLive(l) {
  const na = parseFloat(l.dom), nb = parseFloat(l.ext);
  const a = isNaN(na) ? 0 : na, b = isNaN(nb) ? 0 : nb;
  const pa = (a + b) ? Math.round(100 * a / (a + b)) : 50;
  const v = x => (x == null ? "—" : esc(x));
  return `<div class="stat-live">
    <div class="stat-lib"><b>${v(l.dom)}</b><span>${esc(l.label)}</span><b>${v(l.ext)}</b></div>
    <div class="barre"><i style="width:${pa}%"></i></div></div>`;
}

async function chargerLiveMatch(id) {
  const m = MATCHS_COURANTS.find(x => x.id === id);
  const z = document.getElementById("zone-live");
  if (!m || !z || m.demo !== false) return;
  try {
    const r = await fetch(API_URL + "/matchs/" + id + "/live");
    const d = await r.json();
    if (location.hash !== "#/match/" + id) return;
    if (!d.disponible) { z.innerHTML = ""; return; }
    const txt = d.fini ? "TERMINÉ" : (d.libelle === "Mi-temps" ? "MI-TEMPS"
      : (d.minute != null ? `EN DIRECT ${d.minute}'` : "EN DIRECT"));
    const sd = d.score_dom != null ? d.score_dom : "-";
    const se = d.score_ext != null ? d.score_ext : "-";
    z.innerHTML = `<section class="carte">
      <div class="match-tete"><span>${d.fini ? "Match terminé" : "🔴 Direct • " + esc(d.libelle)}</span>
        <span class="statut ${d.fini ? "st-fini" : "st-direct"}">${txt}</span></div>
      <div class="match-corps">
        <div class="equipe">${esc(m.dom)}</div>
        <div class="score">${sd} - ${se}</div>
        <div class="equipe">${esc(m.ext)}</div>
      </div>
      ${(d.stats || []).length ? d.stats.map(barreLive).join("")
        : '<p class="note">Statistiques du direct non fournies pour ce match.</p>'}
      <p class="note">Mise à jour automatique toutes les 90 secondes. Source gratuite : certaines statistiques peuvent manquer.</p>
    </section>`;
  } catch (e) {}
}

function apresAffichage() {
  clearInterval(minuteurLive);
  const [, page, param] = (location.hash || "#/").split("/");
  if (page === "match") {
    const id = Number(param);
    const ancre = document.getElementById("analyse-zone");
    if (ancre && !document.getElementById("zone-live"))
      ancre.insertAdjacentHTML("beforebegin", '<div id="zone-live"></div>');
    chargerLiveMatch(id);
    minuteurLive = setInterval(() => chargerLiveMatch(id), 90000);
  } else if (["", undefined, "live", "matchs"].includes(page)) {
    chargerLive();
    minuteurLive = setInterval(chargerLive, 90000);
  }
}

// On branche le direct sur l'affichage existant
const afficherOriginal = afficher;
afficher = function () { afficherOriginal(); apresAffichage(); };
window.removeEventListener("hashchange", afficherOriginal);
window.addEventListener("hashchange", afficher);
