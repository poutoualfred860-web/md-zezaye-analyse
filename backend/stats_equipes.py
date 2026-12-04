"""Statistiques de match (tirs, corners, fautes, cartons) à partir des fichiers
CSV gratuits de football-data.co.uk, pour 5 championnats. Aucune valeur n'est
inventée : si un fichier ou une équipe manque, c'est signalé."""
import csv
import difflib
import math
import re
import time
import unicodedata
from datetime import datetime, timezone

import httpx

BASE = "https://www.football-data.co.uk/mmz4281"
FICHIERS = {"PL": "E0", "PD": "SP1", "BL1": "D1", "SA": "I1", "FL1": "F1"}
STATS = {  # nom : (colonne domicile, colonne extérieur)
    "tirs": ("HS", "AS"), "cadres": ("HST", "AST"), "fautes": ("HF", "AF"),
    "corners": ("HC", "AC"), "jaunes": ("HY", "AY"), "rouges": ("HR", "AR"),
}
MOTS_VIDES = {"fc", "cf", "afc", "sc", "ac", "as", "ssc", "fsv", "tsg", "vfl",
              "vfb", "sv", "us", "ud", "cd", "rc", "real", "1", "04", "05", "96", "98"}
ALIAS_BRUT = {
    "psg": "paris sg", "paris saint germain": "paris sg",
    "atletico madrid": "ath madrid", "atletico": "ath madrid", "atleti": "ath madrid",
    "athletic club": "ath bilbao", "athletic": "ath bilbao",
    "barca": "barcelona", "borussia monchengladbach": "m'gladbach",
    "gladbach": "m'gladbach", "eintracht frankfurt": "ein frankfurt",
    "frankfurt": "ein frankfurt", "nottingham forest": "nott'm forest",
    "nottingham": "nott'm forest", "wolverhampton": "wolves",
    "tottenham hotspur": "tottenham", "spurs": "tottenham",
    "stade rennais": "rennes", "olympique lyonnais": "lyon",
    "olympique lyon": "lyon", "olympique marseille": "marseille",
    "inter milan": "inter", "internazionale": "inter",
}
_cache = {}


class ErreurStats(Exception):
    pass


def _norm(nom):
    s = unicodedata.normalize("NFKD", nom or "").encode("ascii", "ignore").decode().lower()
    mots = [m for m in re.sub(r"[^a-z0-9]+", " ", s).split() if m not in MOTS_VIDES]
    return " ".join(mots)


ALIAS = {_norm(k): _norm(v) for k, v in ALIAS_BRUT.items()}


def saison():
    n = datetime.now(timezone.utc)
    return n.year if n.month >= 7 else n.year - 1


def _charger(fichier):
    y = saison()
    code = f"{y % 100:02d}{(y + 1) % 100:02d}"
    cle = (fichier, code)
    t = time.time()
    if cle in _cache and t - _cache[cle][0] < 43200:
        return _cache[cle][1]
    try:
        r = httpx.get(f"{BASE}/{code}/{fichier}.csv", timeout=30, follow_redirects=True)
    except httpx.HTTPError:
        raise ErreurStats("Source des statistiques injoignable.")
    if r.status_code != 200:
        raise ErreurStats("Fichier de la saison indisponible.")
    texte = r.content.decode("utf-8-sig", errors="replace")
    matchs = []
    for row in csv.DictReader(texte.splitlines()):
        try:
            m = {h: int(row[h]) for h, _ in STATS.values()}
            m.update({a: int(row[a]) for _, a in STATS.values()})
        except (KeyError, ValueError, TypeError):
            continue
        m["dom"], m["ext"] = row.get("HomeTeam", ""), row.get("AwayTeam", "")
        matchs.append(m)
    if not matchs:
        raise ErreurStats("Aucune statistique disponible pour le moment.")
    _cache[cle] = (t, matchs)
    return matchs


def _trouver(noms, nom):
    n = _norm(nom)
    n = ALIAS.get(n, n)
    if n in noms:
        return noms[n]
    tn = set(n.split())
    cand = [k for k in noms if k and tn and (tn <= set(k.split()) or set(k.split()) <= tn)]
    if len(cand) == 1:
        return noms[cand[0]]
    r = difflib.get_close_matches(n, list(noms), n=1, cutoff=0.8)
    return noms[r[0]] if r else None


def _jeux(matchs, nom):
    jeux = []
    for m in matchs:
        if m["dom"] == nom:
            lieu = "dom"
        elif m["ext"] == nom:
            lieu = "ext"
        else:
            continue
        j = {"lieu": lieu}
        for s, (h, a) in STATS.items():
            j[s] = (m[h], m[a]) if lieu == "dom" else (m[a], m[h])
        jeux.append(j)
    return jeux


def _moyennes(jeux):
    n = len(jeux)
    if not n:
        return {"n": 0}
    out = {"n": n}
    for s in STATS:
        out[s] = {"pour": round(sum(j[s][0] for j in jeux) / n, 2),
                  "contre": round(sum(j[s][1] for j in jeux) / n, 2)}
    return out


def _equipe(matchs, nom):
    jeux = _jeux(matchs, nom)
    return {"nom": nom, "saison": _moyennes(jeux),
            "domicile": _moyennes([j for j in jeux if j["lieu"] == "dom"]),
            "exterieur": _moyennes([j for j in jeux if j["lieu"] == "ext"]),
            "l5": _moyennes(jeux[-5:])}


def _val(eq, lieu, s, cle):
    bloc = eq[lieu]
    if bloc["n"] < 3:
        bloc = eq["saison"]
    return bloc[s][cle]


def _plus(lam, seuil):
    k = int(seuil)
    cdf = sum(math.exp(-lam) * lam ** i / math.factorial(i) for i in range(k + 1))
    return max(0.0, 1 - cdf)


def _attendu(d, e):
    out, brut = {}, {}
    for s in STATS:
        a = (_val(d, "domicile", s, "pour") + _val(e, "exterieur", s, "contre")) / 2
        b = (_val(e, "exterieur", s, "pour") + _val(d, "domicile", s, "contre")) / 2
        brut[s] = a + b
        out[s] = {"dom": round(a, 1), "ext": round(b, 1), "total": round(a + b, 1)}
    out["corners"]["plus"] = {str(x): round(100 * _plus(brut["corners"], x))
                              for x in (8.5, 9.5, 10.5)}
    out["jaunes"]["plus"] = {str(x): round(100 * _plus(brut["jaunes"], x))
                             for x in (3.5, 4.5)}
    return out


def stats_match(m):
    f = FICHIERS.get(m.competition.id_externe)
    if not f:
        raise ErreurStats("Non disponible pour cette compétition "
                          "(seuls les 5 grands championnats sont couverts).")
    matchs = _charger(f)
    noms = {}
    for x in matchs:
        for k in ("dom", "ext"):
            noms[_norm(x[k])] = x[k]
    nd = _trouver(noms, m.domicile.nom)
    ne = _trouver(noms, m.exterieur.nom)
    if not nd or not ne:
        manquant = m.domicile.nom if not nd else m.exterieur.nom
        raise ErreurStats(f"Équipe introuvable dans la source ({manquant}).")
    d, e = _equipe(matchs, nd), _equipe(matchs, ne)
    if d["saison"]["n"] < 3 or e["saison"]["n"] < 3:
        raise ErreurStats("Trop peu de matchs joués cette saison.")
    return {"disponible": True, "source": "football-data.co.uk",
            "dom": d, "ext": e, "attendu": _attendu(d, e)}
