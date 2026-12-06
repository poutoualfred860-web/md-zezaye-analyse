"""Direct : minute, chrono, score et statistiques via l'API publique non officielle
d'ESPN (sans clé). Rien n'est inventé : si ESPN ne répond pas ou ne fournit pas
une donnée, c'est signalé. Cette source peut changer sans préavis."""
import difflib
import os
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx

from stats_equipes import ALIAS, _norm

BASE = "https://site.api.espn.com/apis/site/v2/sports/soccer"
FUSEAU = ZoneInfo(os.getenv("TIMEZONE", "Europe/Paris"))
LIGUES = {
    "premier-league": "eng.1", "laliga": "esp.1", "bundesliga": "ger.1",
    "serie-a": "ita.1", "ligue-1": "fra.1", "champions-league": "uefa.champions",
    "europa-league": "uefa.europa", "copa-del-rey": "esp.copa_del_rey",
    "dfb-pokal": "ger.dfb_pokal", "fa-cup": "eng.fa", "efl-cup": "eng.league_cup",
    "coppa-italia": "ita.coppa_italia",
}
ETATS = {
    "STATUS_FIRST_HALF": "1re mi-temps", "STATUS_HALFTIME": "Mi-temps",
    "STATUS_SECOND_HALF": "2e mi-temps", "STATUS_END_OF_REGULATION": "Fin du temps réglementaire",
    "STATUS_FIRST_HALF_EXTRA_TIME": "Prolongation", "STATUS_SECOND_HALF_EXTRA_TIME": "Prolongation",
    "STATUS_OVERTIME": "Prolongation", "STATUS_END_OF_EXTRATIME": "Fin des prolongations",
    "STATUS_SHOOTOUT": "Tirs au but", "STATUS_HALFTIME_ET": "Pause",
}
AVEC_CHRONO = {"STATUS_FIRST_HALF", "STATUS_SECOND_HALF",
               "STATUS_FIRST_HALF_EXTRA_TIME", "STATUS_SECOND_HALF_EXTRA_TIME"}
LIGNES = [
    ("possessionPct", "Possession", "%"), ("totalShots", "Tirs", ""),
    ("shotsOnTarget", "Tirs cadrés", ""), ("wonCorners", "Corners", ""),
    ("foulsCommitted", "Fautes", ""), ("yellowCards", "Cartons jaunes", ""),
    ("redCards", "Cartons rouges", ""), ("saves", "Arrêts", ""),
    ("offsides", "Hors-jeu", ""),
]
_cache = {}


class ErreurLive(Exception):
    pass


def cle_live():
    return True  # aucune clé nécessaire


def _get(chemin, params=None, ttl=60):
    k = (chemin, tuple(sorted((params or {}).items())))
    t = time.time()
    if k in _cache and t - _cache[k][0] < ttl:
        return _cache[k][1]
    try:
        r = httpx.get(BASE + chemin, params=params, timeout=15,
                      headers={"User-Agent": "Mozilla/5.0"})
    except httpx.HTTPError:
        raise ErreurLive("Source du direct injoignable.")
    if r.status_code != 200:
        raise ErreurLive(f"La source du direct a répondu {r.status_code}.")
    try:
        d = r.json()
    except ValueError:
        raise ErreurLive("Réponse illisible de la source du direct.")
    _cache[k] = (t, d)
    return d


def _meme(a, b):
    na, nb = _norm(a), _norm(b)
    na, nb = ALIAS.get(na, na), ALIAS.get(nb, nb)
    if not na or not nb:
        return False
    if na == nb:
        return True
    ta, tb = set(na.split()), set(nb.split())
    if ta <= tb or tb <= ta:
        return True
    return difflib.SequenceMatcher(None, na, nb).ratio() >= 0.8


def _nom(c):
    t = c.get("team") or {}
    return t.get("displayName") or t.get("name") or ""


def _entier(x):
    try:
        return int(x)
    except (TypeError, ValueError):
        return None


def _evenements(slug):
    """Matchs en cours (state 'in') ou tout juste terminés (state 'post')."""
    d = _get(f"/{slug}/scoreboard")
    res = []
    for ev in d.get("events", []):
        try:
            comp = ev["competitions"][0]
            st = comp.get("status") or ev.get("status") or {}
            etat = (st.get("type") or {}).get("state")
            if etat not in ("in", "post"):
                continue
            eq = {c["homeAway"]: c for c in comp["competitors"]}
            res.append({"id": ev["id"], "st": st, "etat": etat,
                        "dom": eq["home"], "ext": eq["away"]})
        except (KeyError, IndexError, TypeError):
            continue
    return res


def _candidats(matchs):
    maintenant = datetime.now(FUSEAU).replace(tzinfo=None)
    return [m for m in matchs if m.statut != "TERMINE"
            and maintenant - timedelta(hours=4) <= m.date_match <= maintenant + timedelta(minutes=15)]


def _detail(nom_statut):
    n = nom_statut or ""
    if "SHOOTOUT" in n or "PEN" in n:
        return "TIRS_AU_BUT"
    if "EXTRA" in n or "OVERTIME" in n or "AET" in n:
        return "PROLONGATIONS"
    return None


def infos_direct(matchs):
    """Retourne {id du match : minute, chrono, score, état} pour les matchs en cours
    ou tout juste terminés (fini = True)."""
    cands = _candidats(matchs)
    if not cands:
        return {}
    par_ligue = {}
    for m in cands:
        slug = LIGUES.get(m.competition.code)
        if slug:
            par_ligue.setdefault(slug, []).append(m)
    out, erreur = {}, None
    for slug, ms in par_ligue.items():
        try:
            evs = _evenements(slug)
        except ErreurLive as e:
            erreur = e
            continue
        for m in ms:
            for ev in evs:
                if (_meme(_nom(ev["dom"]), m.domicile.nom)
                        and _meme(_nom(ev["ext"]), m.exterieur.nom)):
                    st = ev["st"]
                    typ = st.get("type") or {}
                    nom_st = typ.get("name")
                    horloge = str(st.get("displayClock") or "").strip().rstrip("'")
                    secondes = None
                    if ev["etat"] == "in" and nom_st in AVEC_CHRONO:
                        try:
                            secondes = int(float(st.get("clock")))
                        except (TypeError, ValueError):
                            secondes = None
                    fini = ev["etat"] == "post"
                    out[m.id] = {
                        "minute": None if fini else (horloge or None),
                        "secondes": secondes,
                        "etat": nom_st,
                        "libelle": "Terminé" if fini else ETATS.get(nom_st, "En direct"),
                        "fini": fini,
                        "detail": _detail(nom_st),
                        "score_dom": _entier(ev["dom"].get("score")),
                        "score_ext": _entier(ev["ext"].get("score")),
                        "fixture": ev["id"], "ligue": slug}
                    break
    if not out and erreur:
        raise erreur
    return out


def _fmt(v, suffixe):
    if v is None:
        return None
    try:
        return f"{round(float(v))}{suffixe}"
    except ValueError:
        return f"{v}{suffixe}"


def detail_direct(m):
    i = infos_direct([m]).get(m.id)
    if not i:
        raise ErreurLive("Ce match n'est pas en direct pour le moment.")
    d = _get(f"/{i['ligue']}/summary", {"event": i["fixture"]})
    equipes = (d.get("boxscore") or {}).get("teams") or []
    tab = {"dom": {}, "ext": {}}
    for t in equipes:
        nom = (t.get("team") or {}).get("displayName") or ""
        if _meme(nom, m.domicile.nom):
            cle = "dom"
        elif _meme(nom, m.exterieur.nom):
            cle = "ext"
        elif t.get("homeAway") in ("home", "away"):
            cle = "dom" if t["homeAway"] == "home" else "ext"
        else:
            continue
        tab[cle] = {s.get("name"): s.get("displayValue") for s in t.get("statistics", [])}
    stats = []
    for k, lib, suf in LIGNES:
        a, b = tab["dom"].get(k), tab["ext"].get(k)
        if a is None and b is None:
            continue
        stats.append({"label": lib, "dom": _fmt(a, suf), "ext": _fmt(b, suf)})
    infos = {k: v for k, v in i.items() if k not in ("fixture", "ligue")}
    return {"disponible": True, **infos, "stats": stats}


def test_cle():
    """Page de diagnostic : /live/test"""
    out = {"source": "ESPN (API publique non officielle, sans clé)", "ligues": {}}
    exemple = None
    for slug in ("eng.1", "esp.1", "ger.1", "ita.1", "fra.1", "uefa.champions"):
        try:
            d = _get(f"/{slug}/scoreboard", ttl=0)
            evs = _evenements(slug)
            live = [e for e in evs if e["etat"] == "in"]
            out["ligues"][slug] = {"matchs": len(d.get("events", [])), "en_direct": len(live)}
            if live and not exemple:
                exemple = (slug, live[0]["id"])
        except ErreurLive as e:
            out["ligues"][slug] = {"erreur": str(e)}
    if exemple:
        try:
            d = _get(f"/{exemple[0]}/summary", {"event": exemple[1]}, ttl=0)
            eq = (d.get("boxscore") or {}).get("teams") or []
            if eq:
                out["statistiques_exemple"] = [s.get("name") for s in eq[0].get("statistics", [])]
        except ErreurLive as e:
            out["statistiques_exemple"] = str(e)
    return out
