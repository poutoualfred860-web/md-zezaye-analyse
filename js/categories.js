// Catégories de matchs : EN DIRECT, DU JOUR, À VENIR, TERMINÉS (ajouté après live.js)
document.head.insertAdjacentHTML("beforeend", `<style>
.onglets{display:flex;gap:6px;margin:12px 16px 0;overflow-x:auto}
.onglets a{flex:1;min-width:max-content;text-align:center;padding:9px 10px;border:1px solid var(--or-fonce);
  border-radius:20px;color:var(--blanc);text-decoration:none;font-size:.78rem;background:var(--carte);white-space:nowrap}
.onglets a.actif{background:linear-gradient(180deg,var(--or-clair),var(--or));color:#000;font-weight:800}
.filtres{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:12px 16px}
.filtres select,.filtres input{width:100%;padding:10px;border-radius:10px;border:1px solid var(--or-fonce);
  background:#111;color:#fff;font-size:.85rem}
.filtres input{grid-column:1/3}
.jour-titre{margin:16px 16px 0;color:var(--or-clair);font-size:.85rem;font-weight:800;text-transform:capitalize}
.st-annule{background:#7f1d1d;color:#fecaca}
.st-susp{background:#78350f;color:#fde68a}
.sous-score{font-size:.72rem;color:var(--gris);text-align:center;margin-top:4px}
.attente{color:var(--or-clair);font-size:.72rem;text-align:center;margin-top:6px}
.fin{margin-top:10px;border-top:1px solid #222;padding-top:6px}
.fin summary{cursor:pointer;color:var(--or-clair);font-size:.82rem;padding:6px 0}
.heure-grande{font-size:1.2rem;font-weight:800;color:var(--or-clair)}
</style>`);

// ---------- Fuseau horaire (réglable dans Profil) ----------
function optTz() {
  try {
    const z = localStorage.getItem("fuseau");
    if (z) { new Date().toLocaleString("fr-FR", {timeZone: z}); return {timeZone: z}; }
  } catch (e) {}
  return {};
}
const jourLocal = m => m.utc ? new Date(m.utc).toLocaleDateString("sv-SE", optTz()) : m.date;
const heureLocale = m => m.utc
  ? new Date(m.utc).toLocaleTimeString("fr-FR", Object.assign({hour: "2-digit", minute: "2-digit"}, optTz()))
  : m.heure;
const aujourdhuiLocal = () => new Date().toLocaleDateString("sv-SE", optTz());
const jourLisible = iso => new Date(iso + "T12:00:00")
  .toLocaleDateString("fr-FR", {weekday: "long", day: "numeric", month: "long"});
const coupEnvoiPasse = m => m.utc && (Date.now() - new Date(m.utc).getTime()) > 120000;

// ---------- Catégorie unique d'un match (d'après le statut officiel) ----------
function categorie(m) {
  if (m.statut === "EN_DIRECT") return "live";
  if (m.statut === "TERMINE") return "termine";
  if (["REPORTE", "SUSPENDU", "ANNULE"].includes(m.statut)) return "autre";
  const j = jourLocal(m), t = aujourdhuiLocal();
  if (j === t) return "jour";
  if (j > t) return "avenir";
  return "autre"; // date passée mais statut jamais mis à jour par la source
}
const cat = c => MATCHS_COURANTS.filter(m => categorie(m) === c);
const cle = m => m.utc || (m.date + "T" + m.heure);
const parHeure = (a, b) => cle(a).localeCompare(cle(b));
const parRecent = (a, b) => cle(b).localeCompare(cle(a));

// ---------- Statut avec minute / chronomètre ----------
const mmss = s => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
const pastille = (cls, txt) => `<span class="statut ${cls}">${txt}</span>`;

function statutHtml(m) {
  if (m.statut === "EN_DIRECT") {
    const l = m.libelle || "En direct";
    const fixes = ["Mi-temps", "Pause", "Tirs au but", "Suspendu", "Interrompu",
      "Fin du temps réglementaire", "Fin des prolongations"];
    if (fixes.includes(l)) return pastille("st-direct", l.toUpperCase());
    const suffixe = l === "Prolongation" ? " • PROLONG." : "";
    if (m.secondes != null)
      return `<span class="statut st-direct chrono" data-base="${m.secondes}" data-t0="${m.t0 || Date.now()}"
        data-suffixe="${suffixe}">EN DIRECT ${mmss(m.secondes)}${suffixe}</span>`;
    if (m.minute != null) return pastille("st-direct", `EN DIRECT ${esc(m.minute)}'${suffixe}`);
    return pastille("st-direct", "EN DIRECT" + suffixe);
  }
  if (m.statut === "TERMINE") {
    const d = m.detail === "PROLONGATIONS" ? " (après prol.)" : (m.detail === "TIRS_AU_BUT" ? " (t.a.b.)" : "");
    return pastille("st-fini", "Terminé" + d);
  }
  if (m.statut === "REPORTE") return pastille("st-venir", "Reporté");
  if (m.statut === "SUSPENDU") return pastille("st-susp", "Suspendu");
  if (m.statut === "ANNULE") return pastille("st-annule", "Annulé");
  return pastille("st-venir", "À venir");
}

setInterval(() => {
  document.querySelectorAll(".chrono").forEach(el => {
    const s = Number(el.dataset.base) + Math.floor((Date.now() - Number(el.dataset.t0)) / 1000);
    el.textContent = "EN DIRECT " + mmss(s) + (el.dataset.suffixe || "");
  });
}, 1000);

// ---------- Cartes ----------
const teteCarte = m => `<div class="match-tete"><span>${esc(m.pays)} ${esc(m.comp)}</span>${statutHtml(m)}</div>`;
const equipesCarte = (m, milieu) => `<div class="match-corps">
  <div class="equipe">${ecusson(m.dom, m.dom_logo)}${esc(m.dom)}</div>${milieu}
  <div class="equipe">${ecusson(m.ext, m.ext_logo)}${esc(m.ext)}</div></div>`;
const boutonCarte = (m, txt) =>
  `<a class="petit-bouton" href="#/match/${m.id}" style="text-decoration:none">${txt}</a>`;
const scoreCarte = m => (m.score_dom != null && m.score_ext != null)
  ? `<div class="score">${m.score_dom} - ${m.score_ext}</div>` : `<div class="vs">–</div>`;

function carteLive(m) {
  return `<section class="carte">${teteCarte(m)}
    ${equipesCarte(m, scoreCarte(m))}
    <div class="date-heure">Coup d'envoi à ${esc(heureLocale(m))}</div>
    ${boutonCarte(m, "Voir le match")}</section>`;
}

function carteJour(m) {
  const attente = coupEnvoiPasse(m)
    ? `<div class="attente">Coup d'envoi passé : en attente de confirmation du statut officiel</div>` : "";
  return `<section class="carte">${teteCarte(m)}
    ${equipesCarte(m, `<div class="heure-grande">${esc(heureLocale(m))}</div>`)}
    <div class="date-heure">Coup d'envoi à ${esc(heureLocale(m))}</div>${attente}
    ${boutonCarte(m, "Analyser")}</section>`;
}

function carteAvenir(m) {
  return `<section class="carte">${teteCarte(m)}
    ${equipesCarte(m, `<div class="vs">VS</div>`)}
    <div class="date-heure">${esc(jourLisible(jourLocal(m)))} • ${esc(heureLocale(m))}</div>
    ${boutonCarte(m, "Analyser")}</section>`;
}

function resultatTexte(m) {
  if (m.score_dom == null || m.score_ext == null) return "Score non fourni par la source";
  let d = m.score_dom, e = m.score_ext;
  if (d === e && m.tab_dom != null && m.tab_ext != null) { d = m.tab_dom; e = m.tab_ext; }
  return d > e ? "Victoire " + m.dom : (e > d ? "Victoire " + m.ext : "Match nul");
}

function carteTermine(m) {
  let sous = "";
  if (m.detail === "PROLONGATIONS") sous = "Après prolongations";
  if (m.detail === "TIRS_AU_BUT")
    sous = m.tab_dom != null ? `Tirs au but : ${m.tab_dom} - ${m.tab_ext}` : "Après tirs au but";
  const stats = m.demo === false ? `<details class="fin" ontoggle="chargerFinales(${m.id}, this)">
    <summary>Statistiques finales</summary><div class="zone-fin"></div></details>` : "";
  return `<section class="carte">${teteCarte(m)}
    ${equipesCarte(m, scoreCarte(m))}
    ${sous ? `<div class="sous-score">${sous}</div>` : ""}
    <div class="date-heure">${esc(jourLisible(jourLocal(m)))} • Résultat : ${esc(resultatTexte(m))}</div>
    ${stats}${boutonCarte(m, "Voir l'analyse")}</section>`;
}

function carteAutre(m) {
  const passe = !["REPORTE", "SUSPENDU", "ANNULE"].includes(m.statut);
  return `<section class="carte">${teteCarte(m)}
    ${equipesCarte(m, `<div class="vs">–</div>`)}
    <div class="date-heure">${esc(jourLisible(jourLocal(m)))} • ${esc(heureLocale(m))}</div>
    ${passe ? `<div class="attente">Statut officiel non confirmé par la source</div>` : ""}
    ${boutonCarte(m, "Voir le match")}</section>`;
}

// carteMatch (utilisée par les Favoris, etc.) choisit la bonne carte
function carteMatch(m) {
  const c = categorie(m);
  if (c === "live") return carteLive(m);
  if (c === "termine") return carteTermine(m);
  if (c === "jour") return carteJour(m);
  if (c === "avenir") return carteAvenir(m);
  return carteAutre(m);
}

async function chargerFinales(id, el) {
  if (!el.open || el.dataset.ok) return;
  const z = el.querySelector(".zone-fin");
  z.innerHTML = '<p class="note">⏳ Chargement…</p>';
  try {
    const r = await fetch(API_URL + "/matchs/" + id + "/stats_finales");
    const s = await r.json();
    if (s.disponible) {
      el.dataset.ok = "1";
      z.innerHTML = s.lignes.map(barreLive).join("") + `<p class="note">Source : ${esc(s.source)}</p>`;
    } else {
      z.innerHTML = `<p class="note">${esc(s.raison || "Statistiques indisponibles.")}</p>`;
    }
  } catch (e) {
    z.innerHTML = '<p class="note">Statistiques indisponibles pour le moment.</p>';
  }
}

const liste = (arr, fn, vide) => arr.length ? arr.map(fn).join("") : `<p class="vide">${vide}</p>`;

function groupesParJour(arr, fn, ordre) {
  let h = "", dernier = "";
  arr.sort(ordre).forEach(m => {
    const j = jourLocal(m);
    if (j !== dernier) { dernier = j; h += `<div class="jour-titre">${esc(jourLisible(j))}</div>`; }
    h += fn(m);
  });
  return h;
}

// ---------- Page « Matchs » avec 4 onglets indépendants ----------
const ONGLETS = [["live", "🔴 En direct", "live"], ["jour", "📅 Du jour", "jour"],
  ["avenir", "⏭️ À venir", "avenir"], ["termines", "✅ Terminés", "termine"]];
let FILTRES = {date: "", comp: "", equipe: ""};

function onglets(actif) {
  return `<div class="onglets">${ONGLETS.map(([k, l, c]) =>
    `<a class="${k === actif ? "actif" : ""}" href="#/matchs/${k}">${l} (${cat(c).length})</a>`).join("")}</div>`;
}

function listeAvenir() {
  const q = FILTRES.equipe.trim().toLowerCase();
  const arr = cat("avenir").filter(m =>
    (!FILTRES.date || jourLocal(m) === FILTRES.date) &&
    (!FILTRES.comp || m.comp === FILTRES.comp) &&
    (!q || m.dom.toLowerCase().includes(q) || m.ext.toLowerCase().includes(q)));
  return arr.length ? groupesParJour(arr, carteAvenir, parHeure)
    : '<p class="vide">Aucun match ne correspond à ces filtres.</p>';
}

function majAvenir() {
  const z = document.getElementById("liste-avenir");
  if (z) z.innerHTML = listeAvenir();
}

function blocAutres() {
  const arr = cat("autre").sort(parHeure);
  if (!arr.length) return "";
  return `<div class="section"><h3 class="or-texte">⚠️ Reportés, suspendus, annulés</h3></div>${arr.map(carteAutre).join("")}`;
}

function contenuAvenir() {
  const tous = cat("avenir");
  const dates = [...new Set(tous.map(jourLocal))].sort();
  const comps = [...new Set(tous.map(m => m.comp))].sort();
  const opt = (v, l, sel) => `<option value="${esc(v)}" ${sel ? "selected" : ""}>${esc(l)}</option>`;
  return `<div class="filtres">
    <select onchange="FILTRES.date=this.value;majAvenir()">${opt("", "Toutes les dates", !FILTRES.date)}
      ${dates.map(d => opt(d, jourLisible(d), FILTRES.date === d)).join("")}</select>
    <select onchange="FILTRES.comp=this.value;majAvenir()">${opt("", "Tous les championnats", !FILTRES.comp)}
      ${comps.map(c => opt(c, c, FILTRES.comp === c)).join("")}</select>
    <input type="search" placeholder="Rechercher une équipe" value="${esc(FILTRES.equipe)}"
      oninput="FILTRES.equipe=this.value;majAvenir()">
  </div><div id="liste-avenir">${listeAvenir()}</div>${blocAutres()}`;
}

function pageMatchs() {
  const onglet = (location.hash.split("/")[2] || "jour");
  const tete = `<h2 class="titre or-texte">Matchs</h2>${AVERTISSEMENT}${onglets(onglet)}`;
  if (onglet === "live") return tete + liste(cat("live"), carteLive, "Aucun match en direct pour le moment.");
  if (onglet === "termines")
    return tete + (cat("termine").length
      ? groupesParJour(cat("termine"), carteTermine, parRecent)
        + '<p class="vide" style="padding-top:12px">Les matchs terminés sont conservés environ 6 jours.</p>'
      : '<p class="vide">Aucun match terminé récemment.</p>');
  if (onglet === "avenir") return tete + contenuAvenir();
  return tete + liste(cat("jour").sort(parHeure), carteJour, "Aucun match à venir aujourd'hui.");
}

function pageLive() {
  const d = cat("live");
  const note = (!d.length && typeof LIVE_RAISON === "string" && LIVE_RAISON)
    ? `<div class="info">Direct indisponible : ${esc(LIVE_RAISON)}</div>` : "";
  return `<h2 class="titre or-texte">LIVE</h2>${note}` + liste(d, carteLive, "Aucun match en direct pour le moment.");
}

// ---------- Accueil ----------
const RAPIDE = [["🔴", "En direct", "#/matchs/live"], ["📅", "Du jour", "#/matchs/jour"],
  ["⏭️", "À venir", "#/matchs/avenir"], ["✅", "Terminés", "#/matchs/termines"],
  ["⭐", "Favoris", "#/favoris"], ["👤", "Fuseau horaire", "#/profil"]];

function pageAccueil() {
  const t = aujourdhuiLocal();
  const live = cat("live"), jour = cat("jour").sort(parHeure);
  const avenir = cat("avenir").sort(parHeure), finis = cat("termine").sort(parRecent);
  const analyses = MATCHS_COURANTS.filter(m => m.p1 != null && ["live", "jour", "avenir"].includes(categorie(m)));
  const meilleures = [...analyses].sort((a, b) => b.confiance - a.confiance).slice(0, 3);
  const reco = [...analyses].sort((a, b) => choix(b).pct - choix(a).pct).slice(0, 3);
  const favs = MATCHS_COURANTS.filter(m => favoris.includes(m.id));
  const moy = analyses.length
    ? Math.round(analyses.reduce((s, m) => s + m.confiance, 0) / analyses.length) : "—";
  const dateLongue = new Date().toLocaleDateString("fr-FR",
    Object.assign({weekday: "long", day: "numeric", month: "long", year: "numeric"}, optTz()));
  const rapide = RAPIDE.map(r => `<a href="${r[2]}">${r[0]} ${r[1]}</a>`).join("");

  return `
  <p class="date-jour">📅 ${dateLongue.charAt(0).toUpperCase() + dateLongue.slice(1)}</p>
  ${AVERTISSEMENT}
  <div class="rapide">${rapide}</div>
  <div class="stats">
    <div class="stat"><b>${MATCHS_COURANTS.filter(m => jourLocal(m) === t).length}</b>Matchs aujourd'hui</div>
    <div class="stat"><b>${live.length}</b>En direct</div>
    <div class="stat"><b>${analyses.length}</b>Analyses disponibles</div>
    <div class="stat"><b>${moy}</b>Confiance moyenne</div>
  </div>

  ${titreSection("🔴 En direct", "#/matchs/live")}
  ${liste(live, carteLive, "Aucun match en direct pour le moment.")}

  ${titreSection("📅 Matchs du jour", "#/matchs/jour")}
  ${liste(jour.slice(0, 3), carteJour, "Aucun match à venir aujourd'hui.")}

  ${titreSection("⏭️ Matchs à venir", "#/matchs/avenir")}
  ${liste(avenir.slice(0, 3), carteAvenir, "Aucun match à venir pour le moment.")}

  ${titreSection("✅ Matchs terminés", "#/matchs/termines")}
  ${liste(finis.slice(0, 3), carteTermine, "Aucun match terminé récemment.")}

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
  ${liste(favs.slice(0, 2), carteMatch, "Aucun favori. Ouvre une analyse et appuie sur ☆")}`;
}

function notifications() {
  const n = [], t = aujourdhuiLocal();
  const nl = cat("live").length, nj = cat("jour").length;
  if (nl) n.push(`🔴 ${nl} match(s) en direct`);
  if (nj) n.push(`📅 ${nj} match(s) à venir aujourd'hui`);
  MATCHS_COURANTS.filter(m => favoris.includes(m.id) && jourLocal(m) === t && categorie(m) === "jour")
    .forEach(m => n.push(`⭐ Favori aujourd'hui : ${esc(m.dom)} vs ${esc(m.ext)} à ${esc(heureLocale(m))}`));
  return n;
}

// ---------- Profil : choix du fuseau horaire ----------
const FUSEAUX = [["", "Automatique (celui du téléphone)"], ["Europe/Paris", "France, Belgique, Suisse (Paris)"],
  ["Europe/London", "Royaume-Uni (Londres)"], ["Africa/Abidjan", "Côte d'Ivoire, Sénégal, Mali (Abidjan)"],
  ["Africa/Lagos", "Nigeria, Cameroun, Bénin (Lagos)"], ["Africa/Kinshasa", "RD Congo ouest, Gabon (Kinshasa)"],
  ["Africa/Lubumbashi", "RD Congo est (Lubumbashi)"], ["Africa/Algiers", "Algérie"],
  ["Africa/Casablanca", "Maroc"], ["Africa/Tunis", "Tunisie"], ["Africa/Johannesburg", "Afrique du Sud"],
  ["America/Toronto", "Canada est (Toronto, Montréal)"], ["America/New_York", "États-Unis est (New York)"],
  ["Asia/Dubai", "Émirats (Dubaï)"]];

function changerFuseau(v) {
  try { if (v) localStorage.setItem("fuseau", v); else localStorage.removeItem("fuseau"); } catch (e) {}
  location.reload();
}

function pageProfil() {
  let actuel = "";
  try { actuel = localStorage.getItem("fuseau") || ""; } catch (e) {}
  const auto = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const maintenant = new Date().toLocaleTimeString("fr-FR", Object.assign({hour: "2-digit", minute: "2-digit"}, optTz()));
  return `<h2 class="titre or-texte">Profil</h2>
  <section class="carte"><h3>Fuseau horaire</h3>
    <p class="note">Les heures de coup d'envoi et le classement par jour utilisent ce fuseau.</p>
    <div class="filtres" style="margin:10px 0 0"><select style="grid-column:1/3" onchange="changerFuseau(this.value)">
      ${FUSEAUX.map(([v, l]) => `<option value="${esc(v)}" ${v === actuel ? "selected" : ""}>${esc(l)}</option>`).join("")}
    </select></div>
    ${ligne("Fuseau du téléphone", esc(auto))}
    ${ligne("Heure actuelle dans l'application", esc(maintenant))}
  </section>`;
}

const pageBientotOriginal = pageBientot;
pageBientot = function (titre, message) {
  return titre === "Profil" ? pageProfil() : pageBientotOriginal(titre, message);
};

// ---------- Statistiques finales sur la page d'un match terminé ----------
async function chargerFinalesPage(id) {
  const z = document.getElementById("zf");
  if (!z) return;
  try {
    const r = await fetch(API_URL + "/matchs/" + id + "/stats_finales");
    const s = await r.json();
    if (location.hash !== "#/match/" + id) return;
    z.innerHTML = s.disponible
      ? s.lignes.map(barreLive).join("") + `<p class="note">Source : ${esc(s.source)}</p>`
      : `<p class="note">${esc(s.raison || "Statistiques indisponibles.")}</p>`;
  } catch (e) {
    z.innerHTML = '<p class="note">Statistiques indisponibles pour le moment.</p>';
  }
}

function apresAffichageCat() {
  const [, page, param] = (location.hash || "#/").split("/");
  if (page !== "match") return;
  const m = MATCHS_COURANTS.find(x => x.id === Number(param));
  const ancre = document.getElementById("analyse-zone");
  if (!m || !ancre || m.demo !== false || categorie(m) !== "termine") return;
  ancre.insertAdjacentHTML("beforebegin",
    '<section class="carte"><h3>Statistiques finales</h3><div id="zf"><p class="note">⏳ Chargement…</p></div></section>');
  chargerFinalesPage(m.id);
}

const afficherAvantCat = afficher;
afficher = function () { afficherAvantCat(); apresAffichageCat(); };
window.removeEventListener("hashchange", afficherAvantCat);
window.addEventListener("hashchange", afficher);
