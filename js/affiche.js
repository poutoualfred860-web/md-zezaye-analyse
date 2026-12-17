// AFFICHES DE TICKETS : image à télécharger et à publier (ajouté après tickets-cl.js)
document.head.insertAdjacentHTML("beforeend", `<style>
.aff-btn{display:block;width:100%;margin-top:10px;border:0;border-radius:12px;padding:13px;text-align:center;
  text-decoration:none;font-weight:800;font-size:.95rem;color:#000;background:linear-gradient(180deg,var(--or-clair),var(--or))}
.aff-btn.sec{background:#1c1c1c;color:var(--or-clair);border:1px solid var(--or-fonce)}
</style>`);

const AFF_L = 1080;
let AFF_TICKETS = {};
let AFF_FICHIERS = {};

// ---------- Outils de dessin ----------
function affChargerImage(url) {
  return new Promise(res => {
    if (!url) return res(null);
    const img = new Image();
    img.crossOrigin = "anonymous";
    const t = setTimeout(() => res(null), 8000);
    img.onload = () => { clearTimeout(t); res(img); };
    img.onerror = () => { clearTimeout(t); res(null); };
    img.src = url;
  });
}
function affRect(x, X, Y, w, h, r) {
  x.beginPath();
  x.moveTo(X + r, Y);
  x.arcTo(X + w, Y, X + w, Y + h, r);
  x.arcTo(X + w, Y + h, X, Y + h, r);
  x.arcTo(X, Y + h, X, Y, r);
  x.arcTo(X, Y, X + w, Y, r);
  x.closePath();
}
function affTexte(x, txt, X, Y, maxW, taille, couleur, align, poids) {
  let t = taille;
  const police = s => `${poids || "bold"} ${s}px system-ui, -apple-system, Roboto, Arial, sans-serif`;
  x.font = police(t);
  while (x.measureText(txt).width > maxW && t > 14) { t -= 1; x.font = police(t); }
  x.fillStyle = couleur;
  x.textAlign = align || "left";
  x.textBaseline = "alphabetic";
  x.fillText(txt, X, Y);
}
function affLogo(x, img, nom, cx, cy, taille) {
  if (img && img.width) {
    const r = Math.min(taille / img.width, taille / img.height);
    x.drawImage(img, cx - img.width * r / 2, cy - img.height * r / 2, img.width * r, img.height * r);
    return;
  }
  x.beginPath();
  x.arc(cx, cy, taille / 2, 0, Math.PI * 2);
  x.fillStyle = "#000";
  x.fill();
  x.lineWidth = 3;
  x.strokeStyle = "#d4a017";
  x.stroke();
  const ini = String(nom).split(" ").map(m => m[0]).join("").slice(0, 2).toUpperCase();
  affTexte(x, ini, cx, cy + 9, taille - 10, 26, "#ffd54a", "center");
}
function affNomEquipe(x, nom, X, cy, maxW, align) {
  const police = s => `bold ${s}px system-ui, -apple-system, Roboto, Arial, sans-serif`;
  x.font = police(32);
  if (x.measureText(nom).width <= maxW) { affTexte(x, nom, X, cy + 10, maxW, 32, "#ffffff", align); return; }
  const mots = nom.split(" ");
  if (mots.length < 2) { affTexte(x, nom, X, cy + 10, maxW, 32, "#ffffff", align); return; }
  let meilleur = 1, ecart = Infinity;
  for (let i = 1; i < mots.length; i++) {
    const a = x.measureText(mots.slice(0, i).join(" ")).width, b = x.measureText(mots.slice(i).join(" ")).width;
    if (Math.max(a, b) < ecart) { ecart = Math.max(a, b); meilleur = i; }
  }
  affTexte(x, mots.slice(0, meilleur).join(" "), X, cy - 4, maxW, 28, "#ffffff", align);
  affTexte(x, mots.slice(meilleur).join(" "), X, cy + 28, maxW, 28, "#ffffff", align);
}
const AFF_COULEUR = {"Élevé": "#22c55e", "Moyen": "#f59e0b", "Faible": "#ef4444"};
function affDate(iso) {
  const d = new Date(iso);
  const j = d.toLocaleDateString("fr-FR", Object.assign({day: "2-digit", month: "2-digit", year: "numeric"}, optTz()));
  const h = d.toLocaleTimeString("fr-FR", Object.assign({hour: "2-digit", minute: "2-digit"}, optTz()));
  return `${j.replace(/\//g, ".")} (${h})`;
}
function affUrlLogo(url) {
  return url && typeof API_URL === "string" && API_URL ? `${API_URL}/logo?u=${encodeURIComponent(url)}` : null;
}

// ---------- L'affiche ----------
async function affDessiner(t, soustitre) {
  const legs = t.selections;
  const infos = legs.map(s => MATCHS_COURANTS.find(m => m.id === s.match_id) || {});
  const logos = await Promise.all(infos.map(async (m, i) => [
    await affChargerImage(affUrlLogo(m.dom_logo)), await affChargerImage(affUrlLogo(m.ext_logo))]));
  const fondLogo = await affChargerImage("assets/logo.png");

  const HT = 330, HL = 286, HB = 330;
  const H = HT + legs.length * HL + HB;
  const c = document.createElement("canvas");
  c.width = AFF_L;
  c.height = H;
  const x = c.getContext("2d");

  // Fond noir et halo doré
  const g = x.createLinearGradient(0, 0, 0, H);
  g.addColorStop(0, "#1b1505");
  g.addColorStop(0.3, "#060606");
  g.addColorStop(1, "#0d0a03");
  x.fillStyle = g;
  x.fillRect(0, 0, AFF_L, H);
  const halo = x.createRadialGradient(AFF_L / 2, 120, 20, AFF_L / 2, 120, 420);
  halo.addColorStop(0, "rgba(255,200,40,0.28)");
  halo.addColorStop(1, "rgba(255,200,40,0)");
  x.fillStyle = halo;
  x.fillRect(0, 0, AFF_L, 520);

  // En-tête
  if (fondLogo) {
    const h = 200, w = fondLogo.width * h / fondLogo.height;
    x.drawImage(fondLogo, (AFF_L - w) / 2, 24, w, h);
  } else {
    affTexte(x, "MD ZEZAYE", AFF_L / 2, 120, 700, 90, "#ffd54a", "center");
  }
  affTexte(x, `TICKET DE ${t.taille} MATCHS`, AFF_L / 2, 270, 960, 62, "#ffd54a", "center");
  affTexte(x, soustitre, AFF_L / 2, 312, 960, 28, "#b9a76a", "center", "normal");

  // Sélections
  legs.forEach((s, i) => {
    const m = infos[i], Y = HT + i * HL, X = 40, W = AFF_L - 80, h = 266;
    affRect(x, X, Y, W, h, 26);
    x.fillStyle = "#14110a";
    x.fill();
    x.lineWidth = 3;
    x.strokeStyle = "#8a6a0a";
    x.stroke();

    affTexte(x, `${m.pays || "⚽"} Football · ${m.comp || ""}`, X + 30, Y + 42, W - 60, 26, "#b9a76a", "left", "normal");
    affTexte(x, affDate(s.utc), X + 30, Y + 78, W - 60, 24, "#b9a76a", "left", "normal");

    const cy = Y + 128;
    affNomEquipe(x, s.dom, X + 345, cy, 330, "right");
    affLogo(x, logos[i][0], s.dom, X + 392, cy, 64);
    affTexte(x, "VS", AFF_L / 2, cy + 12, 90, 40, "#ffd54a", "center");
    affLogo(x, logos[i][1], s.ext, X + W - 392, cy, 64);
    affNomEquipe(x, s.ext, X + W - 345, cy, 330, "left");

    x.beginPath();
    x.moveTo(X + 30, Y + 168);
    x.lineTo(X + W - 30, Y + 168);
    x.lineWidth = 1;
    x.strokeStyle = "#3a3118";
    x.stroke();

    affTexte(x, s.libelle, X + 30, Y + 212, W - 330, 34, "#ffffff", "left");
    affTexte(x, pourcent(s.proba), X + W - 30, Y + 214, 260, 50, "#ffd54a", "right");
    affTexte(x, "Pronostic MD ZEZAYE", X + 30, Y + 240, 400, 22, "#8c7d4a", "left", "normal");
    affTexte(x, `Confiance : ${s.confiance}`, X + W - 30, Y + 240, 400, 24, AFF_COULEUR[s.confiance] || "#ef4444", "right");
  });

  // Pied de l'affiche
  const Yb = HT + legs.length * HL + 10;
  affTexte(x, "Probabilité combinée estimée", AFF_L / 2, Yb + 40, 900, 30, "#b9a76a", "center", "normal");
  affTexte(x, pourcent(t.proba_combinee), AFF_L / 2, Yb + 125, 900, 96, "#ffd54a", "center");
  affTexte(x, "Probabilités estimées par le moteur interne de MD ZEZAYE ANALYSE : aucune certitude de résultat.",
    AFF_L / 2, Yb + 180, 980, 22, "#8c7d4a", "center", "normal");
  affTexte(x, "Si un seul pari échoue, le ticket est perdu. 18+ • Joue avec modération.",
    AFF_L / 2, Yb + 212, 980, 22, "#8c7d4a", "center", "normal");
  affTexte(x, `Calculé le ${new Date(legs[0].calcule_le).toLocaleDateString("fr-FR", Object.assign(
    {day: "numeric", month: "long", year: "numeric"}, optTz()))} • MD ZEZAYE ANALYSE`,
    AFF_L / 2, Yb + 262, 980, 26, "#ffd54a", "center");
  return c;
}

async function affCreer(cle) {
  const z = document.getElementById("aff-" + cle);
  const e = AFF_TICKETS[cle];
  if (!z || !e) return;
  z.innerHTML = '<p class="note">⏳ Création de l\'affiche…</p>';
  try {
    const canvas = await affDessiner(e.t, e.soustitre);
    const blob = await new Promise(r => canvas.toBlob(r, "image/png"));
    if (!blob) throw new Error("image impossible à créer");
    const url = URL.createObjectURL(blob);
    const nom = `MD-ZEZAYE-ticket-${e.t.taille}-matchs.png`;
    AFF_FICHIERS[cle] = new File([blob], nom, {type: "image/png"});
    z.innerHTML = `<img src="${url}" alt="Affiche du ticket" style="width:100%;border-radius:12px;margin-top:10px">
      <a class="aff-btn" href="${url}" download="${nom}">⬇️ Télécharger l'image</a>
      ${navigator.share ? `<button class="aff-btn sec" onclick="affPartager('${cle}')">📤 Partager</button>` : ""}
      <p class="note">Si le téléchargement ne démarre pas, appuie longuement sur l'image, puis « Télécharger l'image ».</p>`;
  } catch (err) {
    z.innerHTML = `<p class="note">Impossible de créer l'affiche : ${esc(err.message)}</p>`;
  }
}
async function affPartager(cle) {
  const f = AFF_FICHIERS[cle];
  if (!f) return;
  try {
    if (navigator.canShare && navigator.canShare({files: [f]}))
      await navigator.share({files: [f], title: "Ticket MD ZEZAYE", text: "Pronostics calculés par MD ZEZAYE ANALYSE"});
  } catch (err) {}
}

// ---------- Tickets avec bouton « Créer l'affiche » ----------
function ticketHtml(t, cle, soustitre) {
  if (!t.disponible)
    return `<section class="carte"><h3>🎟️ Ticket de ${t.taille} matchs</h3><p class="note">${esc(t.raison)}</p></section>`;
  AFF_TICKETS[cle] = {t, soustitre};
  return `<section class="carte"><h3>🎟️ Ticket de ${t.taille} matchs</h3>
    ${t.selections.map(s => `<div class="ticket-sel"><b>${esc(s.dom)} vs ${esc(s.ext)}</b><br>
      ${esc(s.libelle)} • <span class="pr-proba">${pourcent(s.proba)}</span> ${confBadge(s.confiance)}<br>
      <span class="note">${esc(quand(s.utc))} • calculé le ${esc(dateCalc(s.calcule_le))}</span></div>`).join("")}
    <div class="gros">${pourcent(t.proba_combinee)}</div>
    <p class="note">Probabilité combinée estimée, en supposant les matchs indépendants. Si un seul pari
      échoue, le ticket est perdu : une probabilité n'est jamais une certitude.</p>
    <button class="aff-btn" onclick="affCreer('${cle}')">🖼️ Créer l'affiche à partager</button>
    <div id="aff-${cle}"></div></section>`;
}

function rendreTickets(d) {
  AFF_TICKETS = {};
  const intro = `<p class="note" style="margin:12px 16px">Tickets composés automatiquement avec les meilleures
    sélections du moteur (un seul pari par match, types de paris variés, probabilité d'au moins 70 % et confiance
    Moyenne ou Élevée). Un ticket n'est jamais rempli artificiellement.</p>`;
  const bloc = (titre, cle, soustitre, tickets) => `<div class="section"><h3 class="or-texte">${titre}</h3></div>` +
    (tickets && tickets.length ? tickets.map(t => ticketHtml(t, cle + t.taille, soustitre)).join("")
      : '<p class="vide">Aucun ticket pour le moment.</p>');
  const infoCl = d.cl_info ? `<div class="info">Ligue des champions : ${esc(d.cl_info)}</div>` : "";
  return intro + bloc("🏆 Ligue des champions", "cl", "UEFA Champions League", d.tickets_cl) + infoCl +
    `<p class="note" style="margin:0 16px">Ligue des champions : peu de matchs par équipe et pas de statistiques
      détaillées, donc une fiabilité plus faible que pour les 5 grands championnats.</p>` +
    bloc("🌍 Tous championnats (Ligue des champions incluse)", "tous", "Tous championnats", d.tickets);
}
