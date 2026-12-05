"""Direct : minute, score et statistiques en temps réel via API-Football
(offre gratuite, 100 requêtes par jour). Rien n'est inventé : si la source
ne répond pas ou ne fournit pas une donnée, c'est signalé."""
import difflib
import os
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx

from stats_equipes import ALIAS, _norm

BASE = "https://v3.football.api-sports.io"
FUSEAU = ZoneInfo(os.getenv("TIMEZONE", "Europe/Paris"))
LIMITE_JOUR = 90
EN_COURS = {"1H", "HT", "2H", "ET", "BT", "P", "SUSP", "INT", "LIVE"}
ETATS = {"1H": "1re mi-temps", "HT": "Mi-temps", "2H": "2e mi-temps",
         "ET": "Prolongation", "BT": "Pause", "P": "Tirs au but",
         "SUSP": "Suspendu", "INT": "Interrompu", "LIVE": "En direct"}
LIGNES = [("Ball Possession", "Possession"), ("expected_goals", "xG (buts attendus)"),
          ("Total Shots", "Tirs"), ("Shots on Goal", "Tirs cadrés"),
          ("Corner Kicks", "Corners"), ("Fouls", "Fautes"),
          ("Yellow Cards", "Cartons jaunes"), ("Red Cards", "Cartons rouges")]
_etat = {"jour": None, "appels": 0}
_cache = {}


class ErreurLive(Exception):
    pass


def cle_live():
    return bool(os.getenv("API_FOOTBALL_KEY"))


def _appeler(chemin, params, ttl):
    cle = os.getenv("API_FOOTBALL_KEY")
    if not cle:
        raise ErreurLive("Direct non activé (clé API_FOOTBALL_KEY absente sur Render).")
    k = (chemin, tuple(sorted(params.items())))
    t = time.time()
    if k in _cache and t - _cache[k][0] < ttl:
        return _cache[k][1]
    auj = datetime.now(timezone.utc).date().isoformat()
    if _etat["jour"] != auj:
        _etat["jour"], _etat["appels"] = auj, 0
    if _etat["appels"] >= LIMITE_JOUR:
        raise ErreurLive("Quota gratuit du jour presque atteint, réessaie demain.")
    _etat["appels"] += 1
    try:
        r = httpx.get(BASE + chemin, params=params,
                      headers={"x-apisports-key": cle}, timeout=20)
    except httpx.HTTPError:
        raise ErreurLive("Source du direct injoignable.")
    if r.status_code != 200:
        raise ErreurLive(f"Erreur de la source du direct ({r.status_code}).")
    d = r.json()
    err = d.get("errors")
    if err:
        txt = " ".join(str(v) for v in err.values()) if isinstance(err, dict) else str(err)
        raise ErreurLive("La source a refusé la demande : " + txt[:150])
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


def _fixtures_en_direct():
    d = _appeler("/fixtures", {"live": "all"}, 150)
    return [f for f in d.get("response", [])
            if (f.get("fixture", {}).get("status", {}).get("short")) in EN_COURS]


def _candidats(matchs):
    maintenant = datetime.now(FUSEAU).replace(tzinfo=None)
    return [m for m in matchs if m.statut != "TERMINE"
            and maintenant - timedelta(hours=3) <= m.date_match <= maintenant + timedelta(minutes=15)]


def infos_direct(matchs):
    """Retourne {id du match : minute, score, état} pour les matchs en cours."""
    cands = _candidats(matchs)
    if not cands:
        return {}
    fixtures = _fixtures_en_direct()
    out = {}
    for m in cands:
        for f in fixtures:
            if (_meme(f["teams"]["home"]["name"], m.domicile.nom)
                    and _meme(f["teams"]["away"]["name"], m.exterieur.nom)):
                st = f["fixture"]["status"]
                out[m.id] = {"minute": st.get("elapsed"), "etat": st.get("short"),
                             "libelle": ETATS.get(st.get("short"), "En direct"),
                             "score_dom": f["goals"]["home"], "score_ext": f["goals"]["away"],
                             "fixture": f["fixture"]["id"]}
                break
    return out


def detail_direct(m):
    i = infos_direct([m]).get(m.id)
    if not i:
        raise ErreurLive("Ce match n'est pas en direct pour le moment.")
    d = _appeler("/fixtures/statistics", {"fixture": i["fixture"]}, 150)
    eq = d.get("response", [])
    stats = []
    if len(eq) >= 2:
        a, b = eq[0], eq[1]
        if not _meme(a["team"]["name"], m.domicile.nom):
            a, b = b, a
        ta = {s["type"]: s["value"] for s in a.get("statistics", [])}
        tb = {s["type"]: s["value"] for s in b.get("statistics", [])}
        stats = [{"label": lib, "dom": ta.get(k), "ext": tb.get(k)}
                 for k, lib in LIGNES if k in ta or k in tb]
    return {"disponible": True, **i, "stats": stats}


def test_cle():
    s = _appeler("/status", {}, 0)
    r = s.get("response")
    r = r if isinstance(r, dict) else {}
    return {"offre": (r.get("subscription") or {}).get("plan"),
            "requetes": r.get("requests"),
            "matchs_en_direct_dans_le_monde": len(_fixtures_en_direct())}
