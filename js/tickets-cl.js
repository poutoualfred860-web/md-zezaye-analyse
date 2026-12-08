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
