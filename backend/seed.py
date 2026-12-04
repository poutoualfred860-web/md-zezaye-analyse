import os
from datetime import datetime, date, time
from sqlalchemy import select
from database import SessionLocal
from models import Competition, Team, Match, Prediction

COMPETITIONS = [
    ("laliga", "LaLiga", "Espagne", "🇪🇸", "football-data", "PD"),
    ("copa-del-rey", "Copa del Rey", "Espagne", "🇪🇸", "api-football", None),
    ("supercopa-espagne", "Supercopa de España", "Espagne", "🇪🇸", "api-football", None),
    ("bundesliga", "Bundesliga", "Allemagne", "🇩🇪", "football-data", "BL1"),
    ("dfb-pokal", "DFB-Pokal", "Allemagne", "🇩🇪", "api-football", None),
    ("supercoupe-allemagne", "Supercoupe d'Allemagne", "Allemagne", "🇩🇪", "api-football", None),
    ("premier-league", "Premier League", "Angleterre", "🏴", "football-data", "PL"),
    ("efl-cup", "EFL Cup", "Angleterre", "🏴", "api-football", None),
    ("fa-cup", "FA Cup", "Angleterre", "🏴", "api-football", None),
    ("serie-a", "Serie A", "Italie", "🇮🇹", "football-data", "SA"),
    ("coppa-italia", "Coppa Italia", "Italie", "🇮🇹", "api-football", None),
    ("ligue-1", "Ligue 1", "France", "🇫🇷", "football-data", "FL1"),
    ("champions-league", "UEFA Champions League", "Europe", "🇪🇺", "football-data", "CL"),
    ("europa-league", "UEFA Europa League", "Europe", "🇪🇺", "api-football", None),
]

# Matchs FICTIFS de démonstration (aucun score, aucun logo)
DEMO = [
    ("laliga", "Real Madrid", "FC Barcelone", 16, 0, "36e journée", 48, 27, 25, 65, 62, "2-1", 78,
     ["Real Madrid en forme à domicile", "Barça avec des absences importantes",
      "Match équilibré mais avantage pour Madrid"]),
    ("premier-league", "Manchester City", "Manchester United", 20, 30, "35e journée", 58, 22, 20, 70, 55, "3-1", 74,
     ["City domine les confrontations récentes", "United irrégulier à l'extérieur"]),
    ("ligue-1", "PSG", "Marseille", 21, 0, "33e journée", 62, 20, 18, 61, 58, "2-0", 81,
     ["PSG solide à domicile", "Marseille concède des buts en déplacement"]),
    ("bundesliga", "Bayern Munich", "Dortmund", 15, 30, "32e journée", 60, 19, 21, 78, 72, "3-1", 69,
     ["Les deux équipes marquent souvent", "Bayern plus constant sur la saison"]),
]


def _equipe(db, nom):
    t = db.scalar(select(Team).where(Team.nom == nom))
    if not t:
        t = Team(nom=nom)
        db.add(t)
        db.flush()
    return t


def seed():
    with SessionLocal() as db:
        if not db.scalar(select(Competition).limit(1)):
            for c in COMPETITIONS:
                db.add(Competition(code=c[0], nom=c[1], pays=c[2], drapeau=c[3],
                                   source=c[4], id_externe=c[5]))
            db.flush()

        # Les faux matchs ne sont créés que s'il n'y a PAS de clé football-data
        if not os.getenv("FOOTBALL_DATA_KEY") and not db.scalar(select(Match).limit(1)):
            for d in DEMO:
                comp = db.scalar(select(Competition).where(Competition.code == d[0]))
                m = Match(
                    competition_id=comp.id,
                    domicile_id=_equipe(db, d[1]).id,
                    exterieur_id=_equipe(db, d[2]).id,
                    date_match=datetime.combine(date.today(), time(d[3], d[4])),
                    journee=d[5],
                )
                m.prediction = Prediction(p1=d[6], pn=d[7], p2=d[8], over25=d[9],
                                          btts=d[10], score=d[11], confiance=d[12], points=d[13])
                db.add(m)
        db.commit()
