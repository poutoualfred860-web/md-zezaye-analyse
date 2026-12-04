import os
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select

from database import SessionLocal
from models import Competition, Team, Match

FUSEAU = ZoneInfo(os.getenv("TIMEZONE", "Europe/Paris"))
CODES = "PD,BL1,PL,SA,FL1,CL"

STATUTS = {
    "SCHEDULED": "A_VENIR", "TIMED": "A_VENIR",
    "IN_PLAY": "EN_DIRECT", "PAUSED": "EN_DIRECT", "LIVE": "EN_DIRECT",
    "FINISHED": "TERMINE", "AWARDED": "TERMINE",
    "POSTPONED": "REPORTE", "SUSPENDED": "REPORTE", "CANCELLED": "REPORTE",
}


def cle_presente():
    return bool(os.getenv("FOOTBALL_DATA_KEY"))


def _equipe(db, nom, logo):
    t = db.scalar(select(Team).where(Team.nom == nom))
    if not t:
        t = Team(nom=nom, logo=logo)
        db.add(t)
        db.flush()
    elif logo and t.logo != logo:
        t.logo = logo
    return t


def synchroniser():
    cle = os.getenv("FOOTBALL_DATA_KEY")
    if not cle:
        return 0
    auj = datetime.now(timezone.utc).date()
    params = {
        "dateFrom": (auj - timedelta(days=1)).isoformat(),
        "dateTo": (auj + timedelta(days=7)).isoformat(),
        "competitions": CODES,
    }
    r = httpx.get("https://api.football-data.org/v4/matches", params=params,
                  headers={"X-Auth-Token": cle}, timeout=30)
    r.raise_for_status()

    n = 0
    with SessionLocal() as db:
        for x in r.json().get("matches", []):
            comp = db.scalar(select(Competition).where(
                Competition.id_externe == x["competition"]["code"]))
            dom, ext = x.get("homeTeam") or {}, x.get("awayTeam") or {}
            nom_dom = dom.get("shortName") or dom.get("name")
            nom_ext = ext.get("shortName") or ext.get("name")
            if not comp or not nom_dom or not nom_ext:
                continue

            quand = (datetime.fromisoformat(x["utcDate"].replace("Z", "+00:00"))
                     .astimezone(FUSEAU).replace(tzinfo=None))
            ft = (x.get("score") or {}).get("fullTime") or {}

            m = db.scalar(select(Match).where(Match.id_externe == str(x["id"])))
            if not m:
                m = Match(id_externe=str(x["id"]), competition_id=comp.id,
                          domicile_id=_equipe(db, nom_dom, dom.get("crest")).id,
                          exterieur_id=_equipe(db, nom_ext, ext.get("crest")).id,
                          date_match=quand)
                db.add(m)
            m.date_match = quand
            m.statut = STATUTS.get(x.get("status"), "A_VENIR")
            m.score_dom = ft.get("home")
            m.score_ext = ft.get("away")
            m.journee = f"Journée {x['matchday']}" if x.get("matchday") else ""
            n += 1
        db.commit()
    return n
