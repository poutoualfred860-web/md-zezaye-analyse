"""PRONOSTICS MD ZEZAYE : calcul interne, tickets automatiques et suivi des performances.
Aucun pronostic n'est importé d'un site extérieur : tout est calculé par le moteur
interne (predictions.py) à partir de données sportives (résultats, buts, tirs, corners,
cartons). Chaque pronostic est enregistré avant le coup d'envoi puis comparé au résultat."""
import re
import threading
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import ForeignKey, JSON, String, UniqueConstraint, func, select
from sqlalchemy.orm import Mapped, joinedload, mapped_column

import models
from analyse import appeler
from database import Base, SessionLocal
from predictions import ErreurPred, fr, predire
from predictions_cl import predire_cl
from stats_equipes import ErreurStats, FICHIERS, stats_match
from stats_finales import stats_finales

SEUIL_RECO = 60.0        # un marché devient un pronostic recommandé à partir de 60 %
SEUIL_TICKET = 70.0      # sélection éligible à un ticket
FENETRE_HEURES = 72      # on calcule les matchs des 72 prochaines heures
VALIDITE_HEURES = 6      # un calcul reste valable 6 heures avant d'être recalculé

FAMILLES = {
    "1": "Victoire domicile", "N": "Match nul", "2": "Victoire extérieur",
    "1X": "Double chance 1X", "X2": "Double chance X2", "12": "Double chance 12",
    "O1": "Plus de 1,5 buts", "O2": "Plus de 2,5 buts", "O3": "Plus de 3,5 buts",
    "U1": "Moins de 1,5 but", "U2": "Moins de 2,5 buts", "U3": "Moins de 3,5 buts",
    "BTTS": "Les deux équipes marquent : oui", "NBTTS": "Les deux équipes marquent : non",
    "ED": "Équipe à domicile marque", "EE": "Équipe à l'extérieur marque",
    "SE": "Score exact probable",
    "MT0": "Mi-temps : victoire domicile", "MT1": "Mi-temps : nul",
    "MT2": "Mi-temps : victoire extérieur",
}
NOMS_STAT = {"tirs": "Tirs totaux", "cadres": "Tirs cadrés totaux", "fautes": "Fautes totales"}
LIBELLE_CSV = {"tirs": "Tirs", "cadres": "Tirs cadrés", "fautes": "Fautes",
               "COR": "Corners", "JAU": "Cartons jaunes"}
FAMILLES_TICKET = {"resultat", "buts", "btts"}
IDX_METHODES = {"1": [0], "N": [1], "2": [2], "1X": [0, 1], "X2": [1, 2], "12": [0, 2]}


class Pronostic(Base):
    __tablename__ = "pronostics"
    __table_args__ = (UniqueConstraint("match_id", "marche", name="uq_pronostic_match_marche"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"), index=True)
    marche: Mapped[str] = mapped_column(String(30))
    famille: Mapped[str] = mapped_column(String(80))
    libelle: Mapped[str] = mapped_column(String(160))
    championnat: Mapped[str] = mapped_column(String(100))
    proba: Mapped[float]
    confiance: Mapped[str] = mapped_column(String(10))
    indice: Mapped[int]
    recommande: Mapped[bool]
    details: Mapped[dict] = mapped_column(JSON)
    calcule_le: Mapped[datetime]
    debut: Mapped[datetime]
    statut: Mapped[str] = mapped_column(String(12), default="EN_ATTENTE")
    resultat: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    resolu_le: Mapped[Optional[datetime]] = mapped_column(nullable=True)


# ---------- Outils ----------
def _maintenant():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _utc(s):
    try:
        return (datetime.fromisoformat(s.replace("Z", "+00:00"))
                .astimezone(timezone.utc).replace(tzinfo=None))
    except (AttributeError, ValueError):
        return None


def _iso(d):
    return d.isoformat() + "Z" if d else None


def fam_excl(marche):
    """Famille exclusive : on ne retient qu'un pronostic par famille et par match."""
    if marche in ("1", "N", "2", "1X", "X2", "12"):
        return "resultat"
    if re.fullmatch(r"[OU]\d", marche):
        return "buts"
    if marche in ("BTTS", "NBTTS"):
        return "btts"
    if marche in ("ED", "EE"):
        return "equipe"
    if marche.startswith("MT"):
        return "mt"
    return re.split(r"[+-]", marche)[0]


def score_pick(p):
    return (p.proba / 100) * (0.6 + 0.4 * p.indice / 100)


def _ligne_methodes(mid, methodes):
    idx = IDX_METHODES.get(mid)
    if not idx or not methodes:
        return None
    morceaux = []
    for m in methodes:
        if m["nom"] == "Fusion finale":
            continue
        v = [m["p1"], m["pn"], m["p2"]]
        morceaux.append(f"{m['nom']} {sum(v[i] for i in idx):.0f} %")
    return "Selon chaque méthode : " + " • ".join(morceaux) if morceaux else None


# ---------- 1. Création des pronostics à partir du moteur interne ----------
def picks_depuis_moteur(p, nd, ne, stats=None):
    """Transforme la sortie du moteur de prédiction (et des moyennes de corners/cartons)
    en liste de pronostics. Ne contient que des calculs internes."""
    picks = []
    ba = p.get("buts_attendus") or [0, 0]
    methodes = p.get("methodes", [])

    def ajouter(marche, famille, libelle, proba, confiance, indice, details):
        picks.append({"marche": marche, "famille": famille, "libelle": libelle,
                      "proba": float(proba), "confiance": confiance, "indice": int(indice),
                      "recommande": marche != "SE" and float(proba) >= SEUIL_RECO,
                      "details": details})

    for g in p.get("groupes", []):
        for k in g["marches"]:
            mid = k.get("id")
            if k.get("indisponible") or k.get("proba") is None:
                continue
            if mid in NOMS_STAT:                       # tirs, tirs cadrés, fautes
                tot = k["valeurs"]["total"]
                for lg in k.get("lignes", []):
                    for plus in (True, False):
                        l, po = lg["ligne"], lg["proba"]
                        proba = po if plus else round(100 - po, 1)
                        favorable = (tot > l) if plus else (tot < l)
                        txt = (f"Total attendu : {fr(tot, 1)} (domicile {fr(k['valeurs']['dom'], 1)}, "
                               f"extérieur {fr(k['valeurs']['ext'], 1)}) pour une ligne de {fr(l, 1)}")
                        sens = "plus de" if plus else "moins de"
                        ajouter(f"{mid}{'+' if plus else '-'}{l}", f"{NOMS_STAT[mid]} : {sens}",
                                f"{NOMS_STAT[mid]} : {sens} {fr(l, 1)}", proba,
                                "Moyen" if k["confiance"] == "Élevé" else k["confiance"],
                                min(k["indice"], 65),
                                {"explication": k["explication"],
                                 "favorables": [txt] if favorable else [],
                                 "defavorables": [] if favorable else [txt],
                                 "risques": k["risques"], "stats": [txt]})
                continue
            if mid not in FAMILLES:
                continue
            libelle = k["nom"]
            if mid == "1X":
                libelle = f"Double chance 1X : {nd} ou nul"
            elif mid == "X2":
                libelle = f"Double chance X2 : nul ou {ne}"
            elif mid == "12":
                libelle = f"Double chance 12 : {nd} ou {ne}"
            elif mid == "ED":
                libelle = f"{nd} marque au moins un but"
            elif mid == "EE":
                libelle = f"{ne} marque au moins un but"
            stats_j = [f"Buts attendus : {nd} {fr(ba[0])} – {ne} {fr(ba[1])}"]
            lm = _ligne_methodes(mid, methodes)
            if lm:
                stats_j.append(lm)
            det = {"explication": k.get("explication", ""), "favorables": k.get("favorables", []),
                   "defavorables": k.get("defavorables", []), "risques": k.get("risques", []),
                   "stats": stats_j}
            if mid == "SE":
                mt = re.search(r"(\d+)-(\d+)", k["nom"])
                if mt:
                    det["score"] = [int(mt.group(1)), int(mt.group(2))]
            ajouter(mid, FAMILLES[mid], libelle, k["proba"], k["confiance"], k["indice"], det)

    if stats and stats.get("disponible"):                 # corners et cartons jaunes
        att = stats["attendu"]
        n = min(stats["dom"]["saison"]["n"], stats["ext"]["saison"]["n"])
        conf, ind = ("Moyen" if n >= 12 else "Faible"), min(65, n * 3)
        for cle, nom, key in (("COR", "Corners", "corners"), ("JAU", "Cartons jaunes", "jaunes")):
            b = att[key]
            txt = (f"{nom} attendus : {fr(b['dom'], 1)} + {fr(b['ext'], 1)} = {fr(b['total'], 1)} "
                   f"(moyennes de la saison, {n} matchs)")
            for l, po in b["plus"].items():
                lf = float(l)
                for plus in (True, False):
                    proba = float(po) if plus else round(100 - float(po), 1)
                    favorable = (b["total"] > lf) if plus else (b["total"] < lf)
                    sens = "plus de" if plus else "moins de"
                    ajouter(f"{cle}{'+' if plus else '-'}{l}", f"{nom} : {sens}",
                            f"{nom} : {sens} {fr(lf, 1)}", proba, conf, ind,
                            {"explication": "Moyennes pondérées de ce que chaque équipe produit et concède, "
                                            "puis loi de Poisson sur le total du match.",
                             "favorables": [txt] if favorable else [],
                             "defavorables": [] if favorable else [txt],
                             "risques": ["Cette statistique varie beaucoup d'un match à l'autre.",
                                         "L'arbitre, le scénario du match et les cartons peuvent tout changer."],
                             "stats": [txt]})
    return picks


# ---------- 2. Sélection des meilleurs marchés et tickets ----------
def choisir_selections(picks, n=3):
    vues, out = set(), []
    for p in sorted([x for x in picks if x.recommande], key=score_pick, reverse=True):
        f = fam_excl(p.marche)
        if f in vues:
            continue
        vues.add(f)
        out.append(p)
        if len(out) == n:
            break
    return out


def construire_tickets(par_match):
    """Un seul pari par match, uniquement des sélections fiables. Jamais de ticket
    rempli artificiellement."""
    cands = []
    for mid, picks in par_match.items():
        elig = [p for p in picks if p.recommande and p.confiance in ("Moyen", "Élevé")
                and p.proba >= SEUIL_TICKET and fam_excl(p.marche) in FAMILLES_TICKET]
        if elig:
            cands.append((max(elig, key=score_pick), mid))
    cands.sort(key=lambda t: score_pick(t[0]), reverse=True)
    res = []
    for n in (3, 4, 5):
        if len(cands) >= n:
            sel = cands[:n]
            prod = 1.0
            for p, _ in sel:
                prod *= p.proba / 100
            res.append({"taille": n, "disponible": True, "sel": sel,
                        "proba_combinee": round(prod * 100, 1)})
        else:
            res.append({"taille": n, "disponible": False,
                        "raison": (f"Données insuffisantes : {len(cands)} sélection(s) fiable(s) sur {n} "
                                   f"nécessaires (probabilité d'au moins {SEUIL_TICKET:.0f} % et confiance "
                                   f"Moyenne ou Élevée). Aucun ticket n'est rempli artificiellement.")})
    return res


# ---------- 3. Comparaison avec le résultat réel ----------
def evaluer(marche, gd, ge, ht, stats, score_pronostique=None):
    """Retourne (gagné ?, texte du résultat) ou (None, raison) si impossible à évaluer."""
    if re.fullmatch(r"(tirs|cadres|fautes|COR|JAU)[+-][\d.]+", marche):
        cle, signe, ligne = re.match(r"(tirs|cadres|fautes|COR|JAU)([+-])([\d.]+)", marche).groups()
        if not stats or LIBELLE_CSV[cle] not in stats:
            return None, "stats"
        tot = sum(stats[LIBELLE_CSV[cle]])
        return ((tot > float(ligne)) if signe == "+" else (tot < float(ligne))), f"{LIBELLE_CSV[cle]} : {tot}"
    if gd is None or ge is None:
        return None, "score"
    texte = f"Score {gd}-{ge}" + (f" • mi-temps {ht[0]}-{ht[1]}" if ht else "")
    tot = gd + ge
    m = re.fullmatch(r"([OU])(\d)", marche)
    if m:
        k = int(m.group(2))
        return ((tot > k) if m.group(1) == "O" else (tot <= k)), texte
    simples = {"1": gd > ge, "N": gd == ge, "2": gd < ge, "1X": gd >= ge, "X2": gd <= ge,
               "12": gd != ge, "BTTS": gd > 0 and ge > 0, "NBTTS": not (gd > 0 and ge > 0),
               "ED": gd > 0, "EE": ge > 0}
    if marche in simples:
        return simples[marche], texte
    if marche == "SE":
        return (score_pronostique is not None and [gd, ge] == list(score_pronostique)), texte
    if marche in ("MT0", "MT1", "MT2"):
        if not ht:
            return None, "mi-temps"
        v = {"MT0": ht[0] > ht[1], "MT1": ht[0] == ht[1], "MT2": ht[0] < ht[1]}[marche]
        return v, texte
    return None, "marché inconnu"


def agreger(items):
    n = len(items)
    g = sum(1 for x in items if x.statut == "GAGNE")
    return {"n": n, "gagnes": g,
            "taux": round(100 * g / n, 1) if n else None,
            "proba_moyenne": round(sum(x.proba for x in items) / n, 1) if n else None}


def agreger_performance(rows, championnat=None):
    """rows : pronostics évalués (GAGNE ou PERDU)."""
    filtre = [r for r in rows if not championnat or r.championnat == championnat]
    par_marche, par_champ = defaultdict(list), defaultdict(list)
    for r in filtre:
        par_marche[r.famille].append(r)
    for r in rows:
        par_champ[r.championnat].append(r)
    return {"total": agreger(filtre),
            "par_marche": sorted(({"nom": k, **agreger(v)} for k, v in par_marche.items()),
                                 key=lambda x: -x["n"]),
            "par_championnat": sorted(({"nom": k, **agreger(v)} for k, v in par_champ.items()),
                                      key=lambda x: -x["n"])}


def _donnees_reglementaires(m, besoin_mt):
    """(score à 90 min, mi-temps) d'un match terminé. None si la source est injoignable."""
    brut = None
    if m.detail or besoin_mt:
        try:
            brut = appeler(f"/matches/{m.id_externe}", ttl=86400)
        except Exception:
            return None
    gd = ge = None
    if m.detail:                                   # prolongations / tirs au but
        reg = ((brut or {}).get("score") or {}).get("regularTime") or {}
        if reg.get("home") is not None and reg.get("away") is not None:
            gd, ge = reg["home"], reg["away"]
    else:
        gd, ge = m.score_dom, m.score_ext
    ht = None
    mt = ((brut or {}).get("score") or {}).get("halfTime") or {}
    if mt.get("home") is not None and mt.get("away") is not None:
        ht = (mt["home"], mt["away"])
    return gd, ge, ht


def resoudre(db):
    maintenant = _maintenant()
    attente = db.scalars(select(Pronostic).where(
        Pronostic.statut == "EN_ATTENTE", Pronostic.debut <= maintenant)).all()
    par_match = defaultdict(list)
    for p in attente:
        par_match[p.match_id].append(p)
    for mid, picks in par_match.items():
        m = db.get(models.Match, mid)
        if not m:
            continue
        age = maintenant - picks[0].debut

        def clore(p, statut, texte):
            p.statut, p.resultat, p.resolu_le = statut, texte, maintenant

        if m.statut in ("REPORTE", "SUSPENDU", "ANNULE"):
            for p in picks:
                clore(p, "NON_EVALUE", "Match reporté, suspendu ou annulé")
            continue
        if m.statut != "TERMINE":
            if age > timedelta(days=10):
                for p in picks:
                    clore(p, "NON_EVALUE", "Résultat non enregistré")
            continue
        besoin_mt = any(p.marche.startswith("MT") for p in picks)
        donnees = _donnees_reglementaires(m, besoin_mt)
        if donnees is None:
            continue                                # source injoignable : on réessaiera
        gd, ge, ht = donnees
        stats = None
        if any(re.search(r"[+-]", p.marche) for p in picks):
            try:
                stats = {l["label"]: (l["dom"], l["ext"]) for l in stats_finales(m)["lignes"]}
            except (ErreurStats, Exception):
                stats = None
        for p in picks:
            sc = (p.details or {}).get("score")
            ok, txt = evaluer(p.marche, gd, ge, ht, stats, sc)
            if ok is None:
                if txt == "stats":
                    if age > timedelta(days=21):
                        clore(p, "NON_EVALUE", "Statistiques finales non publiées")
                else:
                    clore(p, "NON_EVALUE", "Donnée du résultat non fournie (prolongations ou mi-temps)")
                continue
            clore(p, "GAGNE" if ok else "PERDU", txt)
    db.commit()


# ---------- 4. Génération (en arrière-plan) ----------
_etat = {"en_cours": False, "dernier": None, "ignores": 0, "erreur": None, "cl": None}
_verrou = threading.Lock()


def generer(db):
    maintenant = _maintenant()
    matchs = db.scalars(select(models.Match).options(
        joinedload(models.Match.competition), joinedload(models.Match.domicile),
        joinedload(models.Match.exterieur)).where(
        models.Match.statut == "A_VENIR", models.Match.debut_utc.isnot(None))).unique().all()
    ignores = 0
    _etat["cl"] = None
    for m in matchs:
        debut = _utc(m.debut_utc)
        if not debut or not (maintenant < debut <= maintenant + timedelta(hours=FENETRE_HEURES)):
            continue
        code = m.competition.id_externe
        if code not in FICHIERS and code != "CL":
            continue
        existants = {p.marche: p for p in db.scalars(
            select(Pronostic).where(Pronostic.match_id == m.id)).all()}
        if existants and all(p.calcule_le > maintenant - timedelta(hours=VALIDITE_HEURES)
                             for p in existants.values()):
            continue
        try:
            moteur = predire_cl(m) if code == "CL" else predire(m)
            if not moteur.get("disponible"):
                ignores += 1
                continue
            try:
                st = stats_match(m)
            except Exception:
                st = None
            picks = picks_depuis_moteur(moteur, m.domicile.nom, m.exterieur.nom, st)
        except ErreurPred as e:
            ignores += 1
            if code == "CL":
                _etat["cl"] = str(e)
            continue
        except Exception as e:
            print("Pronostics : calcul impossible pour", m.id, e)
            ignores += 1
            continue
        if _maintenant() >= debut:                  # le match a commencé : on n'enregistre plus
            continue
        for d in picks:
            row = existants.get(d["marche"])
            if row is None:
                row = Pronostic(match_id=m.id, marche=d["marche"], statut="EN_ATTENTE")
                db.add(row)
            row.famille, row.libelle = d["famille"], d["libelle"]
            row.championnat = m.competition.nom
            row.proba, row.confiance, row.indice = d["proba"], d["confiance"], d["indice"]
            row.recommande, row.details = d["recommande"], d["details"]
            row.calcule_le, row.debut = _maintenant(), debut
        db.commit()
    _etat["ignores"] = ignores


def _cycle():
    try:
        with SessionLocal() as db:
            resoudre(db)
            generer(db)
        _etat["erreur"] = None
    except Exception as e:
        _etat["erreur"] = str(e)[:200]
        print("Pronostics : erreur du cycle :", e)
    finally:
        _etat["dernier"] = time.time()
        _etat["en_cours"] = False


def declencher(force=False):
    with _verrou:
        if _etat["en_cours"]:
            return False
        if _etat["dernier"]:
            delai = 600 if force else 7200
            if time.time() - _etat["dernier"] < delai:
                return False
        _etat["en_cours"] = True
    threading.Thread(target=_cycle, daemon=True).start()
    return True


# ---------- 5. Lecture pour l'application ----------
def _pick_json(p, m):
    d = p.details or {}
    return {"id": p.id, "match_id": p.match_id, "marche": p.marche, "famille": p.famille,
            "libelle": p.libelle, "proba": round(p.proba, 1), "confiance": p.confiance,
            "indice": p.indice, "explication": d.get("explication", ""),
            "stats": d.get("stats", []), "favorables": d.get("favorables", []),
            "defavorables": d.get("defavorables", []), "risques": d.get("risques", []),
            "calcule_le": _iso(p.calcule_le), "utc": _iso(p.debut),
            "dom": m.domicile.nom, "ext": m.exterieur.nom}


def _tickets_json(db, tickets):
    sortie = []
    for t in tickets:
        if t["disponible"]:
            sels = [_pick_json(p, db.get(models.Match, mid)) for p, mid in t["sel"]]
            t = {"taille": t["taille"], "disponible": True, "selections": sels,
                 "proba_combinee": t["proba_combinee"]}
        sortie.append(t)
    return sortie


def lire_pronostics(db):
    declencher()
    maintenant = _maintenant()
    rows = db.scalars(select(Pronostic).where(
        Pronostic.debut > maintenant, Pronostic.statut == "EN_ATTENTE")).all()
    par_match = defaultdict(list)
    for p in rows:
        par_match[p.match_id].append(p)
    matchs, top = [], []
    for mid, picks in par_match.items():
        m = db.get(models.Match, mid)
        if not m:
            continue
        sel = choisir_selections(picks, 3)
        if not sel:
            continue
        se = next((p for p in picks if p.marche == "SE"), None)
        matchs.append({
            "match_id": mid, "comp": m.competition.nom, "pays": m.competition.drapeau,
            "dom": m.domicile.nom, "ext": m.exterieur.nom,
            "dom_logo": m.domicile.logo, "ext_logo": m.exterieur.logo,
            "utc": _iso(picks[0].debut),
            "calcule_le": _iso(max(p.calcule_le for p in picks)),
            "selections": [_pick_json(p, m) for p in sel],
            "score_exact": ({"libelle": se.libelle, "proba": round(se.proba, 1)} if se else None)})
        top.append((sel[0], m))
    matchs.sort(key=lambda x: x["utc"])
    top.sort(key=lambda t: score_pick(t[0]), reverse=True)
    cl_ids = set()
    for mid in par_match:
        mm = db.get(models.Match, mid)
        if mm and mm.competition.id_externe == "CL":
            cl_ids.add(mid)
    par_match_cl = {mid: picks for mid, picks in par_match.items() if mid in cl_ids}
    tickets = _tickets_json(db, construire_tickets(par_match))
    tickets_cl = _tickets_json(db, construire_tickets(par_match_cl))
    return {"calcul_en_cours": _etat["en_cours"],
            "derniere_execution": (datetime.fromtimestamp(_etat["dernier"], timezone.utc).isoformat()
                                   if _etat["dernier"] else None),
            "erreur": _etat["erreur"], "ignores": _etat["ignores"], "cl_info": _etat["cl"],
            "matchs": matchs, "tickets": tickets, "tickets_cl": tickets_cl,
            "top": [{"dom": m.domicile.nom, "ext": m.exterieur.nom, "libelle": p.libelle,
                     "proba": round(p.proba, 1), "confiance": p.confiance}
                    for p, m in top[:3]]}


def performance(db, championnat=None):
    declencher()
    evalues = db.scalars(select(Pronostic).where(
        Pronostic.statut.in_(("GAGNE", "PERDU")),
        (Pronostic.recommande.is_(True)) | (Pronostic.marche == "SE"))).all()
    res = agreger_performance(evalues, championnat)
    res["en_attente"] = db.scalar(select(func.count()).select_from(Pronostic).where(
        Pronostic.statut == "EN_ATTENTE", Pronostic.recommande.is_(True)))
    recents = sorted(evalues, key=lambda p: p.resolu_le or datetime.min, reverse=True)
    if championnat:
        recents = [p for p in recents if p.championnat == championnat]
    sortie = []
    for p in recents[:15]:
        m = db.get(models.Match, p.match_id)
        sortie.append({"match": f"{m.domicile.nom} vs {m.exterieur.nom}" if m else "—",
                       "libelle": p.libelle, "proba": round(p.proba, 1),
                       "gagne": p.statut == "GAGNE", "resultat": p.resultat,
                       "calcule_le": _iso(p.calcule_le)})
    res["recents"] = sortie
    res["championnat"] = championnat
    return res
