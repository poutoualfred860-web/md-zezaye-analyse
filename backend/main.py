from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta
from time import monotonic
from typing import Optional

import httpx
from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

import models
from analyse import analyser, prediction_rapide
from database import Base, engine, get_db
from live import ErreurLive, cle_live, detail_direct, infos_direct, test_cle
from pronostics import declencher, lire_pronostics
from pronostics import performance as performance_pronostics
import tickets_varies  # noqa: F401  (remplace la construction des tickets par la version variée)
from seed import seed
from stats_equipes import ErreurStats, stats_match
from stats_finales import stats_finales
from sync import cle_presente, synchroniser

derniere_sync = [0.0]


def sync_si_besoin():
    """Récupère les matchs réels, au maximum toutes les 5 minutes."""
    if not cle_presente():
        return
    if derniere_sync[0] and monotonic() - derniere_sync[0] < 300:
        return
    derniere_sync[0] = monotonic()
    try:
        synchroniser()
    except Exception as e:
        print("Synchronisation impossible :", e)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    seed()
    sync_si_besoin()
    declencher()
    yield


app = FastAPI(title="MD ZEZAYE ANALYSE API", version="1.1.0", lifespan=lifespan)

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
        "utc": m.debut_utc,
        "detail": m.detail,
        "tab_dom": m.tab_dom,
        "tab_ext": m.tab_ext,
        "demo": not cle_presente(),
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


def un_match_ou_404(db: Session, match_id: int):
    m = db.scalars(requete_matchs().where(models.Match.id == match_id)).unique().first()
    if not m:
        raise HTTPException(status_code=404, detail="Match introuvable")
    return m


@app.get("/")
def accueil():
    return {"app": "MD ZEZAYE ANALYSE", "statut": "ok",
            "donnees_reelles": cle_presente(), "direct_active": cle_live()}


@app.get("/sync")
def sync_manuelle():
    """Pour vérifier que ta clé football-data fonctionne."""
    if not cle_presente():
        return {"erreur": "Clé FOOTBALL_DATA_KEY absente sur Render"}
    try:
        return {"matchs_synchronises": synchroniser()}
    except Exception as e:
        return {"erreur": str(e)}


@app.get("/live/test")
def live_test():
    """Diagnostic du direct (ESPN)."""
    try:
        return test_cle()
    except ErreurLive as e:
        return {"erreur": str(e)}


@app.get("/live")
def direct(db: Session = Depends(get_db)):
    matchs_a_voir = db.scalars(
        requete_matchs().where(models.Match.statut != "TERMINE")).unique().all()
    try:
        return {"disponible": True, "matchs": infos_direct(matchs_a_voir)}
    except ErreurLive as e:
        return {"disponible": False, "matchs": {}, "raison": str(e)}
    except Exception:
        return {"disponible": False, "matchs": {}, "raison": "Direct illisible pour le moment."}


@app.get("/competitions")
def competitions(db: Session = Depends(get_db)):
    lignes = db.scalars(select(models.Competition).where(models.Competition.actif)).all()
    return [{"id": c.id, "code": c.code, "nom": c.nom, "pays": c.pays,
             "drapeau": c.drapeau, "source": c.source} for c in lignes]


@app.get("/matchs")
def matchs(jour: Optional[date] = None, db: Session = Depends(get_db)):
    sync_si_besoin()
    q = requete_matchs().order_by(models.Match.date_match)
    if jour:
        debut = datetime.combine(jour, time.min)
        q = q.where(models.Match.date_match >= debut,
                    models.Match.date_match < debut + timedelta(days=1))
    sortie = []
    for m in db.scalars(q).unique().all():
        d = vers_dict(m)
        if "p1" not in d and m.statut != "TERMINE":
            r = prediction_rapide(m)
            if r:
                d.update(r)
        sortie.append(d)
    return sortie


@app.get("/matchs/{match_id}/analyse")
def analyse_match(match_id: int, db: Session = Depends(get_db)):
    return analyser(un_match_ou_404(db, match_id))


@app.get("/matchs/{match_id}/stats")
def stats_du_match(match_id: int, db: Session = Depends(get_db)):
    m = un_match_ou_404(db, match_id)
    try:
        return stats_match(m)
    except ErreurStats as e:
        return {"disponible": False, "raison": str(e)}
    except Exception:
        return {"disponible": False, "raison": "Statistiques illisibles pour le moment."}


@app.get("/matchs/{match_id}/stats_finales")
def stats_finales_du_match(match_id: int, db: Session = Depends(get_db)):
    m = un_match_ou_404(db, match_id)
    try:
        return stats_finales(m)
    except ErreurStats as e:
        return {"disponible": False, "raison": str(e)}
    except Exception:
        return {"disponible": False, "raison": "Statistiques illisibles pour le moment."}


@app.get("/matchs/{match_id}/live")
def direct_du_match(match_id: int, db: Session = Depends(get_db)):
    m = un_match_ou_404(db, match_id)
    try:
        return detail_direct(m)
    except ErreurLive as e:
        return {"disponible": False, "raison": str(e)}
    except Exception:
        return {"disponible": False, "raison": "Direct illisible pour le moment."}


@app.get("/matchs/{match_id}/predictions")
def predictions_du_match(match_id: int, db: Session = Depends(get_db)):
    from predictions import ErreurPred, predire
    m = un_match_ou_404(db, match_id)
    try:
        return predire(m)
    except ErreurPred as e:
        return {"disponible": False, "raison": str(e)}
    except Exception as e:
        print("Prédictions impossibles :", e)
        return {"disponible": False, "raison": "Calcul impossible pour le moment."}


@app.get("/pronostics")
def pronostics(db: Session = Depends(get_db)):
    """PRONOSTICS MD ZEZAYE : sélections, tickets, état du calcul."""
    return lire_pronostics(db)


@app.get("/pronostics/performance")
def pronostics_performance(championnat: Optional[str] = None, db: Session = Depends(get_db)):
    """Taux de réussite par marché et par championnat."""
    return performance_pronostics(db, championnat)


@app.get("/pronostics/recalculer")
def pronostics_recalculer():
    """Relance le calcul (au plus une fois toutes les 10 minutes)."""
    return {"lance": declencher(force=True)}


@app.get("/logo")
def logo_equipe(u: str):
    """Relaie un écusson (pour l'affiche des tickets) : uniquement la source des logos de l'application."""
    from urllib.parse import urlparse
    if urlparse(u).hostname != "crests.football-data.org":
        raise HTTPException(status_code=400, detail="Source de logo non autorisée")
    try:
        r = httpx.get(u, timeout=15, follow_redirects=True)
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Logo injoignable")
    if r.status_code != 200:
        raise HTTPException(status_code=404, detail="Logo introuvable")
    return Response(content=r.content, media_type=r.headers.get("content-type", "image/png"),
                    headers={"Cache-Control": "public, max-age=604800"})


@app.get("/analyse/perso")
def analyse_personnalisee(match_id: int, categorie: str, marche: str = "total", periode: str = "match",
                          option: str = "", seuil: Optional[float] = None, sens: str = "plus",
                          db: Session = Depends(get_db)):
    """ANALYSE PERSONNALISÉE : analyse d'un marché choisi par l'utilisateur."""
    from analyse_perso import ErreurAnalyse, analyser_perso
    m = un_match_ou_404(db, match_id)
    try:
        return analyser_perso(m, categorie, marche, periode, option, seuil, sens)
    except ErreurAnalyse as e:
        return {"disponible": False, "raison": str(e)}
    except Exception as e:
        print("Analyse personnalisée impossible :", e)
        return {"disponible": False, "raison": "Calcul impossible pour le moment."}


@app.get("/matchs/{match_id}")
def un_match(match_id: int, db: Session = Depends(get_db)):
    return vers_dict(un_match_ou_404(db, match_id))
