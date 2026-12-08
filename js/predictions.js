// Prédictions complètes (ajouté après app.js et live.js)
document.head.insertAdjacentHTML("beforeend", `<style>
details.marche{border-top:1px solid #222}
details.marche>summary{display:flex;align-items:center;gap:8px;padding:10px 0;
  list-style:none;cursor:pointer;font-size:.88rem}
details.marche>summary::-webkit-details-marker{display:none}
.mnom{flex:1}
.conf{font-size:.65rem;font-weight:800;padding:2px 7px;border-radius:10px;color:#000}
.conf-f{background:#ef4444}.conf-m{background:#f59e0b}.conf-e{background:#22c55e}
.mdet{padding:0 0 10px}
.mdet h5{margin:10px 0 4px;font-size:.8rem;color:var(--or-clair)}
.raisons{padding-left:18px;font-size:.8rem;color:var(--gris)}
</style>`);

const CONF = {"Faible": "f", "Moyen": "m", "Élevé": "e"};
const pourcent = p => (p == null ? "—" : (Math.round(p * 10) / 10).toString().replace(".", ",") + "%");

function marcheHtml(k) {
  const pc = k.proba == null ? (k.indisponible ? "<b>—</b>" : "") : `<b>${pourcent(k.proba)}</b>`;
  const conf = k.confiance ? `<span class="conf conf-${CONF[k.confiance]}">${esc(k.confiance)}</span>` : "";
  const liste = (k.liste || []).map(x => ligne(esc(x.label), pourcent(x.proba))).join("");
  const lignes = (k.lignes || []).map(x =>
    ligne("Plus de " + String(x.ligne).replace(".", ","), pourcent(x.proba))).join("");
  const val = k.valeurs ? ligne("Attendu",
    `${f1(k.valeurs.dom)} – ${f1(k.valeurs.ext)} (total ${f1(k.valeurs.total)})`) : "";
  const ul = (titre, arr) => (arr && arr.length)
    ? `<h5>${titre}</h5><ul class="raisons">${arr.map(x => `<li>${esc(x)}</li>`).join("")}</ul>` : "";
  return `<details class="marche"><summary><span class="mnom">${esc(k.nom)}</span>${pc}${conf}</summary>
    <div class="mdet">
      ${k.explication ? `<p class="note">${esc(k.explication)}</p>` : ""}
      ${k.indice != null ? ligne("Indice de fiabilité", k.indice + "/100") : ""}
      ${val}${liste}${lignes}
      ${ul("✅ Éléments favorables", k.favorables)}
      ${ul("⚠️ Éléments défavorables", k.defavorables)}
      ${ul("🚩 Risques", k.risques)}
    </div></details>`;
}

function blocDirectPred(d) {
  return `<section class="carte">
    <h3>📡 Mise à jour en direct</h3>
    <p class="note">Minute ${d.minute} • score ${esc(d.score)}. Probabilités recalculées selon le score et le temps restant.</p>
    ${ligne("Victoire domicile", pourcent(d.p1))}
    ${ligne("Match nul", pourcent(d.pn))}
    ${ligne("Victoire extérieur", pourcent(d.p2))}
    ${ligne("Plus de 1,5 but", pourcent(d.o15))}
    ${ligne("Plus de 2,5 buts", pourcent(d.o25))}
    ${ligne("Plus de 3,5 buts", pourcent(d.o35))}
    ${ligne("Les 2 équipes marquent", pourcent(d.btts))}
  </section>`;
}

function methodesHtml(p) {
  let s = p.methodes.map(x => ligne(esc(x.nom),
    `${pourcent(x.p1)} • ${pourcent(x.pn)} • ${pourcent(x.p2)}`)).join("");
  s += `<p class="note">Ordre : victoire domicile • nul • victoire extérieur.</p>`;
  const q = p.qualite || {};
  if (q.ml) s += `<p class="note">Apprentissage automatique : ${q.ml.precision}% de bons résultats sur ${q.ml.n_test}
    matchs récents (perte ${q.ml.logloss}, contre ${q.ml.logloss_base} pour un modèle sans information).</p>`;
  s += `<p class="note">Historique utilisé : ${q.matchs_historique} matchs.</p>`;
  return s;
}

function rendrePredictions(m, p) {
  if (!p.disponible)
    return `<div class="info" style="margin:12px 16px">${esc(p.raison || "Prédictions indisponibles.")}</div>`;
  let h = `<section class="carte"><h3>🎯 Prédictions complètes</h3>
    ${ligne("Buts attendus", `${f1(p.buts_attendus[0])} – ${f1(p.buts_attendus[1])}`)}
    <p class="note">Fusion de plusieurs méthodes. Ces pourcentages sont des estimations, jamais des certitudes.
    Touche un marché pour voir l'explication.</p></section>`;
  if (p.direct) h += blocDirectPred(p.direct);
  p.groupes.forEach(g => { h += bloc(g.titre, g.marches.map(marcheHtml).join(""), g.ouvert); });
  h += bloc("Méthodes utilisées", methodesHtml(p), false);
  h += `<section class="carte"><ul class="raisons">${p.avertissements.map(x => `<li>${esc(x)}</li>`).join("")}</ul></section>`;
  return h;
}

async function chargerPredictions(id) {
  const m = MATCHS_COURANTS.find(x => x.id === id);
  const z = document.getElementById("zone-pred");
  if (!m || !z || m.demo !== false || typeof API_URL !== "string" || !API_URL) return;
  z.innerHTML = `<p class="vide">⏳ Calcul des prédictions… (jusqu'à 1 minute la première fois)</p>`;
  try {
    const ctrl = new AbortController();
    const t = setTimeout(() => ctrl.abort(), 150000);
    const r = await fetch(API_URL + "/matchs/" + id + "/predictions", {signal: ctrl.signal});
    clearTimeout(t);
    const p = await r.json();
    if (location.hash !== "#/match/" + id) return;
    z.innerHTML = rendrePredictions(m, p);
  } catch (e) {
    z.innerHTML = `<p class="note" style="margin:0 16px">Prédictions complètes indisponibles pour le moment.</p>`;
  }
}

function apresAffichagePred() {
  const [, page, param] = (location.hash || "#/").split("/");
  if (page !== "match") return;
  const ancre = document.getElementById("analyse-zone");
  if (ancre && !document.getElementById("zone-pred")) {
    ancre.insertAdjacentHTML("beforebegin", '<div id="zone-pred"></div>');
    chargerPredictions(Number(param));
  }
}

const afficherAvantPred = afficher;
afficher = function () { afficherAvantPred(); apresAffichagePred(); };
window.removeEventListener("hashchange", afficherAvantPred);
window.addEventListener("hashchange", afficher);
