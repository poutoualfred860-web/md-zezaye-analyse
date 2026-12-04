const $app = document.getElementById("app");
const $retour = document.getElementById("retour");
const $badge = document.getElementById("badge");

let MATCHS_COURANTS = [];
let pret = false;

let favoris = [];
try { favoris = JSON.parse(localStorage.getItem("favoris") || "[]"); } catch (e) {}
function sauverFavoris() {
  try { localStorage.setItem("favoris", JSON.stringify(favoris)); } catch (e) {}
}

const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g,
  c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const ini = n => String(n).split(" ").map(m => m[0]).join("").slice(0, 2).toUpperCase();
const aujourdhui = () => new Date().toLocaleDateString("sv-SE"); // AAAA-MM-JJ
const fmtDate = iso => new Date(iso + "T12:00:00")
  .toLocaleDateString("fr-FR", {weekday: "short", day: "numeric", month: "short"});

let AVERTISSEMENT = '<div class="info">Données de démonstration — aucun score ni logo n\'est inventé</div>';

const MODULES = [
  ["📅","Matchs du jour","#/matchs"], ["🔴","LIVE","#/live"], ["🤖","Pronostics IA","#/matchs"],
  ["🎯","Scores exacts","#/matchs"], ["📊","Statistiques","#/stats"], ["⭐","Favoris","#/favoris"],
  ["✅","Pronostics SAFE",null], ["🟨","Cartons",null], ["🚩","Corners",null],
  ["💎","Value Bets",null], ["🕘","Historique",null]
];

// ---------- Données ----------
function normaliser(m) {
  return Object.assign({}, m, {
    statut: m.statut || "A_VENIR",
    date: m.date || aujourdhui(),
    dom_logo: m.dom_logo || null,
    ext_logo: m.ext_logo || null,
    score_dom: m.score_dom == null ? null : m.score_dom,
    score_ext: m.score_ext == null ? null : m.score_ext
  });
}

async function charger() {
  if (typeof API_URL === "string" && API_URL && !API_URL.includes("TON-NOM")) {
    try {
      const ctrl = new AbortController();
      const t = setTimeout(() => ctrl.abort(), 70000);
      const r = await fetch(API_URL + "/matchs", {signal: ctrl.signal});
      clearTimeout(t);
      if (!r.ok) throw new Error("HTTP " + r.status);
      MATCHS_COURANTS = (await r.json()).map(normaliser);
      return;
    } catch (e) {}
  }
  MATCHS_COURANTS = MATCHS.map(normaliser);
        if (MATCHS_COURANTS.length && MATCHS_COURANTS.every(m => m.demo === false)) AVERTISSEMENT = "";
}

// ---------- Éléments d'affichage ----------
function ecusson(nom, logo) {
  const i = esc(ini(nom));
  if (!logo) return `<div class="ecusson">${i}</div>`;
  return `<div class="ecusson"><img src="${esc(logo)}" alt="" loading="lazy" referrerpolicy="no-referrer"
    onerror="this.replaceWith(document.createTextNode('${i}'))"></div>`;
}

const STATUTS = {
  A_VENIR: ["À venir", "st-venir"], EN_DIRECT: ["EN DIRECT", "st-direct"],
  TERMINE: ["Terminé", "st-fini"], REPORTE: ["Reporté", "st-venir"]
};
function statutHtml(m) {
  const s = STATUTS[m.statut] || [esc(m.statut), "st-venir"];
  return `<span class="statut ${s[1]}">${s[0]}</span>`;
}

function centre(m) {
  const commence = m.statut === "EN_DIRECT" || m.statut === "TERMINE";
  if (commence && m.score_dom != null && m.score_ext != null)
    return `<div class="score">${m.score_dom} - ${m.score_ext}</div>`;
  return `<div class="vs">VS</div>`;
}

function carteMatch(m) {
  return `<section class="carte">
    <div class="match-tete"><span>${esc(m.pays)} ${esc(m.comp)}</span>${statutHtml(m)}</div>
    <div class="match-corps">
      <div class="equipe">${ecusson(m.dom, m.dom_logo)}${esc(m.dom)}</div>
      ${centre(m)}
      <div class="equipe">${ecusson(m.ext, m.ext_logo)}${esc(m.ext)}</div>
    </div>
    <div class="date-heure">${fmtDate(m.date)} • ${esc(m.heure)}</div>
    <a class="petit-bouton" href="#/match/${m.id}" style="text-decoration:none">ANALYSER LE MATCH</a>
  </section>`;
}

function choix(m) {
  const max = Math.max(m.p1, m.pn, m.p2);
  if (m.p1 === max) return {label: "Victoire " + m.dom, pct: m.p1};
  if (m.p2 === max) return {label: "Victoire " + m.ext, pct: m.p2};
  return {label: "Match nul", pct: m.pn};
}

function ligneCompacte(m, droite) {
  return `<a class="compact" href="#/match/${m.id}">
    <span>${esc(m.dom)} vs ${esc(m.ext)}</span><b>${droite}</b></a>`;
}

function listeCartes(liste, vide) {
  return liste.length ? liste.map(carteMatch).join("") : `<p class="vide">${vide}</p>`;
}

function titreSection(titre, lien) {
  return `<div class="section"><h3 class="or-texte">${titre}</h3>${lien ? `<a href="${lien}">Voir tout →</a>` : ""}</div>`;
}

function notifications() {
  const t = aujourdhui(), n = [];
  const nb = MATCHS_COURANTS.filter(m => m.date === t).length;
  const nd = MATCHS_COURANTS.filter(m => m.statut === "EN_DIRECT").length;
  if (nb) n.push(`📅 ${nb} match(s) aujourd'hui`);
  if (nd) n.push(`🔴 ${nd} match(s) en direct`);
  MATCHS_COURANTS.filter(m => favoris.includes(m.id) && m.date === t)
    .forEach(m => n.push(`⭐ Favori aujourd'hui : ${esc(m.dom)} vs ${esc(m.ext)} à ${esc(m.heure)}`));
  return n;
}

// ---------- Pages ----------
function pageAccueil() {
  const t = aujourdhui();
  const direct = MATCHS_COURANTS.filter(m => m.statut === "EN_DIRECT");
  const duJour = MATCHS_COURANTS.filter(m => m.date === t && m.statut !== "EN_DIRECT");
  const avenir = MATCHS_COURANTS.filter(m => m.date > t && m.statut === "A_VENIR")
    .sort((a, b) => (a.date + a.heure).localeCompare(b.date + b.heure));
  const analyses = MATCHS_COURANTS.filter(m => m.p1 != null);
  const meilleures = [...analyses].sort((a, b) => b.confiance - a.confiance).slice(0, 3);
  const reco = [...analyses].sort((a, b) => choix(b).pct - choix(a).pct).slice(0, 3);
  const favs = MATCHS_COURANTS.filter(m => favoris.includes(m.id));
  const moy = analyses.length
    ? Math.round(analyses.reduce((s, m) => s + m.confiance, 0) / analyses.length) : "—";
  const dateLongue = new Date().toLocaleDateString("fr-FR",
    {weekday: "long", day: "numeric", month: "long", year: "numeric"});

  const rapide = MODULES.map(m =>
    `<a class="${m[2] ? "" : "off"}" href="${m[2] || "#/bientot"}">${m[0]} ${m[1]}</a>`).join("");

  return `
  <p class="date-jour">📅 ${dateLongue.charAt(0).toUpperCase() + dateLongue.slice(1)}</p>
  ${AVERTISSEMENT}
  <div class="rapide">${rapide}</div>

  <div class="stats">
    <div class="stat"><b>${MATCHS_COURANTS.filter(m => m.date === t).length}</b>Matchs aujourd'hui</div>
    <div class="stat"><b>${direct.length}</b>En direct</div>
    <div class="stat"><b>${analyses.length}</b>Analyses disponibles</div>
    <div class="stat"><b>${moy}</b>Confiance moyenne</div>
  </div>

  ${titreSection("🔴 En direct", "#/live")}
  ${listeCartes(direct, "Aucun match en direct pour le moment.")}

  ${titreSection("📅 Matchs du jour", "#/matchs")}
  ${listeCartes(duJour, "Aucun match prévu aujourd'hui.")}

  ${titreSection("⏭️ Matchs à venir", "#/matchs")}
  ${listeCartes(avenir.slice(0, 3), "Aucun match à venir pour le moment.")}

  ${titreSection("🔍 Meilleures analyses")}
  <section class="carte">${meilleures.length
    ? meilleures.map(m => ligneCompacte(m, "Confiance " + m.confiance + "/100")).join("")
    : '<p class="vide">Aucune analyse disponible.</p>'}</section>

  ${titreSection("🤖 Pronostics recommandés par l'IA")}
  <section class="carte">${reco.length
    ? reco.map(m => ligneCompacte(m, esc(choix(m).label) + " " + choix(m).pct + "%")).join("")
    : '<p class="vide">Aucun pronostic disponible.</p>'}
    <p style="color:var(--gris);font-size:.7rem;margin-top:8px">Probabilités estimées, aucune certitude.</p>
  </section>

  ${titreSection("⭐ Favoris", "#/favoris")}
  ${listeCartes(favs.slice(0, 2), "Aucun favori. Ouvre une analyse et appuie sur ☆")}`;
}

function pageMatchs() {
  const liste = [...MATCHS_COURANTS].sort((a, b) => (a.date + a.heure).localeCompare(b.date + b.heure));
  return `<h2 class="titre or-texte">Tous les matchs</h2>${AVERTISSEMENT}` +
    listeCartes(liste, "Aucun match disponible.");
}

function pageLive() {
  const d = MATCHS_COURANTS.filter(m => m.statut === "EN_DIRECT");
  return `<h2 class="titre or-texte">LIVE</h2>` +
    listeCartes(d, "Aucun match en direct pour le moment.");
}

function pageAnalyse(id) {
  const m = MATCHS_COURANTS.find(x => x.id === Number(id));
  if (!m) return '<p class="vide">Match introuvable.</p>';
  const estFav = favoris.includes(m.id);
  const entete = `
  <section class="carte">
    <button class="fav" id="btn-fav">${estFav ? "★" : "☆"}</button>
    <div class="match-tete"><span>${esc(m.pays)} ${esc(m.comp)}</span>${statutHtml(m)}</div>
    <div class="match-corps">
      <div class="equipe">${ecusson(m.dom, m.dom_logo)}${esc(m.dom)}</div>
      ${centre(m)}
      <div class="equipe">${ecusson(m.ext, m.ext_logo)}${esc(m.ext)}</div>
    </div>
    <div class="date-heure">${fmtDate(m.date)} • ${esc(m.heure)} • ${esc(m.journee)}</div>
  </section>${AVERTISSEMENT}`;

  if (m.p1 == null) return entete + '<p class="vide">Analyse indisponible pour ce match.</p>';

  const max = Math.max(m.p1, m.pn, m.p2);
  const cls = v => (v === max ? "max" : "");
  const liste = (m.points || []).map(p => `<li>${esc(p)}</li>`).join("");
  return entete + `
  <section class="carte">
    <h3>Probabilités 1X2</h3>
    <div class="proba">
      <div class="${cls(m.p1)}"><b>${m.p1}%</b>Victoire ${esc(m.dom.split(" ")[0])}</div>
      <div class="${cls(m.pn)}"><b>${m.pn}%</b>Nul</div>
      <div class="${cls(m.p2)}"><b>${m.p2}%</b>Victoire ${esc(m.ext.split(" ")[0])}</div>
    </div>
  </section>
  <section class="carte confiance">
    <div style="flex:1">
      <div class="ligne"><span>Over 2,5 buts</span><b>${m.over25}%</b></div>
      <div class="ligne"><span>Les 2 équipes marquent</span><b>${m.btts}%</b></div>
      <div class="ligne"><span>Score probable</span><b>${esc(m.score)}</b></div>
    </div>
    <div style="text-align:center;font-size:.75rem">Indice de confiance
      <div class="anneau" style="--p:${m.confiance}"><span>${m.confiance}</span></div>
    </div>
  </section>
  <section class="carte">
    <h3>Analyse détaillée</h3>
    <ul class="points">${liste}</ul>
  </section>`;
}

function pageBientot(titre, message) {
  return `<h2 class="titre or-texte">${titre}</h2>
          <p class="vide">${message || "🚧 Bientôt disponible"}</p>`;
}

function pageFavoris() {
  const liste = MATCHS_COURANTS.filter(m => favoris.includes(m.id));
  return '<h2 class="titre or-texte">Favoris</h2>' +
    listeCartes(liste, "Aucun favori pour l'instant. Ouvre une analyse et appuie sur ☆");
}

function pageNotifications() {
  const n = notifications();
  return `<h2 class="titre or-texte">Notifications</h2>
  <section class="carte">${n.length
    ? n.map(x => `<div class="notif">${x}</div>`).join("")
    : '<p class="vide">Aucune notification.</p>'}</section>
  <p class="vide" style="padding-top:0">Les notifications sur le téléphone arriveront plus tard.</p>`;
}

// ---------- Navigation ----------
function afficher() {
  if (!pret) return;
  const [, page, param] = (location.hash || "#/").split("/");
  let html, actif = "accueil";

  if (page === "matchs") html = pageMatchs();
  else if (page === "match") html = pageAnalyse(param);
  else if (page === "live") { html = pageLive(); actif = "live"; }
  else if (page === "favoris") { html = pageFavoris(); actif = "favoris"; }
  else if (page === "stats") { html = pageBientot("Statistiques"); actif = "stats"; }
  else if (page === "profil") { html = pageBientot("Profil"); actif = "profil"; }
  else if (page === "notifications") html = pageNotifications();
  else if (page === "bientot") html = pageBientot("Module");
  else html = pageAccueil();

  $app.innerHTML = html;
  $retour.hidden = !["match", "matchs", "notifications"].includes(page);
  document.querySelectorAll(".nav a").forEach(a =>
    a.classList.toggle("actif", a.dataset.r === actif));
  const n = notifications().length;
  $badge.hidden = !n;
  $badge.textContent = n;
  window.scrollTo(0, 0);

  const bf = document.getElementById("btn-fav");
  if (bf) bf.onclick = () => {
    const id = Number(param);
    favoris = favoris.includes(id) ? favoris.filter(x => x !== id) : [...favoris, id];
    sauverFavoris();
    bf.textContent = favoris.includes(id) ? "★" : "☆";
  };
}

$retour.onclick = () => history.back();
window.addEventListener("hashchange", afficher);

$app.innerHTML = `<p class="vide">⏳ Chargement des matchs…<br>
  <small>Le serveur gratuit peut mettre jusqu'à 1 minute à se réveiller.</small></p>`;
charger().then(() => { pret = true; afficher(); });

setTimeout(() => {
  const s = document.getElementById("splash");
  s.style.opacity = 0;
  setTimeout(() => s.remove(), 600);
}, 1800);
