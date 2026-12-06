"""Statistiques finales d'un match terminé (football-data.co.uk, 5 championnats)."""
from stats_equipes import ErreurStats, FICHIERS, _charger, _norm, _trouver

LIGNES = [("Tirs", "HS", "AS"), ("Tirs cadrés", "HST", "AST"), ("Corners", "HC", "AC"),
          ("Fautes", "HF", "AF"), ("Cartons jaunes", "HY", "AY"), ("Cartons rouges", "HR", "AR")]


def stats_finales(m):
    f = FICHIERS.get(m.competition.id_externe)
    if not f:
        raise ErreurStats("Statistiques finales non disponibles pour cette compétition.")
    matchs = _charger(f)
    noms = {}
    for x in matchs:
        for k in ("dom", "ext"):
            noms[_norm(x[k])] = x[k]
    nd = _trouver(noms, m.domicile.nom)
    ne = _trouver(noms, m.exterieur.nom)
    if not nd or not ne:
        raise ErreurStats("Équipe introuvable dans la source des statistiques.")
    for x in matchs:
        if x["dom"] == nd and x["ext"] == ne:
            return {"disponible": True, "source": "football-data.co.uk",
                    "lignes": [{"label": lib, "dom": x[h], "ext": x[a]} for lib, h, a in LIGNES]}
    raise ErreurStats("Statistiques de ce match pas encore publiées "
                      "(la source est mise à jour environ une fois par semaine).")
