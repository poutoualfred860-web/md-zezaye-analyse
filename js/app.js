const $app = document.getElementById("app");
const $retour = document.getElementById("retour");

let favoris = [];
try { favoris = JSON.parse(localStorage.getItem("favoris") || "[]"); } catch (e) {}
function sauverFavoris() {
  try { localStorage.setItem("favoris", JSON.stringify(favoris)); } catch (e) {}
}

const ini = n => n.split(" ").map(m => m[0]).join("").slice(0, 2).toUpperCase();

const MODULES = [
  ["🏠","Accueil","#/"], ["📅","Matchs du jour","#/matchs"], ["🔍","Analyses","#/matchs"],
  ["🔴","Centre LIVE","#/live"], ["🤖","Pronostics IA","#/matchs"], ["✅","Pronostics SAFE",null],
  ["🎯","Scores exacts","#/matchs"], ["🟨","Cartons jaunes",null], ["🚩","Corners",null],
  ["💎","Value Bets",null], ["📊","Statistiques","#/stats"], ["🕘","Historique",null]
];

const AVERTISSEMENT = '<div class="info">Données de démonstration — les vraies données arrivent bientôt</div>';

function pageAccueil() {
  const cases = MODULES.map(m =>
    `<a class="module ${m[2] ? "" : "off"}" href="${m[2] || "#/bientot"}" style="text-decoration:none">
       <span>${m[0]}</span>${m[1]}</a>`).join("");
  return `<h2 class="titre or-texte">Bienvenue</h2>${AVERTISSEMENT}<div class="grille">${cases}</div>`;
}

function carteMatch(m) {
  return `<section class="carte">
    <div class="match-tete"><span>${m.pays} ${m.comp}</span><span>${m.heure}</span></div>
    <div class="match-corps">
      <div class="equipe"><div class="ecusson">${ini(m.dom)}</div>${m.dom}</div>
      <div class="vs">VS</div>
      <div class="equipe"><div class="ecusson">${ini(m.ext)}</div>${m.ext}</div>
    </div>
    <a class="petit-bouton" href="#/match/${m.id}" style="text-decoration:none">Voir l'analyse →</a>
  </section>`;
}

function pageMatchs() {
  return `<h2 class="titre or-texte">Matchs du jour</h2>${AVERTISSEMENT}` +
    MATCHS.map(carteMatch).join("");
}

function pageAnalyse(id) {
  const m = MATCHS.find(x => x.id === Number(id));
  if (!m) return '<p class="vide">Match introuvable.</p>';
  const max = Math.max(m.p1, m.pn, m.p2);
  const cls = v => (v === max ? "max" : "");
  const estFav = favoris.includes(m.id);
  const liste = m.points.map(p => `<li>${p}</li>`).join("");
  return `
  <section class="carte">
    <button class="fav" id="btn-fav">${estFav ? "★" : "☆"}</button>
    <h2 class="or-texte">${m.dom} vs ${m.ext}</h2>
    <p style="color:var(--gris);font-size:.8rem;margin-top:4px">${m.pays} ${m.comp} • ${m.journee} • ${m.heure}</p>
  </section>
  ${AVERTISSEMENT}
  <section class="carte">
    <h3>Probabilités 1X2</h3>
    <div class="proba">
      <div class="${cls(m.p1)}"><b>${m.p1}%</b>Victoire ${m.dom.split(" ")[0]}</div>
      <div class="${cls(m.pn)}"><b>${m.pn}%</b>Nul</div>
      <div class="${cls(m.p2)}"><b>${m.p2}%</b>Victoire ${m.ext.split(" ")[0]}</div>
    </div>
  </section>
  <section class="carte confiance">
    <div style="flex:1">
      <div class="ligne"><span>Over 2,5 buts</span><b>${m.over25}%</b></div>
      <div class="ligne"><span>Les 2 équipes marquent</span><b>${m.btts}%</b></div>
      <div class="ligne"><span>Score probable</span><b>${m.score}</b></div>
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
  const liste = MATCHS.filter(m => favoris.includes(m.id));
  if (!liste.length) return pageBientot("Favoris", "Aucun favori pour l'instant. Ouvre une analyse et appuie sur ☆");
  return '<h2 class="titre or-texte">Favoris</h2>' + liste.map(carteMatch).join("");
}

function afficher() {
  const h = location.hash || "#/";
  const [, page, param] = h.split("/");
  let html, actif = "accueil";

  if (page === "matchs") { html = pageMatchs(); }
  else if (page === "match") { html = pageAnalyse(param); }
  else if (page === "live") { html = pageBientot("LIVE"); actif = "live"; }
  else if (page === "favoris") { html = pageFavoris(); actif = "favoris"; }
  else if (page === "stats") { html = pageBientot("Statistiques"); actif = "stats"; }
  else if (page === "profil") { html = pageBientot("Profil"); actif = "profil"; }
  else if (page === "bientot") { html = pageBientot("Module"); }
  else { html = pageAccueil(); }

  $app.innerHTML = html;
  $retour.hidden = !(page === "match" || page === "matchs");
  document.querySelectorAll(".nav a").forEach(a =>
    a.classList.toggle("actif", a.dataset.r === actif));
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
afficher();

setTimeout(() => {
  const s = document.getElementById("splash");
  s.style.opacity = 0;
  setTimeout(() => s.remove(), 600);
}, 1800);
