"""Tickets variés : MD ZEZAYE mélange les types de paris pour éviter que toutes les sélections
soient identiques (par exemple « plus de 1,5 but » sur tous les matchs).
Principe : on choisit les sélections une par une ; chaque fois qu'un type de pari est déjà dans
le ticket, il perd des points pour le choix suivant. Un ticket n'est jamais rempli artificiellement."""
from collections import Counter

import pronostics as PR

FAMILLES_TICKET_VARIEES = {"resultat", "buts", "btts", "COR", "JAU"}
PENALITE_MARCHE = 0.80      # même pari (ex. « plus de 1,5 buts ») déjà présent dans le ticket
PENALITE_FAMILLE = 0.90     # même famille de pari (résultat, buts, corners...) déjà présente


def construire_tickets_varies(par_match):
    candidats = {}
    for mid, picks in par_match.items():
        elig = [p for p in picks if p.recommande and p.confiance in ("Moyen", "Élevé")
                and p.proba >= PR.SEUIL_TICKET and PR.fam_excl(p.marche) in FAMILLES_TICKET_VARIEES]
        if elig:
            candidats[mid] = elig
    ordre, par_marche, par_famille = [], Counter(), Counter()
    restants = dict(candidats)
    while restants and len(ordre) < 5:
        meilleur = None
        for mid, picks in restants.items():
            for p in picks:
                s = (PR.score_pick(p) * PENALITE_MARCHE ** par_marche[p.famille]
                     * PENALITE_FAMILLE ** par_famille[PR.fam_excl(p.marche)])
                if meilleur is None or s > meilleur[0]:
                    meilleur = (s, p, mid)
        _, p, mid = meilleur
        ordre.append((p, mid))
        par_marche[p.famille] += 1
        par_famille[PR.fam_excl(p.marche)] += 1
        del restants[mid]
    res = []
    for n in (3, 4, 5):
        if len(ordre) >= n:
            sel = ordre[:n]
            prod = 1.0
            for p, _ in sel:
                prod *= p.proba / 100
            res.append({"taille": n, "disponible": True, "sel": sel,
                        "proba_combinee": round(prod * 100, 1)})
        else:
            res.append({"taille": n, "disponible": False,
                        "raison": (f"Données insuffisantes : {len(candidats)} match(s) avec une sélection fiable "
                                   f"sur {n} nécessaires (probabilité d'au moins {PR.SEUIL_TICKET:.0f} % et "
                                   f"confiance Moyenne ou Élevée). Aucun ticket n'est rempli artificiellement.")})
    return res


# Remplace la construction des tickets du module pronostics (appelée par son nom à chaque lecture)
PR.construire_tickets = construire_tickets_varies
