// Tickets : tous championnats + Ligue des champions (ajouté après pronostics.js)
function ticketHtml(t) {
  return t.disponible
    ? `<section class="carte"><h3>🎟️ Ticket de ${t.taille} matchs</h3>
      ${t.selections.map(s => `<div class="ticket-sel"><b>${esc(s.dom)} vs ${esc(s.ext)}</b><br>
        ${esc(s.libelle)} • <span class="pr-proba">${pourcent(s.proba)}</span> ${confBadge(s.confiance)}<br>
        <span class="note">${esc(quand(s.utc))} • calculé le ${esc(dateCalc(s.calcule_le))}</span></div>`).join("")}
      <div class="gros">${pourcent(t.proba_combinee)}</div>
      <p class="note">Probabilité combinée estimée, en supposant les matchs indépendants. Si un seul pari
        échoue, le ticket est perdu : une probabilité n'est jamais une certitude.</p></section>`
    : `<section class="carte"><h3>🎟️ Ticket de ${t.taille} matchs</h3>
      <p class="note">${esc(t.raison)}</p></section>`;
}

function rendreTickets(d) {
  const intro = `<p class="note" style="margin:12px 16px">Tickets composés automatiquement avec les meilleures
    sélections du moteur (un seul pari par match, probabilité d'au moins 70 % et confiance Moyenne ou Élevée).
    Un ticket n'est jamais rempli artificiellement.</p>`;
  const bloc = (titre, tickets) => `<div class="section"><h3 class="or-texte">${titre}</h3></div>` +
    (tickets && tickets.length ? tickets.map(ticketHtml).join("")
      : '<p class="vide">Aucun ticket pour le moment.</p>');
  const infoCl = d.cl_info
    ? `<div class="info">Ligue des champions : ${esc(d.cl_info)}</div>` : "";
  return intro + bloc("🏆 Ligue des champions", d.tickets_cl) + infoCl +
    `<p class="note" style="margin:0 16px">Ligue des champions : peu de matchs par équipe et pas de statistiques
      détaillées, donc une fiabilité plus faible que pour les 5 grands championnats.</p>` +
    bloc("🌍 Tous championnats (Ligue des champions incluse)", d.tickets);
}

// Chargement des pronostics avec nouvelles tentatives (le serveur gratuit peut mettre
// une à deux minutes à répondre juste après un redémarrage) et vraie cause en cas d'échec
chargerOnglet = async function (essai) {
  const z = document.getElementById("zone-pronos");
  if (!z) return;
  if (!dispo()) {
    z.innerHTML = '<p class="vide">Disponible avec les données réelles (serveur connecté).</p>';
    return;
  }
  const s = pageSous() || "selections";
  if (s === "performances") return chargerPerf(z, "");
  essai = typeof essai === "number" ? essai : 0;
  const encore = () => pageHash() === "pronostics" && (pageSous() || "selections") === s;
  let d;
  try {
    const ctrl = new AbortController();
    const t = setTimeout(() => ctrl.abort(), 60000);
    const r = await fetch(API_URL + "/pronostics", {signal: ctrl.signal});
    clearTimeout(t);
    if (!r.ok) throw new Error("le serveur a répondu " + r.status);
    d = await r.json();
  } catch (e) {
    if (!encore()) return;
    if (essai < 6) {
      z.innerHTML = `<p class="vide">⏳ Le serveur démarre… nouvelle tentative (${essai + 1}/6)</p>`;
      setTimeout(() => { if (encore()) chargerOnglet(essai + 1); }, 15000);
    } else {
      z.innerHTML = `<p class="vide">Pronostics indisponibles pour le moment.<br>
        <small>${esc(e.name === "AbortError" ? "le serveur met trop de temps à répondre" : e.message)}</small></p>`;
    }
    return;
  }
  if (!encore()) return;
  try {
    z.innerHTML = s === "tickets" ? rendreTickets(d) : rendreSelections(d);
  } catch (e) {
    z.innerHTML = `<p class="vide">Erreur d'affichage des pronostics.<br><small>${esc(e.message)}</small></p>`;
    return;
  }
  if (d.calcul_en_cours) setTimeout(() => { if (encore()) chargerOnglet(); }, 20000);
};
