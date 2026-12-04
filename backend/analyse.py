"""Analyse avant-match : forme, confrontations, classement, joueurs, contexte
et modèle statistique (Poisson). Aucune donnée n'est inventée : ce que la
source gratuite ne fournit pas est signalé comme indisponible."""
import math
import os
import time
from datetime import datetime, timezone

import httpx

BASE = "https://api.football-data.org/v4"
K_LISSAGE = 4
_cache = {}
_analyses = {}

INDISPONIBLE = [
    "Expected Goals (xG) et Expected Goals Against (xGA)",
    "Tirs, tirs cadrés, possession, corners, fautes",
    "Cartons jaunes et rouges",
    "Joueurs blessés, suspendus et en forme",
    "Compositions probables et officielles",
    "Motivation, objectifs sportifs et déplacements",
]


class SourceError(Exception):
    pass


def cle_ok():
    return bool(os.getenv("FOOTBALL_DATA_KEY"))


def appeler(chemin, params=None, ttl=10800):
    cle = os.getenv("FOOTBALL_DATA_KEY")
    if not cle:
        raise SourceError("clé absente")
    k = (chemin, tuple(sorted((params or {}).items())))
    t = time.time()
    if k in _cache and t - _cache[k][0] < ttl:
        return _cache[k][1]
    try:
        r = httpx.get(BASE + chemin, params=params,
                      headers={"X-Auth-Token": cle}, timeout=30)
    except httpx.HTTPError:
        raise SourceError("source injoignable")
    if r.status_code == 429:
        raise SourceError("limite de 10 requêtes par minute atteinte, réessaie dans 1 minute")
    if r.status_code in (401, 403):
        raise SourceError("donnée non incluse dans l'offre gratuite")
    if r.status_code != 200:
        raise SourceError("erreur de la source (%s)" % r.status_code)
    data = r.json()
    _cache[k] = (t, data)
    return data


def _dt(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def saison():
    n = datetime.now(timezone.utc)
    return n.year if n.month >= 7 else n.year - 1


def _fr(x, d=1):
    return f"{x:.{d}f}".replace(".", ",")


# ---------- Forme ----------
def _resultat(m, tid):
    ft = (m.get("score") or {}).get("fullTime") or {}
    h, a = ft.get("home"), ft.get("away")
    if h is None or a is None:
        return None
    dom = m["homeTeam"]["id"] == tid
    gf, ga = (h, a) if dom else (a, h)
    return {"date": m["utcDate"], "dom": dom, "gf": gf, "ga": ga,
            "r": "V" if gf > ga else ("N" if gf == ga else "D")}


def _bilan(liste):
    return {"n": len(liste),
            "v": sum(1 for x in liste if x["r"] == "V"),
            "nu": sum(1 for x in liste if x["r"] == "N"),
            "d": sum(1 for x in liste if x["r"] == "D"),
            "bm": sum(x["gf"] for x in liste),
            "be": sum(x["ga"] for x in liste)}


def forme_equipe(tid):
    d = appeler(f"/teams/{tid}/matches", {"status": "FINISHED", "season": saison()})
    res = [r for r in (_resultat(m, tid) for m in d.get("matches", [])) if r]
    res.sort(key=lambda x: x["date"], reverse=True)
    l5, l10 = res[:5], res[:10]
    return {"n": len(res),
            "sequence": "".join(x["r"] for x in l5),
            "l5": _bilan(l5), "l10": _bilan(l10),
            "domicile": _bilan([x for x in l10 if x["dom"]]),
            "exterieur": _bilan([x for x in l10 if not x["dom"]]),
            "dates": [x["date"] for x in res]}


def fatigue(dates, quand):
    avant = [_dt(x) for x in dates if _dt(x) < quand]
    if not avant:
        return None
    return {"repos": (quand - max(avant)).days,
            "matchs_14j": sum(1 for x in avant if (quand - x).days <= 14)}


# ---------- Confrontations directes ----------
def confrontations(match_id, hid, aid):
    d = appeler(f"/matches/{match_id}/head2head", {"limit": 10}, ttl=86400)
    lignes = []
    for m in d.get("matches", []):
        ft = (m.get("score") or {}).get("fullTime") or {}
        h, a = ft.get("home"), ft.get("away")
        if h is None or a is None:
            continue
        gd, ge = (h, a) if m["homeTeam"]["id"] == hid else (a, h)
        lignes.append({
            "date": m["utcDate"], "score": f"{h}-{a}", "gd": gd, "ge": ge,
            "dom": m["homeTeam"].get("shortName") or m["homeTeam"].get("name"),
            "ext": m["awayTeam"].get("shortName") or m["awayTeam"].get("name")})
    lignes.sort(key=lambda x: x["date"], reverse=True)
    n = len(lignes)
    if not n:
        return {"n": 0}
    bd, be = sum(x["gd"] for x in lignes), sum(x["ge"] for x in lignes)
    return {"n": n,
            "v_dom": sum(1 for x in lignes if x["gd"] > x["ge"]),
            "nu": sum(1 for x in lignes if x["gd"] == x["ge"]),
            "v_ext": sum(1 for x in lignes if x["gd"] < x["ge"]),
            "buts_dom": bd, "buts_ext": be,
            "moy_buts": round((bd + be) / n, 1),
            "over25": round(100 * sum(1 for x in lignes if x["gd"] + x["ge"] > 2) / n),
            "btts": round(100 * sum(1 for x in lignes if x["gd"] > 0 and x["ge"] > 0) / n),
            "derniers": [{"date": x["date"], "dom": x["dom"], "ext": x["ext"],
                          "score": x["score"]} for x in lignes[:5]]}


# ---------- Classement ----------
def classement(code):
    d = appeler(f"/competitions/{code}/standings")
    tabs = {}
    for s in d.get("standings", []):
        if s.get("type") in ("TOTAL", "HOME", "AWAY") and s.get("table"):
            tabs.setdefault(s["type"], []).extend(s["table"])
    if not tabs.get("TOTAL"):
        raise SourceError("classement indisponible")
    return tabs


def _ligne(table, tid):
    for r in table:
        if r["team"]["id"] == tid:
            return r
    return None


def _par_nom(table, nom):
    n = (nom or "").lower()
    for r in table:
        t = r["team"]
        if n in ((t.get("shortName") or "").lower(), (t.get("name") or "").lower()):
            return r
    return None


def carte_classement(tabs, tid, venue, code):
    tot = tabs.get("TOTAL", [])
    r = _ligne(tot, tid)
    if not r:
        return None
    pj = r["playedGames"] or 1
    pos, n = r["position"], len(tot)
    if code == "CL":
        zone = f"Phase de ligue : {pos}e sur {n}"
    elif pos <= 4:
        zone = "Haut de tableau"
    elif pos > n - 3:
        zone = "Bas de tableau"
    else:
        zone = "Milieu de tableau"
    out = {"position": pos, "equipes": n, "points": r["points"],
           "pj": r["playedGames"], "zone": zone,
           "ecart_leader": max(x["points"] for x in tot) - r["points"],
           "buts_pm": round(r["goalsFor"] / pj, 2),
           "encaisses_pm": round(r["goalsAgainst"] / pj, 2)}
    v = _ligne(tabs.get(venue, []), tid)
    if v and v["playedGames"]:
        out["lieu"] = {"pj": v["playedGames"], "v": v["won"], "nu": v["draw"],
                       "d": v["lost"], "bm": v["goalsFor"], "be": v["goalsAgainst"],
                       "pts_pm": round(v["points"] / v["playedGames"], 2)}
    return out


# ---------- Joueurs ----------
def buteurs(code, hid, aid):
    d = appeler(f"/competitions/{code}/scorers", {"limit": 50}, ttl=21600)
    out = {"dom": [], "ext": []}
    for s in d.get("scorers", []):
        tid = (s.get("team") or {}).get("id")
        cle = "dom" if tid == hid else ("ext" if tid == aid else None)
        if cle:
            out[cle].append({"nom": s["player"]["name"],
                             "buts": s.get("goals") or 0,
                             "passes": s.get("assists")})
    out["dom"], out["ext"] = out["dom"][:3], out["ext"][:3]
    return out


# ---------- Modèle statistique (Poisson) ----------
def _moy(table, champ):
    pj = sum(r["playedGames"] for r in table)
    return sum(r[champ] for r in table) / pj if pj else 0


def _taux(gp, pj, moy):
    return (gp + K_LISSAGE * moy) / (pj + K_LISSAGE)


def _facteur(recent, saison_pm):
    return min(1.15, max(0.85, (recent + 0.2) / (saison_pm + 0.2))) ** 0.5


def _entiers(vals):
    r = [int(v * 100) for v in vals]
    ordre = sorted(range(len(vals)), key=lambda i: vals[i] * 100 - r[i], reverse=True)
    for i in range(100 - sum(r)):
        r[ordre[i % len(r)]] += 1
    return r


def modele(rh, ra, tabs, th=None, ta=None, fh=None, fa=None):
    if not rh or not ra or not rh["playedGames"] or not ra["playedGames"]:
        return None
    md = _moy(tabs.get("HOME", []), "goalsFor")
    me = _moy(tabs.get("AWAY", []), "goalsFor")
    if not md or not me:
        return None
    att_h = _taux(rh["goalsFor"], rh["playedGames"], md) / md
    def_a = _taux(ra["goalsAgainst"], ra["playedGames"], md) / md
    att_a = _taux(ra["goalsFor"], ra["playedGames"], me) / me
    def_h = _taux(rh["goalsAgainst"], rh["playedGames"], me) / me
    lh, la = md * att_h * def_a, me * att_a * def_h

    # Ajustement léger selon la forme récente (5 derniers matchs)
    if (fh and fa and th and ta and th["playedGames"] and ta["playedGames"]
            and fh["l5"]["n"] >= 3 and fa["l5"]["n"] >= 3):
        n_h, n_a = fh["l5"]["n"], fa["l5"]["n"]
        lh *= (_facteur(fh["l5"]["bm"] / n_h, th["goalsFor"] / th["playedGames"])
               * _facteur(fa["l5"]["be"] / n_a, ta["goalsAgainst"] / ta["playedGames"]))
        la *= (_facteur(fa["l5"]["bm"] / n_a, ta["goalsFor"] / ta["playedGames"])
               * _facteur(fh["l5"]["be"] / n_h, th["goalsAgainst"] / th["playedGames"]))
    lh = min(max(lh, 0.15), 4.5)
    la = min(max(la, 0.15), 4.5)

    n = 9
    ph = [math.exp(-lh) * lh ** k / math.factorial(k) for k in range(n)]
    pa = [math.exp(-la) * la ** k / math.factorial(k) for k in range(n)]
    p1 = pn = p2 = over = tot = 0.0
    best, score = 0.0, (1, 1)
    for i in range(n):
        for j in range(n):
            p = ph[i] * pa[j]
            tot += p
            if i > j:
                p1 += p
            elif i == j:
                pn += p
            else:
                p2 += p
            if i + j > 2:
                over += p
            if p > best:
                best, score = p, (i, j)
    p1, pn, p2, over = p1 / tot, pn / tot, p2 / tot, over / tot
    btts = (1 - math.exp(-lh)) * (1 - math.exp(-la))
    e = _entiers([p1, pn, p2])

    qualite = min(1.0, min(rh["playedGames"], ra["playedGames"]) / 10)
    clarte = min(1.0, max(0.0, (max(p1, pn, p2) - 0.36) / 0.44))
    confiance = min(95, round(100 * (0.35 * qualite + 0.65 * clarte)))
    return {"p1": e[0], "pn": e[1], "p2": e[2],
            "over25": round(over * 100), "btts": round(btts * 100),
            "score": f"{score[0]}-{score[1]}", "confiance": confiance,
            "buts_dom": round(lh, 2), "buts_ext": round(la, 2)}


def prediction_rapide(m):
    """Estimation légère (classement seul) pour la liste des matchs."""
    code = m.competition.id_externe
    if not (cle_ok() and code and m.competition.source == "football-data"):
        return None
    try:
        tabs = classement(code)
    except Exception:
        return None
    r = modele(_par_nom(tabs.get("HOME", []), m.domicile.nom),
               _par_nom(tabs.get("AWAY", []), m.exterieur.nom), tabs)
    if not r:
        return None
    r["points"] = ["Estimation rapide basée sur les buts marqués et encaissés "
                   "à domicile et à l'extérieur cette saison."]
    r["estimation"] = True
    return r


# ---------- Synthèse et assemblage ----------
def synthese(nd, ne, fh, fa, cd, ce, h2h, mod):
    p = []
    for nom, f in ((nd, fh), (ne, fa)):
        if f and f["l5"]["n"] >= 3:
            b = f["l5"]
            p.append(f"{nom} : {b['v']} victoire(s), {b['nu']} nul(s) et {b['d']} défaite(s) "
                     f"sur ses {b['n']} derniers matchs ({b['bm']} buts marqués, {b['be']} encaissés).")
    if cd and ce:
        p.append(f"Classement : {nd} {cd['position']}e ({cd['points']} pts), "
                 f"{ne} {ce['position']}e ({ce['points']} pts).")
        if cd.get("lieu") and ce.get("lieu"):
            p.append(f"À domicile, {nd} prend {_fr(cd['lieu']['pts_pm'], 2)} pts par match ; "
                     f"à l'extérieur, {ne} en prend {_fr(ce['lieu']['pts_pm'], 2)}.")
    if h2h and h2h.get("n"):
        p.append(f"Confrontations directes ({h2h['n']}) : {h2h['v_dom']} victoire(s) {nd}, "
                 f"{h2h['nu']} nul(s), {h2h['v_ext']} victoire(s) {ne}.")
    if mod:
        p.append(f"Le modèle estime {_fr(mod['buts_dom'])} but(s) pour {nd} "
                 f"et {_fr(mod['buts_ext'])} pour {ne}.")
    return p


def analyser(m):
    if not (cle_ok() and m.id_externe and m.competition.id_externe):
        return {"disponible": False,
                "raison": "L'analyse complète n'est disponible que pour les matchs réels."}
    en_cache = _analyses.get(m.id)
    if en_cache and time.time() - en_cache[0] < 1800:
        return en_cache[1]

    erreurs = []

    def essai(nom, f):
        try:
            return f()
        except SourceError as e:
            erreurs.append(f"{nom} : {e}")
        except Exception:
            erreurs.append(f"{nom} : donnée illisible")
        return None

    info = essai("Match", lambda: appeler(f"/matches/{m.id_externe}", ttl=86400))
    if not info:
        return {"disponible": False,
                "raison": "Source indisponible (" + "; ".join(erreurs) + ")"}

    hid, aid = info["homeTeam"]["id"], info["awayTeam"]["id"]
    code = m.competition.id_externe
    quand = _dt(info["utcDate"])
    nd, ne = m.domicile.nom, m.exterieur.nom

    fh = essai("Forme " + nd, lambda: forme_equipe(hid))
    fa = essai("Forme " + ne, lambda: forme_equipe(aid))
    h2h = essai("Confrontations", lambda: confrontations(m.id_externe, hid, aid))
    tabs = essai("Classement", lambda: classement(code))
    joueurs = essai("Joueurs", lambda: buteurs(code, hid, aid))

    fat_d = fatigue(fh["dates"], quand) if fh else None
    fat_e = fatigue(fa["dates"], quand) if fa else None
    for f in (fh, fa):
        if f:
            f.pop("dates", None)

    cd = ce = mod = None
    if tabs:
        cd = carte_classement(tabs, hid, "HOME", code)
        ce = carte_classement(tabs, aid, "AWAY", code)
        mod = modele(_ligne(tabs.get("HOME", []), hid), _ligne(tabs.get("AWAY", []), aid),
                     tabs, _ligne(tabs.get("TOTAL", []), hid),
                     _ligne(tabs.get("TOTAL", []), aid), fh, fa)

    res = {"disponible": True, "modele": mod,
           "points": synthese(nd, ne, fh, fa, cd, ce, h2h, mod),
           "forme_dom": fh, "forme_ext": fa, "h2h": h2h,
           "classement_dom": cd, "classement_ext": ce,
           "fatigue_dom": fat_d, "fatigue_ext": fat_e,
           "joueurs": joueurs, "indisponible": INDISPONIBLE, "erreurs": erreurs}
    if not erreurs:
        _analyses[m.id] = (time.time(), res)
    return res
