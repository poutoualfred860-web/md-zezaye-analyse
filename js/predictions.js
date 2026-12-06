// PRONOSTICS MD ZEZAYE : sélections, tickets, performances (ajouté après predictions.js)
document.head.insertAdjacentHTML("beforeend", `<style>
.pr-sel{border-top:1px solid #222}
.pr-sel>summary{display:flex;align-items:center;gap:8px;padding:10px 0;cursor:pointer;list-style:none;font-size:.88rem}
.pr-sel>summary::-webkit-details-marker{display:none}
.pr-proba{font-weight:800;color:var(--or-clair)}
.pr-det{padding:0 0 10px;font-size:.8rem}
.pr-det h5{margin:10px 0 4px;font-size:.8rem;color:var(--or-clair)}
.ticket-sel{padding:8px 0;border-top:1px solid #222;font-size:.85rem}
.gros{font-size:1.5rem;font-weight:800;color:var(--or-clair);text-align:center;margin:8px 0}
table.perf{width:100%;border-collapse:collapse;font-size:.8rem}
table.perf td,table.perf th{padding:6px 4px;text-align:right;border-top:1px solid #222}
table.perf td:first-child,table.perf th:first-child{text-align:left}
.oui{color:var(--vert)}.non{color:var(--rouge)}
</style>`);

const pageHash = () => (location.hash || "#/").split("/")[1];
const pageSous = () => (location.hash || "#/").split("/")[2] || "";
const TAILLES_FAIBLES = 20;

const dateCalc = iso => iso
  ? new Date(iso).toLocaleString("fr-FR", Object.assign({day: "numeric", month: "short",
    hour: "2-digit", minute: "2-digit"}, optTz())) : "—";
const quand = iso => {
  const j = new Date(iso).toLocaleDateString("sv-SE", optTz());
  const h = new Date(iso).toLocaleTimeString("fr-FR", Object.assign({hour: "2-digit", minute: "2-digit"}, optTz()));
  return `${jourLisible(j)} • ${h}`;
};
const confBadge = c => `<span class="conf conf-${CONF[c] || "f"}">${esc(c)}</span>`;
const dispo = () => typeof API_URL === "string" && API_URL && MATCHS_COURANTS.some(m => m.demo === false);

function pagePronostics() {
  const s = pageSous() || "selections";
  const onglets3 = [["selections", "🎯 Pronostics"], ["tickets", "🎟️ Tickets"], ["performances", "📈 Performances"]];
  return `<h2 class="titre or-texte">PRONOSTICS MD ZEZAYE</h2>
  <div class="info">Pronostics calculés par le moteur interne de MD ZEZAYE ANALYSE. Aucun pronostic n'est copié
    d'un site extérieur. Ce sont des probabilités estimées, jamais des certitudes.</div>
  <div class="onglets">${onglets3.map(([k, l]) =>
    `<a class="${k === s ? "actif" : ""}" href="#/pronostics/${k}">${l}</a>`).join("")}</div>
  <div id="zone-pronos"><p class="vide">⏳ Chargement…</p></div>`;
}

function selectionHtml(s) {
  const ul = (t, a) => (a && a.length)
    ? `<h5>${t}</h5><ul class="raisons">${a.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : "";
  return `<details class="pr-sel"><summary><span class="mnom">${esc(s.libelle)}</span>
    <span class="pr-proba">${pourcent(s.proba)}</span>${confBadge(s.confiance)}</summary>
    <div class="pr-det">
      ${s.explication ? `<p class="note">${esc(s.explication)}</p>` : ""}
      ${ul("📊 Statistiques justificatives", s.stats)}
      ${ul("✅ Éléments favorables", s.favorables)}
      ${ul("⚠️ Éléments défavorables", s.defavorables)}
      ${ul("🚩 Risques", s.risques)}
      <p class="note">Indice de fiabilité : ${s.indice}/100 • Calculé le ${esc(dateCalc(s.calcule_le))}</p>
    </div></details>`;
}

function rendreSelections(d) {
  const etat = d.calcul_en_cours
    ? '<div class="info">⏳ Calcul en cours (1 à 2 minutes la première fois). Cette page se met à jour toute seule.</div>' : "";
  if (!d.matchs.length)
    return etat + `<p class="vide">Aucune sélection fiable pour le moment.<br><small>Les pronostics sont calculés
      pour les matchs des 72 prochaines heures des 5 grands championnats, avec assez de données.</small></p>`;
  return etat + d.matchs.map(m => `<section class="carte">
    <div class="match-tete"><span>${esc(m.pays)} ${esc(m.comp)}</span><span class="statut st-venir">À venir</span></div>
    ${equipesCarte(m, '<div class="vs">VS</div>')}
    <div class="date-heure">${esc(quand(m.utc))}</div>
    ${m.selections.map(selectionHtml).join("")}
    ${m.score_exact ? ligne("Score exact probable", `${esc(m.score_exact.libelle.replace("Score exact probable : ", ""))} (${pourcent(m.score_exact.proba)})`) : ""}
    <p class="note">Dernier calcul : ${esc(dateCalc(m.calcule_le))}. Un score exact reste toujours peu probable.</p>
  </section>`).join("");
}

function rendreTickets(d) {
  const intro = `<p class="note" style="margin:12px 16px">Tickets composés automatiquement avec les meilleures
    sélections du moteur (un seul pari par match, probabilité d'au moins 70 % et confiance Moyenne ou Élevée).
    Un ticket n'est jamais rempli artificiellement.</p>`;
  return intro + d.tickets.map(t => t.disponible
    ? `<section class="carte"><h3>🎟️ Ticket de ${t.taille} matchs</h3>
      ${t.selections.map(s => `<div class="ticket-sel"><b>${esc(s.dom)} vs ${esc(s.ext)}</b><br>
        ${esc(s.libelle)} • <span class="pr-proba">${pourcent(s.proba)}</span> ${confBadge(s.confiance)}<br>
        <span class="note">${esc(quand(s.utc))} • calculé le ${esc(dateCalc(s.calcule_le))}</span></div>`).join("")}
      <div class="gros">${pourcent(t.proba_combinee)}</div>
      <p class="note">Probabilité combinée estimée, en supposant les matchs indépendants. Si un seul pari
        échoue, le ticket est perdu : une probabilité n'est jamais une certitude.</p></section>`
    : `<section class="carte"><h3>🎟️ Ticket de ${t.taille} matchs</h3>
      <p class="note">${esc(t.raison)}</p></section>`).join("");
}

function tauxHtml(x) {
  if (x.taux == null) return "—";
  const ecart = x.proba_moyenne != null ? x.taux - x.proba_moyenne : 0;
  return `<span class="${ecart >= -5 ? "oui" : "non"}">${pourcent(x.taux)}</span>`;
}

function rendrePerf(p, champ) {
  const t = p.total;
  const options = ['<option value="">Tous les championnats</option>'].concat(
    p.par_championnat.map(c => `<option value="${esc(c.nom)}" ${c.nom === champ ? "selected" : ""}>${esc(c.nom)}</option>`)).join("");
  let h = `<div class="filtres"><select style="grid-column:1/3" onchange="chargerPerfSel(this.value)">${options}</select></div>`;
  if (!t.n) {
    return h + `<p class="vide">Aucun pronostic évalué pour le moment.<br><small>Chaque pronostic est enregistré avant
      le match, puis comparé au résultat réel. Les chiffres apparaissent après les premiers matchs terminés.
      ${p.en_attente ? p.en_attente + " pronostic(s) recommandé(s) en attente de résultat." : ""}</small></p>`;
  }
  h += `<div class="stats">
    <div class="stat"><b>${t.n}</b>Pronostics évalués</div>
    <div class="stat"><b>${t.gagnes}</b>Réussis</div>
    <div class="stat"><b>${pourcent(t.taux)}</b>Taux de réussite</div>
    <div class="stat"><b>${pourcent(t.proba_moyenne)}</b>Probabilité moyenne annoncée</div></div>
    <p class="note" style="margin:0 16px">Si le taux de réussite reste proche de la probabilité annoncée, le moteur est
      bien calibré. En dessous de ${TAILLES_FAIBLES} pronostics, un taux n'est pas fiable.</p>`;
  const tab = (titre, lignes) => `<section class="carte"><h3>${titre}</h3><table class="perf">
    <tr><th></th><th>Évalués</th><th>Réussite</th><th>Annoncé</th></tr>
    ${lignes.map(x => `<tr><td>${esc(x.nom)}${x.n < TAILLES_FAIBLES ? " ⚠️" : ""}</td><td>${x.n}</td>
      <td>${tauxHtml(x)}</td><td>${pourcent(x.proba_moyenne)}</td></tr>`).join("")}</table>
    <p class="note">⚠️ = échantillon faible (moins de ${TAILLES_FAIBLES} pronostics).</p></section>`;
  h += tab("Par marché" + (champ ? " — " + esc(champ) : ""), p.par_marche);
  h += tab("Par championnat", p.par_championnat);
  h += `<section class="carte"><h3>Derniers pronostics évalués</h3>${p.recents.map(r =>
    `<div class="ticket-sel"><span class="${r.gagne ? "oui" : "non"}">${r.gagne ? "✅" : "❌"}</span>
      <b>${esc(r.match)}</b><br>${esc(r.libelle)} • annoncé ${pourcent(r.proba)}<br>
      <span class="note">${esc(r.resultat || "")}</span></div>`).join("")}</section>`;
  return h;
}

async function chargerPerf(z, champ) {
  try {
    const r = await fetch(API_URL + "/pronostics/performance" + (champ ? "?championnat=" + encodeURIComponent(champ) : ""));
    const p = await r.json();
    z.innerHTML = rendrePerf(p, champ);
  } catch (e) {
    z.innerHTML = '<p class="vide">Performances indisponibles pour le moment.</p>';
  }
}
function chargerPerfSel(v) { chargerPerf(document.getElementById("zone-pronos"), v); }

async function chargerOnglet() {
  const z = document.getElementById("zone-pronos");
  if (!z) return;
  if (!dispo()) {
    z.innerHTML = '<p class="vide">Disponible avec les données réelles (serveur connecté).</p>';
    return;
  }
  const s = pageSous() || "selections";
  if (s === "performances") return chargerPerf(z, "");
  try {
    const r = await fetch(API_URL + "/pronostics");
    const d = await r.json();
    if (pageHash() !== "pronostics" || (pageSous() || "selections") !== s) return;
    z.innerHTML = s === "tickets" ? rendreTickets(d) : rendreSelections(d);
    if (d.calcul_en_cours) setTimeout(() => {
      if (pageHash() === "pronostics" && (pageSous() || "selections") === s) chargerOnglet();
    }, 20000);
  } catch (e) {
    z.innerHTML = '<p class="vide">Pronostics indisponibles pour le moment.</p>';
  }
}

async function chargerTeaser() {
  const z = document.getElementById("zone-pronos-accueil");
  if (!z || !dispo()) return;
  try {
    const r = await fetch(API_URL + "/pronostics");
    const d = await r.json();
    if (!document.getElementById("zone-pronos-accueil")) return;
    const lignes = (d.top || []).map(x => `<a class="compact" href="#/pronostics">
      <span>${esc(x.dom)} vs ${esc(x.ext)}</span><b>${esc(x.libelle)} ${pourcent(x.proba)}</b></a>`).join("");
    z.innerHTML = `<div class="section"><h3 class="or-texte">🎯 PRONOSTICS MD ZEZAYE</h3>
      <a href="#/pronostics">Voir tout →</a></div>
      <section class="carte">${lignes || `<p class="vide">${d.calcul_en_cours
        ? "⏳ Calcul en cours…" : "Aucune sélection fiable pour le moment."}</p>`}
      <p class="note">Calculés par MD ZEZAYE. Probabilités estimées, aucune certitude.</p></section>`;
  } catch (e) {}
}

// ---------- Branchement sur l'application ----------
RAPIDE.unshift(["🎯", "Pronostics", "#/pronostics"]);

const pageAccueilAvantPr = pageAccueil;
pageAccueil = function () {
  if (pageHash() === "pronostics") return pagePronostics();
  return pageAccueilAvantPr().replace('<div class="rapide">',
    '<div id="zone-pronos-accueil"></div><div class="rapide">');
};

function apresAffichagePr() {
  const page = pageHash();
  if (page === "pronostics") {
    const r = document.getElementById("retour");
    if (r) r.hidden = false;
    chargerOnglet();
  } else if (!page) {
    chargerTeaser();
  }
}
const afficherAvantPr = afficher;
afficher = function () { afficherAvantPr(); apresAffichagePr(); };
window.removeEventListener("hashchange", afficherAvantPr);
window.addEventListener("hashchange", afficher);
