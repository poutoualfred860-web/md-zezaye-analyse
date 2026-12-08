"""Prédictions de la Ligue des champions (UEFA Champions League).
Pas d'historique gratuit détaillé pour cette compétition : le moteur utilise les résultats
des matchs de Ligue des champions disponibles (saison en cours et, si l'offre gratuite le
permet, les deux précédentes). Mêmes méthodes que pour les 5 grands championnats
(Dixon-Coles, Elo, historique, apprentissage), mais avec moins de données : la fiabilité
est donc plus faible, et le moteur le signale."""
import threading
import time
from datetime import date, datetime

from analyse import SourceError, appeler
from predictions import (ALPHA, XI, ErreurPred, _ajuster, _construire, _direct,
                         _elo_forme, _ml, _rho)
from stats_equipes import _norm, _trouver, saison

_cache = {}
_pred_cache = {}
_verrou = threading.Lock()


def lire_matchs_cl(brut):
    """Matchs terminés de l'API -> dictionnaires du moteur (score à 90 minutes)."""
    out = []
    for x in brut.get("matches", []):
        try:
            sc = x.get("score") or {}
            ft = sc.get("fullTime") or {}
            reg = sc.get("regularTime") or {}
            if sc.get("duration") in ("EXTRA_TIME", "PENALTY_SHOOTOUT"):
                h, a = reg.get("home"), reg.get("away")
            else:
                h, a = ft.get("home"), ft.get("away")
            if h is None or a is None:
                continue
            dom = x["homeTeam"].get("shortName") or x["homeTeam"].get("name")
            ext = x["awayTeam"].get("shortName") or x["awayTeam"].get("name")
            if not dom or not ext:
                continue
            m = {"date": datetime.fromisoformat(x["utcDate"].replace("Z", "+00:00")).date(),
                 "dom": dom, "ext": ext, "bd": int(h), "be": int(a)}
            mt = sc.get("halfTime") or {}
            if mt.get("home") is not None and mt.get("away") is not None:
                m["mt"] = (int(mt["home"]), int(mt["away"]))
            out.append(m)
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return out


def _charger_cl():
    y = saison()
    matchs, limite = [], False
    for an in range(y - 2, y + 1):          # 3 saisons si l'offre gratuite le permet
        try:
            brut = appeler("/competitions/CL/matches", {"season": an, "status": "FINISHED"}, ttl=21600)
        except SourceError as e:
            if "limite" in str(e):
                limite = True
            continue
        matchs += lire_matchs_cl(brut)
    if limite and len(matchs) < 100:
        raise ErreurPred("Limite de requêtes de la source atteinte, réessaie dans quelques minutes.")
    return matchs


def modele_cl():
    with _verrou:
        c = _cache.get("CL")
        if c and time.time() - c["t"] < 21600:
            return c
        matchs = _charger_cl()
        matchs.sort(key=lambda m: m["date"])
        if len(matchs) < 100:
            raise ErreurPred("Historique de Ligue des champions insuffisant "
                             f"({len(matchs)} matchs disponibles).")
        ref = date.today()
        buts = lambda m: (m["bd"], m["be"])
        dc = _ajuster(matchs, ref, XI, ALPHA, buts, 20)
        if not dc:
            raise ErreurPred("Historique de Ligue des champions insuffisant pour le modèle.")
        rho = _rho(dc)
        pl = _ajuster(matchs, ref, 0.0, 2.0, buts, 15)
        elo, hist, exemples = _elo_forme(matchs)
        nbm = len(matchs)
        avec_mt = [m for m in matchs if "mt" in m]
        s1 = 0.45
        if avec_mt:
            total = sum(m["bd"] + m["be"] for m in avec_mt)
            if total:
                s1 = sum(sum(m["mt"]) for m in avec_mt) / total
        noms, nb = {}, {}
        for m in matchs:
            for k in ("dom", "ext"):
                noms[_norm(m[k])] = m[k]
                nb[m[k]] = nb.get(m[k], 0) + 1
        c = {"t": time.time(), "matchs": matchs, "dc": dc, "rho": rho, "pl": pl, "px": None,
             "elo": elo, "hist": hist, "ml": _ml(exemples),
             "d0": sum(1 for m in matchs if m["bd"] == m["be"]) / nbm,
             "s1": s1, "noms": noms, "nb": nb,
             "moy_tot": sum(m["bd"] + m["be"] for m in matchs) / nbm, "sigma": {}}
        _cache["CL"] = c
        return c


def _trouver_cl(noms, nom):
    """Cherche d'abord le nom tel qu'il est écrit par la source des matchs, puis les variantes."""
    n = _norm(nom)
    if n in noms:
        return noms[n]
    return _trouver(noms, nom)


def predire_cl(m):
    c = modele_cl()
    eh = _trouver_cl(c["noms"], m.domicile.nom)
    ea = _trouver_cl(c["noms"], m.exterieur.nom)
    if not eh or not ea:
        manquant = m.domicile.nom if not eh else m.exterieur.nom
        raise ErreurPred(f"Équipe sans historique en Ligue des champions ({manquant}).")
    en = _pred_cache.get(m.id)
    if en and time.time() - en[0] < 10800:
        res, lh, la = en[1]
    else:
        res, lh, la = _construire(m, c, eh, ea)
        res["avertissements"] = [
            "Ligue des champions : peu de matchs par équipe et pas de statistiques détaillées "
            "(tirs, corners, cartons) : fiabilité réduite par rapport aux 5 grands championnats."
        ] + res["avertissements"]
        _pred_cache[m.id] = (time.time(), (res, lh, la))
    out = dict(res)
    d = _direct(m, lh, la, c["s1"])
    if d:
        out["direct"] = d
    return out


# Les écrans « Prédictions complètes » d'un match de Ligue des champions utilisent aussi ce moteur
import predictions as _predictions

_predire_5_championnats = _predictions.predire


def _predire(m):
    if m.competition.id_externe == "CL":
        return predire_cl(m)
    return _predire_5_championnats(m)


_predictions.predire = _predire
