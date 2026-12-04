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
const aujourdhui = () => new Date().toLocaleDateString("sv-SE");
const fmtDate = iso => new Date(iso + "T12:00:00")
  .toLocaleDateString("fr-FR", {weekday: "short", day: "numeric", month: "short"});
const f1 = n => (Math.round(n * 10) / 10).toString().replace(".", ",");
const f2 = n => (Math.round(n * 100) / 100).toString().replace(".", ",");

let AVERTISSEMENT = '<div class="info">Données de démonstration — aucun score ni logo n\'est inventé</div>';
let ERREUR_API = "";

const MODULES = [
  ["📅","Matchs du jour","#/matchs"], ["🔴","LIVE","#/live"], ["🤖","Pronostics IA","#/matchs"],
  ["🎯","Scores exacts","#/matchs"], ["📊","Statistiques","#/stats"], ["⭐","Favoris","#/favoris"],
  ["✅","Pronostics SAFE",null], ["🟨","Cartons",null], ["🚩","Corners",null],
  ["💎","Value Bets",null], ["🕘","Historique",null]
];

const NON_DISPO = [
  "Expected Goals (xG) et xGA",
  "Possession",
  "Joueurs blessés, suspendus et en forme",
  "Compositions probables et officielles",
  "Motivation, objectifs sportifs et déplacements"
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
  if (typeof API_URL !== "string" || !API_URL || API_URL.includes("TON-NOM")) {
    ERREUR_API = "le fichier js/config.js est absent ou incorrect.";
  } else {
    try {
      const ctrl = new AbortController();
      const t = setTimeout(() => ctrl.abort(), 90000);
      const r = await fetch(API_URL + "/matchs", {signal: ctrl.signal});
      clearTimeout(t);
      if (!r.ok) throw new Error("le serveur a répondu " + r.status);
      MATCHS_COURANTS = (await r.json()).map(normaliser);
      if (MATCHS_COURANTS.length && MATCHS_COURANTS.every(m => m.demo === false)) AVERTISSEMENT = "";
      return;
    } catch (e) {
      ERREUR_API = e.name === "AbortError"
        ? "le serveur met trop de temps à répondre."
        : "serveur injoignable (" + e.message + ").";
    }
  }
  MATCHS_COURANTS = MATCHS.map(normaliser);
  AVERTISSEMENT = `<div class="info">⚠️ Données de démonstration : ${esc(ERREUR_API)}
    <br><a href="#/" onclick="location.reload()" style="color:var(--or-clair)">Réessayer</a></div>`;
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
  const analyses = MATCHS_COURANTS.filter(m => m.p1 != null && m.statut !== "TERMINE");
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

// ---------- Analyse d'un match ----------
const ligne = (l, v) => `<div class="ligne"><span>${l}</span><b>${v}</b></div>`;
const bloc = (titre, contenu, ouvert) =>
  `<details class="bloc" ${ouvert ? "open" : ""}><summary>${titre}</summary><div class="contenu">${contenu}</div></details>`;
const pastilles = s => (s || "").split("").map(c =>
  `<span class="pastille p${c.toLowerCase()}">${c}</span>`).join("");

function blocProba(m, x) {
  const max = Math.max(x.p1, x.pn, x.p2);
  const cls = v => (v === max ? "max" : "");
  return `
  <section class="carte">
    <h3>Probabilités estimées 1X2</h3>
    <div class="proba">
      <div class="${cls(x.p1)}"><b>${x.p1}%</b>Victoire ${esc(m.dom.split(" ")[0])}</div>
      <div class="${cls(x.pn)}"><b>${x.pn}%</b>Nul</div>
      <div class="${cls(x.p2)}"><b>${x.p2}%</b>Victoire ${esc(m.ext.split(" ")[0])}</div>
    </div>
  </section>
  <section class="carte confiance">
    <div style="flex:1">
      ${ligne("Over 2,5 buts", x.over25 + "%")}
      ${ligne("Les 2 équipes marquent", x.btts + "%")}
      ${ligne("Score probable", esc(x.score))}
    </div>
    <div style="text-align:center;font-size:.75rem">Indice de confiance
      <div class="anneau" style="--p:${x.confiance}"><span>${x.confiance}</span></div>
    </div>
  </section>`;
}

function blocPoints(points) {
  if (!points || !points.length) return "";
  return `<section class="carte"><h3>Analyse détaillée</h3>
    <ul class="points">${points.map(p => `<li>${esc(p)}</li>`).join("")}</ul></section>`;
}

function bilanLigne(label, b) {
  if (!b || !b.n) return ligne(label, "—");
  return ligne(label, `${b.v}V ${b.nu}N ${b.d}D · ${b.bm}-${b.be}`);
}

function formeBloc(nom, f) {
  if (!f || !f.n) return `<h4>${esc(nom)}</h4><p class="note">Forme indisponible.</p>`;
  const l = f.l10;
  const moy = l.n ? ligne("Moyenne (10 derniers)",
    `${f1(l.bm / l.n)} marqués • ${f1(l.be / l.n)} encaissés`) : "";
  return `<h4>${esc(nom)} ${pastilles(f.sequence)}</h4>
    ${bilanLigne("5 derniers matchs", f.l5)}
    ${bilanLigne("10 derniers matchs", f.l10)}
    ${bilanLigne("À domicile (sur les 10)", f.domicile)}
    ${bilanLigne("À l'extérieur (sur les 10)", f.exterieur)}
    ${moy}`;
}

function h2hBloc(m, h) {
  if (!h || !h.n) return `<p class="note">Aucune confrontation récente disponible (ou donnée non incluse dans l'offre gratuite).</p>`;
  const liste = (h.derniers || []).map(x => ligne(
    `${new Date(x.date).toLocaleDateString("fr-FR", {month: "short", year: "numeric"})} • ${esc(x.dom)}`,
    `${esc(x.score)} ${esc(x.ext)}`)).join("");
  return `
    ${ligne("Victoires " + esc(m.dom), h.v_dom)}
    ${ligne("Matchs nuls", h.nu)}
    ${ligne("Victoires " + esc(m.ext), h.v_ext)}
    ${ligne("Buts marqués", `${esc(m.dom)} ${h.buts_dom} • ${esc(m.ext)} ${h.buts_ext}`)}
    ${ligne("Moyenne de buts par match", f1(h.moy_buts))}
    ${ligne("Plus de 2,5 buts", h.over25 + "% des matchs")}
    ${ligne("Les 2 équipes marquent", h.btts + "% des matchs")}
    <h4>Derniers matchs</h4>${liste}
    <p class="note">Sur les ${h.n} dernières confrontations fournies par la source.</p>`;
}

const STATS_LIGNES = [
  ["tirs", "Tirs", "tirés", "subis"],
  ["cadres", "Tirs cadrés", "tirés", "subis"],
  ["corners", "Corners", "obtenus", "concédés"],
  ["fautes", "Fautes", "commises", "subies"],
  ["jaunes", "Cartons jaunes", "reçus", "adverses"],
  ["rouges", "Cartons rouges", "reçus", "adverses"]
];

function statsBloc(m, s) {
  if (!s || !s.disponible)
    return `<p class="note">${esc((s && s.raison) || "Statistiques indisponibles.")}</p>`;
  const a = s.attendu;
  const att = (nom, x) => ligne(nom, `${f1(x.dom)} – ${f1(x.ext)} (total ${f1(x.total)})`);
  const plus = (nom, obj) => Object.entries(obj).map(([k, v]) =>
    ligne(`Plus de ${k.replace(".", ",")} ${nom} (estimation)`, v + "%")).join("");
  const equipe = (nom, e) => `<h4>${esc(nom)} <span class="note">(moyennes sur ${e.saison.n} matchs)</span></h4>` +
    STATS_LIGNES.map(([k, l, p, c]) =>
      ligne(l, `${f2(e.saison[k].pour)} ${p} • ${f2(e.saison[k].contre)} ${c}`)).join("");
  return `<h4>Attendu pour ce match</h4>
    ${att("Tirs", a.tirs)}${att("Tirs cadrés", a.cadres)}
    ${att("Corners", a.corners)}${plus("corners", a.corners.plus)}
    ${att("Fautes", a.fautes)}
    ${att("Cartons jaunes", a.jaunes)}${plus("cartons jaunes", a.jaunes.plus)}
    ${equipe(m.dom, s.dom)}${equipe(m.ext, s.ext)}
    <p class="note">Source : football-data.co.uk (moyennes de la saison). Estimations statistiques, aucune certitude.</p>`;
}

function avancees(m, a) {
  let s = "";
  [[m.dom, a.classement_dom], [m.ext, a.classement_ext]].forEach(([nom, c]) => {
    if (c) s += `<h4>${esc(nom)}</h4>
      ${ligne("Efficacité offensive", f1(c.buts_pm) + " but(s) par match")}
      ${ligne("Solidité défensive", f1(c.encaisses_pm) + " encaissé(s) par match")}`;
  });
  s += `<div id="zone-stats"><p class="note">⏳ Tirs, corners, fautes et cartons en cours de chargement…</p></div>`;
  s += `<h4>Non disponibles</h4><ul class="liste-nd">${NON_DISPO.map(x => `<li>${esc(x)}</li>`).join("")}</ul>
    <p class="note">Ces données ne sont pas fournies par les sources gratuites. Aucune valeur n'est inventée.</p>`;
  return s;
}

function joueursBloc(m, j) {
  if (!j) return `<p class="note">Données joueurs indisponibles.</p>`;
  const liste = l => l.length ? l.map(p => ligne(esc(p.nom),
    `${p.buts} but(s)${p.passes != null ? " • " + p.passes + " passe(s) D." : ""}`)).join("")
    : `<p class="note">Aucun joueur dans le classement des buteurs.</p>`;
  return `<h4>${esc(m.dom)}</h4>${liste(j.dom)}<h4>${esc(m.ext)}</h4>${liste(j.ext)}
    <p class="note">Meilleurs buteurs de la compétition. Joueurs en forme, blessés, suspendus et compositions : non disponibles.</p>`;
}

function contexteBloc(m, a) {
  let s = ligne("Compétition", `${esc(m.comp)} • ${esc(m.journee)}`);
  [[m.dom, a.classement_dom, a.fatigue_dom, "domicile"],
   [m.ext, a.classement_ext, a.fatigue_ext, "l'extérieur"]].forEach(([nom, c, f, lieu]) => {
    s += `<h4>${esc(nom)}</h4>`;
    if (c) {
      s += ligne("Classement", `${c.position}ᵉ / ${c.equipes} • ${c.points} pts`);
      s += ligne("Écart avec le leader", c.ecart_leader + " pt(s)");
      s += ligne("Situation (indicatif)", esc(c.zone));
      if (c.lieu) s += ligne("Bilan à " + lieu,
        `${c.lieu.v}V ${c.lieu.nu}N ${c.lieu.d}D • ${f1(c.lieu.pts_pm)} pts/match`);
    }
    if (f) {
      s += ligne("Jours de repos", f.repos);
      s += ligne("Matchs sur les 14 derniers jours", f.matchs_14j);
    }
  });
  return s + `<p class="note">Repos et enchaînement calculés sur les compétitions couvertes (hors coupes nationales). Motivation et déplacements : non disponibles.</p>`;
}

function rendreAnalyse(m, a) {
  if (!a.disponible) return `<p class="vide">${esc(a.raison || "Analyse indisponible.")}</p>`;
  let h = "";
  if (a.modele) {
    h += blocProba(m, a.modele);
    h += `<section class="carte">${ligne("Buts attendus (estimation)",
      `${f1(a.modele.buts_dom)} – ${f1(a.modele.buts_ext)}`)}</section>`;
  } else if (m.p1 != null) {
    h += blocProba(m, m);
  }
  h += blocPoints(a.points);
  h += `<p class="note" style="margin:0 16px">Estimations statistiques générées automatiquement : aucune certitude de résultat.</p>`;
  h += bloc("A. Forme des équipes",
    formeBloc(m.dom, a.forme_dom) + formeBloc(m.ext, a.forme_ext) +
    `<p class="note">Format : V N D · buts marqués-encaissés. Compétitions couvertes uniquement.</p>`, true);
  h += bloc("B. Confrontations directes", h2hBloc(m, a.h2h), true);
  h += bloc("C. Statistiques avancées", avancees(m, a), true);
  h += bloc("D. Joueurs", joueursBloc(m, a.joueurs), false);
  h += bloc("E. Contexte du match", contexteBloc(m, a), false);
  if (a.erreurs && a.erreurs.length)
    h += `<div class="info">Données non récupérées : ${a.erreurs.map(esc).join(" • ")}</div>`;
  return h;
}

async function chargerStats(id) {
  const m = MATCHS_COURANTS.find(x => x.id === id);
  if (!m || !document.getElementById("zone-stats")) return;
  try {
    const r = await fetch(API_URL + "/matchs/" + id + "/stats");
    const s = await r.json();
    const z = document.getElementById("zone-stats");
    if (z) z.innerHTML = statsBloc(m, s);
  } catch (e) {
    const z = document.getElementById("zone-stats");
    if (z) z.innerHTML = '<p class="note">Statistiques indisponibles pour le moment.</p>';
  }
}

async function chargerAnalyse(id) {
  const m = MATCHS_COURANTS.find(x => x.id === id);
  const zone = document.getElementById("analyse-zone");
  if (!m || !zone || m.demo !== false || typeof API_URL !== "string" || !API_URL) return;
  zone.insertAdjacentHTML("beforeend",
    `<p class="vide" id="analyse-chargement">⏳ Analyse complète en cours (jusqu'à 30 secondes)…</p>`);
  try {
    const r = await fetch(API_URL + "/matchs/" + id + "/analyse");
    const a = await r.json();
    if (location.hash !== "#/match/" + id) return;
    zone.innerHTML = rendreAnalyse(m, a);
    chargerStats(id);
  } catch (e) {
    const c = document.getElementById("analyse-chargement");
    if (c) c.textContent = "Analyse complète indisponible pour le moment.";
  }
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

  let corps = "";
  if (m.p1 != null) {
    corps = blocProba(m, m) + blocPoints(m.points);
  } else {
    corps = '<p class="vide">Analyse indisponible pour ce match.</p>';
  }
  return entete + `<div id="analyse-zone">${corps}</div>`;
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

  if (page === "match") chargerAnalyse(Number(param));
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
