from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

import models
from database import Base, engine, get_db
from seed import seed


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    seed()
    yield


app = FastAPI(title="MD ZEZAYE ANALYSE API", version="0.2.0", lifespan=lifespan)

app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["GET"], allow_headers=["*"])


def vers_dict(m: models.Match) -> dict:
    d = {
        "id": m.id,
        "comp": m.competition.nom,
        "pays": m.competition.drapeau,
        "date": m.date_match.date().isoformat(),
        "heure": m.date_match.strftime("%H:%M"),
        "dom": m.domicile.nom,
        "ext": m.exterieur.nom,
        "dom_logo": m.domicile.logo,
        "ext_logo": m.exterieur.logo,
        "journee": m.journee,
        "statut": m.statut,
        "score_dom": m.score_dom,
        "score_ext": m.score_ext,
    }
    p = m.prediction
    if p:
        d.update({"p1": p.p1, "pn": p.pn, "p2": p.p2, "over25": p.over25,
                  "btts": p.btts, "score": p.score, "confiance": p.confiance,
                  "points": p.points})
    return d


def requete_matchs():
    return select(models.Match).options(
        joinedload(models.Match.competition),
        joinedload(models.Match.domicile),
        joinedload(models.Match.exterieur),
        joinedload(models.Match.prediction),
    )


@app.get("/")
def accueil():
    return {"app": "MD ZEZAYE ANALYSE", "statut": "ok"}


@app.get("/competitions")
def competitions(db: Session = Depends(get_db)):
    lignes = db.scalars(select(models.Competition).where(models.Competition.actif)).all()
    return [{"id": c.id, "code": c.code, "nom": c.nom, "pays": c.pays,
             "drapeau": c.drapeau, "source": c.source} for c in lignes]


@app.get("/matchs")
def matchs(jour: Optional[date] = None, db: Session = Depends(get_db)):
    q = requete_matchs().order_by(models.Match.date_match)
    if jour:
        debut = datetime.combine(jour, time.min)
        q = q.where(models.Match.date_match >= debut,
                    models.Match.date_match < debut + timedelta(days=1))
    return [vers_dict(m) for m in db.scalars(q).unique().all()]


@app.get("/matchs/{match_id}")
def un_match(match_id: int, db: Session = Depends(get_db)):
    m = db.scalars(requete_matchs().where(models.Match.id == match_id)).unique().first()
    if not m:
        raise HTTPException(status_code=404, detail="Match introuvable")
    return vers_dict(m)
