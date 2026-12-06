import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select

from database import SessionLocal
from models import Competition, Team, Match

FUSEAU = ZoneInfo(os.getenv("TIMEZONE", "Europe/Paris"))
CODES = "PD,BL1,PL,SA,FL1,CL"

# Statuts officiels de l'API -> statuts de l'application
STATUTS = {
    "SCHEDULED": "A_VENIR", "TIMED": "A_VENIR",
    "IN_PLAY": "EN_DIRECT", "PAUSED": "EN_DIRECT", "LIVE": "EN_DIRECT",
    "FINISHED": "TERMINE", "AWARDED": "TERMINE",
    "POSTPONED": "REPORTE", "SUSPENDED": "SUSPENDU", "CANCELLED": "ANNULE",
}


def cle_presente():
    return bool(os.getenv("FOOTBALL_DATA_KEY"))


def lire_resultat(x):
    """Statut, score, détail (prolongations / tirs au but) d'un match de l'API."""
    statut = STATUTS.get(x.get("status"), "A_VENIR")
    sc = x.get("score") or {}
    ft = sc.get("fullTime") or {}
    h, a = ft.get("home"), ft.get("away")
    duree = sc.get("duration")
    pen = sc.get("penalties") or {}
    tab_d, tab_e = pen.get("home"), pen.get("away")
    detail = None
    if duree == "EXTRA_TIME":
        detail = "PROLONGATIONS"
    elif duree == "PENALTY_SHOOTOUT":
        detail = "TIRS_AU_BUT"
        reg, ext = sc.get("regularTime") or {}, sc.get("extraTime") or {}
        if reg.get("home") is not None and reg.get("away") is not None:
            # score sans les tirs au but : temps réglementaire + prolongations
            h = reg["home"] + (ext.get("home") or 0)
            a = reg["away"] + (ext.get("away") or 0)
    if statut == "A_VENIR":
        h = a = tab_d = tab_e = None
    return statut, h, a, detail, tab_d, tab_e


def _equipe(db, nom, logo):
    t = db.scalar(select(Team).where(Team.nom == nom))
    if not t:
        t = Team(nom=nom, logo=logo)
        db.add(t)
        db.flush()
    elif logo and t.logo != logo:
        t.logo = logo
    return t


def _fenetre(debut, fin):
    cle = os.getenv("FOOTBALL_DATA_KEY")
    r = httpx.get("https://api.football-data.org/v4/matches",
                  params={"dateFrom": debut.isoformat(), "dateTo": fin.isoformat(),
                          "competitions": CODES},
                  headers={"X-Auth-Token": cle}, timeout=30)
    r.raise_for_status()
    return r.json().get("matches", [])


def synchroniser():
    """Deux fenêtres : les 6 derniers jours (matchs terminés) et les 9 prochains."""
    if not cle_presente():
        return 0
    auj = datetime.now(timezone.utc).date()
    liste, erreurs = {}, []
    for debut, fin in ((auj - timedelta(days=6), auj), (auj, auj + timedelta(days=9))):
        try:
            for x in _fenetre(debut, fin):
                liste[x["id"]] = x
        except Exception as e:
            erreurs.append(e)
    if not liste and erreurs:
        raise erreurs[0]

    n = 0
    with SessionLocal() as db:
        for x in liste.values():
            comp = db.scalar(select(Competition).where(
                Competition.id_externe == x["competition"]["code"]))
            dom, ext = x.get("homeTeam") or {}, x.get("awayTeam") or {}
            nom_dom = dom.get("shortName") or dom.get("name")
            nom_ext = ext.get("shortName") or ext.get("name")
            if not comp or not nom_dom or not nom_ext:
                continue

            quand = (datetime.fromisoformat(x["utcDate"].replace("Z", "+00:00"))
                     .astimezone(FUSEAU).replace(tzinfo=None))
            statut, h, a, detail, tab_d, tab_e = lire_resultat(x)

            m = db.scalar(select(Match).where(Match.id_externe == str(x["id"])))
            if not m:
                m = Match(id_externe=str(x["id"]), competition_id=comp.id,
                          domicile_id=_equipe(db, nom_dom, dom.get("crest")).id,
                          exterieur_id=_equipe(db, nom_ext, ext.get("crest")).id,
                          date_match=quand)
                db.add(m)
            m.date_match = quand
            m.debut_utc = x["utcDate"]
            m.statut = statut
            m.score_dom, m.score_ext = h, a
            m.detail, m.tab_dom, m.tab_ext = detail, tab_d, tab_e
            m.journee = f"Journée {x['matchday']}" if x.get("matchday") else ""
            n += 1
        db.commit()
    return n
