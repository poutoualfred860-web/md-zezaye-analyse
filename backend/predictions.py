"""Moteur de prédiction MD ZEZAYE : Poisson bayésien, Dixon-Coles, Elo,
historique, régression logistique, indice de tirs et mise à jour en direct.
Rien n'est inventé : ce qui manque est signalé comme indisponible."""
import csv
import math
import re
import threading
import time
from collections import defaultdict
from datetime import date, datetime

import httpx

from stats_equipes import FICHIERS, _norm, _trouver, saison

BASE = "https://www.football-data.co.uk/mmz4281"
NB_SAISONS = 3
XI = 0.0019          # décroissance par jour (les matchs récents comptent plus)
ALPHA = 5.0          # force de l'a priori bayésien
HA_ELO = 65.0
K_ELO = 20.0
N = 10               # buts maximum par équipe dans les grilles
OPT = {"tirs": ("HS", "AS"), "cadres": ("HST", "AST"),
       "fautes": ("HF", "AF"), "hj": ("HO", "AO")}
STATS_MARCHES = [("tirs", "Tirs totaux", 2.0), ("cadres", "Tirs cadrés totaux", 1.0),
                 ("fautes", "Fautes totales", 2.0), ("hj", "Hors-jeu totaux", 1.0),
                 ("arrets", "Arrêts des gardiens (total)", 1.0)]
_cache = {}
_pred_cache = {}
_verrous = defaultdict(threading.Lock)


class ErreurPred(Exception):
    pass


def fr(x, d=2):
    return f"{x:.{d}f}".replace(".", ",")


# ---------- Lecture des données ----------
def _date(s):
    for f in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s.strip(), f).date()
        except ValueError:
            pass
    raise ValueError("date")


def _lire(fichier, annee):
    code = f"{annee % 100:02d}{(annee + 1) % 100:02d}"
    try:
        r = httpx.get(f"{BASE}/{code}/{fichier}.csv", timeout=30, follow_redirects=True)
    except httpx.HTTPError:
        return []
    if r.status_code != 200:
        return []
    texte = r.content.decode("utf-8-sig", errors="replace")
    out = []
    for row in csv.DictReader(texte.splitlines()):
        try:
            m = {"date": _date(row["Date"]), "dom": row["HomeTeam"], "ext": row["AwayTeam"],
                 "bd": int(row["FTHG"]), "be": int(row["FTAG"])}
        except (KeyError, ValueError, TypeError, AttributeError):
            continue
        for cle, (h, a) in OPT.items():
            try:
                m[cle] = (int(row[h]), int(row[a]))
            except (KeyError, ValueError, TypeError):
                pass
        try:
            m["mt"] = (int(row["HTHG"]), int(row["HTAG"]))
        except (KeyError, ValueError, TypeError):
            pass
        out.append(m)
    return out


# ---------- Poisson, Dixon-Coles ----------
def _pois(l, n=N):
    return [math.exp(-l) * l ** k / math.factorial(k) for k in range(n)]


def _tau(x, y, lh, la, r):
    if x == 0 and y == 0:
        return 1 - lh * la * r
    if x == 0 and y == 1:
        return 1 + lh * r
    if x == 1 and y == 0:
        return 1 + la * r
    if x == 1 and y == 1:
        return 1 - r
    return 1.0


def _grille(lh, la, r=0.0):
    ph, pa = _pois(lh), _pois(la)
    g = [[ph[i] * pa[j] * _tau(i, j, lh, la, r) for j in range(N)] for i in range(N)]
    s = sum(map(sum, g))
    return [[v / s for v in ligne] for ligne in g]


def _grille_simple(lh, la, n):
    ph, pa = _pois(lh, n), _pois(la, n)
    return [[ph[i] * pa[j] for j in range(n)] for i in range(n)]


def _ajuster(matchs, ref, xi, alpha, val, iterations):
    """Forces d'attaque et de défense (posterior Gamma-Poisson, pondéré par l'ancienneté)."""
    lignes = []
    for m in matchs:
        v = val(m)
        if v is None:
            continue
        lignes.append((m["dom"], m["ext"], v[0], v[1], math.exp(-xi * (ref - m["date"]).days)))
    if len(lignes) < 100:
        return None
    equipes = {l[0] for l in lignes} | {l[1] for l in lignes}
    sw = sum(l[4] for l in lignes)
    mu0 = sum(l[4] * (l[2] + l[3]) for l in lignes) / (2 * sw)
    att = {t: 1.0 for t in equipes}
    dfn = dict(att)
    gamma = 1.2
    for _ in range(iterations):
        gamma = (sum(l[4] * l[2] for l in lignes)
                 / sum(l[4] * mu0 * att[l[0]] * dfn[l[1]] for l in lignes))
        na, da = defaultdict(float), defaultdict(float)
        nd, dd = defaultdict(float), defaultdict(float)
        for h, a, x, y, w in lignes:
            na[h] += w * x
            da[h] += w * mu0 * dfn[a] * gamma
            na[a] += w * y
            da[a] += w * mu0 * dfn[h]
            nd[a] += w * x
            dd[a] += w * mu0 * att[h] * gamma
            nd[h] += w * y
            dd[h] += w * mu0 * att[a]
        att = {t: (alpha + na[t]) / (alpha + da[t]) for t in equipes}
        dfn = {t: (alpha + nd[t]) / (alpha + dd[t]) for t in equipes}
        moy = sum(att.values()) / len(att)
        att = {t: v / moy for t, v in att.items()}
        dfn = {t: v * moy for t, v in dfn.items()}
    return {"mu0": mu0, "gamma": gamma, "att": att, "dfn": dfn, "lignes": lignes}


def _lam(p, h, a):
    lh = p["mu0"] * p["att"].get(h, 1.0) * p["dfn"].get(a, 1.0) * p["gamma"]
    la = p["mu0"] * p["att"].get(a, 1.0) * p["dfn"].get(h, 1.0)
    return min(max(lh, 0.2), 4.5), min(max(la, 0.2), 4.5)


def _rho(p):
    bas = []
    for h, a, x, y, w in p["lignes"]:
        if x <= 1 and y <= 1:
            lh, la = _lam(p, h, a)
            bas.append((x, y, lh, la, w))
    meilleur, score = 0.0, None
    for k in range(-15, 11):
        r = k / 100
        ll, ok = 0.0, True
        for x, y, lh, la, w in bas:
            t = _tau(x, y, lh, la, r)
            if t <= 0:
                ok = False
                break
            ll += w * math.log(t)
        if ok and (score is None or ll > score):
            meilleur, score = r, ll
    return meilleur


def _xgp(m, i):
    """Indice de tirs (PAS du xG) : coefficients approximatifs."""
    c, t = m["cadres"][i], m["tirs"][i]
    return 0.30 * c + 0.03 * max(t - c, 0)


# ---------- Elo et apprentissage automatique ----------
def _forme5(h):
    d = h[-5:]
    return sum(p for p, _ in d) / len(d), sum(g for _, g in d) / len(d)


def _elo_forme(matchs):
    elo = defaultdict(lambda: 1500.0)
    hist = defaultdict(list)
    exemples = []
    for m in matchs:
        h, a = m["dom"], m["ext"]
        if len(hist[h]) >= 5 and len(hist[a]) >= 5:
            fh, fa = _forme5(hist[h]), _forme5(hist[a])
            y = 0 if m["bd"] > m["be"] else (1 if m["bd"] == m["be"] else 2)
            exemples.append(([(elo[h] - elo[a]) / 100.0, fh[0] - fa[0], fh[1] - fa[1]], y))
        e = 1 / (1 + 10 ** (-(elo[h] + HA_ELO - elo[a]) / 400))
        s = 1.0 if m["bd"] > m["be"] else (0.5 if m["bd"] == m["be"] else 0.0)
        gd = abs(m["bd"] - m["be"])
        k = K_ELO * (1 if gd <= 1 else (11 + gd) / 8)
        elo[h] += k * (s - e)
        elo[a] -= k * (s - e)
        pts = 3 if s == 1.0 else (1 if s == 0.5 else 0)
        hist[h].append((pts, m["bd"] - m["be"]))
        hist[a].append(({3: 0, 1: 1, 0: 3}[pts], m["be"] - m["bd"]))
    return dict(elo), dict(hist), exemples


def _elo_1x2(ed, ee, d0):
    e = 1 / (1 + 10 ** (-(ed + HA_ELO - ee) / 400))
    pd = d0 * (1 - 0.55 * abs(2 * e - 1))
    p1, p2 = max(e - pd / 2, 0.02), max(1 - e - pd / 2, 0.02)
    s = p1 + pd + p2
    return [p1 / s, pd / s, p2 / s]


def _softmax(z):
    mx = max(z)
    e = [math.exp(v - mx) for v in z]
    s = sum(e)
    return [v / s for v in e]


def _proba_ml(W, x):
    return _softmax([sum(W[c][j] * x[j] for j in range(3)) + W[c][3] for c in range(3)])


def _entrainer(ex, epoques=80, lr=0.5):
    W = [[0.0] * 4 for _ in range(3)]
    n = len(ex)
    for _ in range(epoques):
        G = [[0.0] * 4 for _ in range(3)]
        for x, y in ex:
            p = _proba_ml(W, x)
            for c in range(3):
                err = p[c] - (1.0 if c == y else 0.0)
                G[c][0] += err * x[0]
                G[c][1] += err * x[1]
                G[c][2] += err * x[2]
                G[c][3] += err
        for c in range(3):
            for j in range(4):
                W[c][j] -= lr * G[c][j] / n
    return W


def _ml(exemples):
    if len(exemples) < 250:
        return None
    coupe = int(len(exemples) * 0.85)
    train, test = exemples[:coupe], exemples[coupe:]
    W = _entrainer(train)
    ll, ok = 0.0, 0
    for x, y in test:
        p = _proba_ml(W, x)
        ll -= math.log(max(p[y], 1e-9))
        ok += 1 if p.index(max(p)) == y else 0
    freq = [sum(1 for _, y in train if y == c) / len(train) for c in range(3)]
    base = -sum(math.log(max(freq[y], 1e-9)) for _, y in test) / len(test)
    return {"W": W, "n_train": len(train), "n_test": len(test),
            "precision": round(100 * ok / len(test), 1),
            "logloss": round(ll / len(test), 3), "logloss_base": round(base, 3)}


# ---------- Historique ----------
def _taux_lieu(matchs, equipe, lieu, n=20):
    res = [m for m in matchs if m[lieu] == equipe][-n:]
    if len(res) < 5:
        return None
    if lieu == "dom":
        w = sum(1 for m in res if m["bd"] > m["be"])
        l = sum(1 for m in res if m["bd"] < m["be"])
    else:
        w = sum(1 for m in res if m["be"] > m["bd"])
        l = sum(1 for m in res if m["be"] < m["bd"])
    return w / len(res), (len(res) - w - l) / len(res), l / len(res)


def _taux_buts(matchs, h, a, n=30):
    taux = []
    for t in (h, a):
        res = [m for m in matchs if t in (m["dom"], m["ext"])][-n:]
        if len(res) < 10:
            return None
        taux.append((sum(1 for m in res if m["bd"] + m["be"] > 2) / len(res),
                     sum(1 for m in res if m["bd"] > 0 and m["be"] > 0) / len(res)))
    return {"o25": (taux[0][0] + taux[1][0]) / 2, "btts": (taux[0][1] + taux[1][1]) / 2}


# ---------- Modèle de ligue (calculé une fois, gardé 12 h) ----------
def modele_ligue(code):
    with _verrous[code]:
        c = _cache.get(code)
        if c and time.time() - c["t"] < 43200:
            return c
        fichier = FICHIERS[code]
        y = saison()
        matchs = []
        for an in range(y - NB_SAISONS + 1, y + 1):
            matchs += _lire(fichier, an)
        matchs.sort(key=lambda m: m["date"])
        if len(matchs) < 200:
            raise ErreurPred("Historique insuffisant pour cette compétition.")
        ref = date.today()
        for m in matchs:
            if "cadres" in m:
                m["arrets"] = (max(m["cadres"][1] - m["be"], 0), max(m["cadres"][0] - m["bd"], 0))
        buts = lambda m: (m["bd"], m["be"])
        dc = _ajuster(matchs, ref, XI, ALPHA, buts, 20)
        if not dc:
            raise ErreurPred("Historique insuffisant pour ajuster le modèle.")
        rho = _rho(dc)
        pl = _ajuster(matchs, ref, 0.0, 2.0, buts, 15)
        proxy = lambda m: (_xgp(m, 0), _xgp(m, 1)) if "cadres" in m and "tirs" in m else None
        px = _ajuster(matchs, ref, XI, ALPHA, proxy, 15)
        elo, hist, exemples = _elo_forme(matchs)
        nbm = len(matchs)
        avec_mt = [m for m in matchs if "mt" in m]
        s1 = 0.45
        if avec_mt:
            total = sum(m["bd"] + m["be"] for m in avec_mt)
            if total:
                s1 = sum(sum(m["mt"]) for m in avec_mt) / total
        noms, nb = {}, defaultdict(int)
        for m in matchs:
            for k in ("dom", "ext"):
                noms[_norm(m[k])] = m[k]
                nb[m[k]] += 1
        sigma = {}
        for cle in ("tirs", "cadres", "fautes", "hj", "arrets"):
            tot = [sum(m[cle]) for m in matchs if cle in m]
            if len(tot) >= 100:
                mu = sum(tot) / len(tot)
                sigma[cle] = math.sqrt(sum((v - mu) ** 2 for v in tot) / len(tot))
        c = {"t": time.time(), "matchs": matchs, "dc": dc, "rho": rho, "pl": pl, "px": px,
             "elo": elo, "hist": hist, "ml": _ml(exemples),
             "d0": sum(1 for m in matchs if m["bd"] == m["be"]) / nbm,
             "s1": s1, "noms": noms, "nb": dict(nb),
             "moy_tot": sum(m["bd"] + m["be"] for m in matchs) / nbm, "sigma": sigma}
        _cache[code] = c
        return c


# ---------- Outils sur les grilles ----------
def _res(G):
    p1 = sum(G[i][j] for i in range(N) for j in range(N) if i > j)
    pn = sum(G[i][i] for i in range(N))
    return p1, pn, 1 - p1 - pn


def _plus(G, k):
    return sum(G[i][j] for i in range(N) for j in range(N) if i + j > k)


def _btts(G):
    return sum(G[i][j] for i in range(1, N) for j in range(1, N))


def _niveau(vs, qualite, plafond=None):
    accord = max(0.0, 1 - (max(vs) - min(vs)) / 0.15)
    score = 0.5 * qualite + 0.5 * accord
    niv = 2 if score >= 0.75 else (1 if score >= 0.5 else 0)
    if plafond is not None:
        niv = min(niv, plafond)
    return ["Faible", "Moyen", "Élevé"][niv], round(score * 100)


# ---------- Explications ----------
def _faits(c):
    nd, ne = c["nd"], c["ne"]
    adv = c["lh"] - c["la"]
    f = [(1 if adv > 0.15 else (-1 if adv < -0.15 else 0),
          f"Buts attendus : {nd} {fr(c['lh'])} – {ne} {fr(c['la'])}")]
    e = c["elo"]
    f.append((1 if e > 40 else (-1 if e < -40 else 0),
              f"Classement Elo : écart de {e:+.0f} points (positif = avantage {nd}, terrain inclus)"))
    if c["ppg_d"] is not None and c["ppg_e"] is not None:
        d = c["ppg_d"] - c["ppg_e"]
        f.append((1 if d > 0.4 else (-1 if d < -0.4 else 0),
                  f"Forme sur 5 matchs : {nd} {fr(c['ppg_d'], 1)} pt/match, {ne} {fr(c['ppg_e'], 1)}"))
    f.append((1, f"{nd} joue à domicile (avantage du terrain)"))
    return f


def _raisons(typ, c, seuil, vs):
    fav, dfv = [], []
    tot = c["lh"] + c["la"]
    if typ in ("h", "a", "1x", "x2"):
        sens = 1 if typ in ("h", "1x") else -1
        for d, txt in _faits(c):
            if d * sens > 0:
                fav.append(txt)
            elif d * sens < 0:
                dfv.append(txt)
            elif typ in ("1x", "x2"):
                fav.append(txt + " (équilibre : le nul est couvert)")
    elif typ == "d":
        for d, txt in _faits(c):
            (fav if d == 0 else dfv).append(txt)
    elif typ == "12":
        for d, txt in _faits(c):
            (fav if d != 0 else dfv).append(txt)
    elif typ in ("over", "under"):
        s = 1 if typ == "over" else -1
        txt = f"Total de buts attendu : {fr(tot)} pour un seuil de {fr(seuil, 1)}"
        if s * (tot - seuil) > 0.2:
            fav.append(txt)
        elif s * (tot - seuil) < -0.2:
            dfv.append(txt)
        txt = f"Moyenne de la ligue : {fr(c['moy_tot'])} buts par match"
        if s * (tot - c["moy_tot"]) > 0.2:
            fav.append(txt + " (le match est attendu plus " + ("ouvert)" if typ == "over" else "fermé)"))
        elif s * (tot - c["moy_tot"]) < -0.2:
            dfv.append(txt + " (le match est attendu plus " + ("fermé)" if typ == "over" else "ouvert)"))
    elif typ in ("btts", "nobtts"):
        faible = min(c["lh"], c["la"]) < 0.9
        txt = f"Buts attendus : {c['nd']} {fr(c['lh'])} – {c['ne']} {fr(c['la'])}"
        if (typ == "btts") != faible:
            fav.append(txt)
        else:
            dfv.append(txt)
    elif typ in ("une", "eq_d", "eq_e"):
        v = tot if typ == "une" else (c["lh"] if typ == "eq_d" else c["la"])
        seuil_v = 1.8 if typ == "une" else 1.1
        (fav if v >= seuil_v else dfv).append(f"Buts attendus : {fr(v)}")
    elif typ == "score":
        fav.append(f"Cohérent avec les buts attendus ({fr(c['lh'])} – {fr(c['la'])})")
        dfv.append("De nombreux scores sont possibles : chacun reste peu probable")
    elif typ == "mt":
        fav.append(f"Environ {c['s1'] * 100:.0f} % des buts tombent en première période dans cette ligue")
        dfv.append("Une mi-temps est courte : le hasard y pèse davantage")
    ris = ["Absences, suspensions, compositions et météo ne sont pas pris en compte.",
           "Aucune probabilité n'est une certitude : un seul match reste très aléatoire."]
    mini = min(c["n_d"], c["n_e"])
    if mini < 40:
        ris.append(f"Historique limité ({mini} matchs sur 3 saisons) pour au moins une équipe.")
    ecart = max(vs) - min(vs)
    if ecart > 0.10:
        ris.append(f"Les méthodes divergent (écart de {ecart * 100:.0f} points).")
    return fav[:3], dfv[:3], ris


def _explication(typ, c, seuil):
    fus = ("Fusion de plusieurs méthodes (grille de scores Dixon-Coles, Elo, apprentissage "
           "automatique, statistiques historiques), puis recalage de la grille de scores.")
    if typ in ("h", "a", "d", "1x", "x2", "12"):
        return fus + f" Buts attendus : {fr(c['lh'])} – {fr(c['la'])}."
    if typ in ("over", "under"):
        sens = "au-dessus" if typ == "over" else "en dessous"
        return (f"Somme des probabilités des scores {sens} du seuil de {fr(seuil, 1)} buts dans la "
                f"grille recalée (total attendu : {fr(c['lh'] + c['la'])}).")
    if typ in ("btts", "nobtts", "une", "eq_d", "eq_e"):
        return f"Calculé dans la grille de scores recalée (buts attendus {fr(c['lh'])} – {fr(c['la'])})."
    if typ == "score":
        return "Probabilité de scores précis dans la grille recalée : elle reste faible même pour le plus probable."
    if typ == "mt":
        return (f"Modèle par mi-temps ({c['s1'] * 100:.0f} % des buts en première période dans cette ligue), "
                "recalé sur la fusion des méthodes pour le résultat final.")
    return ""


# ---------- Statistiques (tirs, fautes, arrêts...) ----------
def _phi(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def _moy_ponderee(c, cle, equipe, lieu):
    ref = date.today()
    sp = sc = sw = 0.0
    n = 0
    i = 0 if lieu == "dom" else 1
    for m in c["matchs"]:
        if cle not in m or m[lieu] != equipe:
            continue
        w = math.exp(-XI * (ref - m["date"]).days)
        sp += w * m[cle][i]
        sc += w * m[cle][1 - i]
        sw += w
        n += 1
    if n < 6:
        return None
    return sp / sw, sc / sw, n


def _marche_stat(c, cle, nom, eh, ea, pas):
    indispo = {"id": cle, "nom": nom, "proba": None, "indisponible": True,
               "explication": "Non disponible : la source gratuite ne fournit pas cette statistique."}
    if cle not in c["sigma"]:
        return indispo
    dh, da = _moy_ponderee(c, cle, eh, "dom"), _moy_ponderee(c, cle, ea, "ext")
    if not dh or not da:
        return indispo
    mh, ma = (dh[0] + da[1]) / 2, (da[0] + dh[1]) / 2
    tot, n = mh + ma, min(dh[2], da[2])
    sig = max(c["sigma"][cle], 0.5)
    centre = math.floor(tot) + 0.5
    lignes = [l for l in (centre - pas, centre, centre + pas) if l > 0]
    autres = [{"ligne": l, "proba": round(100 * (1 - _phi((l - tot) / sig)), 1)} for l in lignes]
    p = 1 - _phi((centre - tot) / sig)
    fav, dfv = [], []
    (fav if tot > centre else dfv).append(
        f"Total attendu : {fr(tot, 1)} (domicile {fr(mh, 1)}, extérieur {fr(ma, 1)}) pour une ligne de {fr(centre, 1)}")
    expl = ("Moyennes pondérées par l'ancienneté de chaque équipe (ce qu'elle produit et ce que son adversaire "
            "concède), puis approximation par une loi normale.")
    if cle == "arrets":
        expl += " Arrêts estimés = tirs cadrés subis moins buts encaissés."
    return {"id": cle, "nom": f"{nom} : plus de {fr(centre, 1)}", "proba": round(100 * p, 1),
            "confiance": "Moyen" if n >= 20 else "Faible", "indice": min(90, n * 3),
            "explication": expl, "lignes": autres,
            "valeurs": {"dom": round(mh, 1), "ext": round(ma, 1), "total": round(tot, 1)},
            "favorables": fav, "defavorables": dfv,
            "risques": ["Cette statistique varie beaucoup d'un match à l'autre.",
                        "Le style de jeu, les cartons et le scénario du match peuvent tout changer."]}


# ---------- Construction des prédictions d'un match ----------
def _construire(m, c, eh, ea):
    nd, ne = m.domicile.nom, m.exterieur.nom
    dc, pl, px = c["dc"], c["pl"], c["px"]
    l1 = _lam(dc, eh, ea)
    l2 = _lam(pl, eh, ea) if pl else l1
    if px:
        ech = dc["mu0"] / px["mu0"]
        l3 = tuple(min(max(v * ech, 0.2), 4.5) for v in _lam(px, eh, ea))
    else:
        l3 = l1
    lh = 0.65 * l1[0] + 0.20 * l2[0] + 0.15 * l3[0]
    la = 0.65 * l1[1] + 0.20 * l2[1] + 0.15 * l3[1]
    rho = c["rho"]
    G0, Gp, Gx = _grille(l1[0], l1[1], rho), _grille(l2[0], l2[1]), _grille(l3[0], l3[1])
    Gf0 = _grille(lh, la, rho)
    V = [G0, Gp, Gx]

    elo, hist = c["elo"], c["hist"]
    ed, ee = elo.get(eh, 1500.0), elo.get(ea, 1500.0)
    pe = _elo_1x2(ed, ee, c["d0"])
    hh, hx = hist.get(eh, []), hist.get(ea, [])
    fd = _forme5(hh) if len(hh) >= 5 else None
    fe = _forme5(hx) if len(hx) >= 5 else None
    pm = None
    if c["ml"] and fd and fe:
        pm = _proba_ml(c["ml"]["W"], [(ed - ee) / 100.0, fd[0] - fe[0], fd[1] - fe[1]])
    th, ta = _taux_lieu(c["matchs"], eh, "dom"), _taux_lieu(c["matchs"], ea, "ext")
    ph = None
    if th and ta:
        brut = [(th[0] + ta[2]) / 2, (th[1] + ta[1]) / 2, (th[2] + ta[0]) / 2]
        s = sum(brut)
        ph = [v / s for v in brut]
    tb = _taux_buts(c["matchs"], eh, ea)

    # Fusion des méthodes puis recalage de la grille
    gf = _res(Gf0)
    comp = [(0.40, gf), (0.15, pe)]
    if pm:
        comp.append((0.25, pm))
    if ph:
        comp.append((0.20, ph))
    sw = sum(w for w, _ in comp)
    fus = [sum(w * v[i] for w, v in comp) / sw for i in range(3)]
    fac = [fus[i] / max(gf[i], 1e-9) for i in range(3)]
    Gf = [[Gf0[i][j] * fac[0 if i > j else (1 if i == j else 2)] for j in range(N)] for i in range(N)]
    P1, PN, P2 = _res(Gf)

    ctx = {"nd": nd, "ne": ne, "lh": lh, "la": la, "elo": ed - ee + HA_ELO,
           "ppg_d": fd[0] if fd else None, "ppg_e": fe[0] if fe else None,
           "n_d": c["nb"].get(eh, 0), "n_e": c["nb"].get(ea, 0),
           "moy_tot": c["moy_tot"], "s1": c["s1"]}
    qualite = min(1.0, min(ctx["n_d"], ctx["n_e"]) / 60)

    def sur(f):
        return [f(G) for G in V]

    def vres(i):
        v = sur(lambda G: _res(G)[i]) + [pe[i]]
        if pm:
            v.append(pm[i])
        if ph:
            v.append(ph[i])
        return v

    def mk(id_, nom, p, vs, typ, seuil=None, plafond=None, liste=None):
        niveau, indice = _niveau(vs + [p], qualite, plafond)
        fav, dfv, ris = _raisons(typ, ctx, seuil, vs + [p])
        k = {"id": id_, "nom": nom, "proba": round(100 * p, 1), "confiance": niveau,
             "indice": indice, "explication": _explication(typ, ctx, seuil),
             "favorables": fav, "defavorables": dfv, "risques": ris}
        if liste:
            k["liste"] = liste
        return k

    # Groupe résultat
    v0, v1, v2 = vres(0), vres(1), vres(2)
    g_res = [
        mk("1", f"Victoire {nd}", P1, v0, "h"),
        mk("N", "Match nul", PN, v1, "d"),
        mk("2", f"Victoire {ne}", P2, v2, "a"),
        mk("1X", "Double chance 1X", P1 + PN, [x + y for x, y in zip(v0, v1)], "1x"),
        mk("X2", "Double chance X2", PN + P2, [x + y for x, y in zip(v1, v2)], "x2"),
        mk("12", "Double chance 12", P1 + P2, [x + y for x, y in zip(v0, v2)], "12"),
        mk("DNB1", f"Draw No Bet {nd}", P1 / (P1 + P2), [x / (x + y) for x, y in zip(v0, v2)], "h"),
        mk("DNB2", f"Draw No Bet {ne}", P2 / (P1 + P2), [y / (x + y) for x, y in zip(v0, v2)], "a"),
    ]

    # Groupe buts
    def lab(k):
        return "but" if k <= 1 else "buts"
    g_buts = []
    for k in (0, 1, 2, 3):
        vs = sur(lambda G, k=k: _plus(G, k))
        if k == 2 and tb:
            vs.append(tb["o25"])
        g_buts.append(mk(f"O{k}", f"Plus de {k},5 {lab(k)}", _plus(Gf, k), vs, "over", seuil=k + 0.5))
    for k in (1, 2, 3):
        vs = [1 - v for v in sur(lambda G, k=k: _plus(G, k))]
        if k == 2 and tb:
            vs.append(1 - tb["o25"])
        g_buts.append(mk(f"U{k}", f"Moins de {k},5 {lab(k)}", 1 - _plus(Gf, k), vs, "under", seuil=k + 0.5))
    vb = sur(_btts) + ([tb["btts"]] if tb else [])
    g_buts.append(mk("BTTS", "Les deux équipes marquent (BTTS) : oui", _btts(Gf), vb, "btts"))
    g_buts.append(mk("NBTTS", "Les deux équipes marquent (BTTS) : non", 1 - _btts(Gf), [1 - v for v in vb], "nobtts"))
    g_buts.append(mk("UNE", "Au moins une équipe marque", 1 - Gf[0][0], sur(lambda G: 1 - G[0][0]), "une"))
    g_buts.append(mk("ED", f"{nd} marque au moins un but", 1 - sum(Gf[0]),
                     sur(lambda G: 1 - sum(G[0])), "eq_d"))
    g_buts.append(mk("EE", f"{ne} marque au moins un but", 1 - sum(Gf[i][0] for i in range(N)),
                     sur(lambda G: 1 - sum(G[i][0] for i in range(N))), "eq_e"))

    def dist(G, cote):
        d = [sum(G[i]) for i in range(N)] if cote == 0 else [sum(G[i][j] for i in range(N)) for j in range(N)]
        return [d[0], d[1], d[2], sum(d[3:])]
    liste_buts = []
    for cote, nom in ((0, nd), (1, ne)):
        for k, p in enumerate(dist(Gf, cote)):
            liste_buts.append({"label": f"{nom} : {k if k < 3 else '3 ou plus'} but(s)", "proba": round(100 * p, 1)})
    g_buts.append({"id": "NB", "nom": "Nombre de buts par équipe", "proba": None, "liste": liste_buts,
                   "explication": "Distribution des buts de chaque équipe dans la grille de scores recalée.",
                   "risques": ["Les probabilités sont des estimations, jamais des certitudes."]})

    # Groupe scores
    cell = sorted(((Gf[i][j], i, j) for i in range(N) for j in range(N)), reverse=True)
    top5 = [{"label": f"{i}-{j}", "proba": round(100 * p, 1)} for p, i, j in cell[:5]]
    p0, i0, j0 = cell[0]
    g_scores = [
        mk("SE", f"Score exact probable : {i0}-{j0}", p0, sur(lambda G: G[i0][j0]), "score", plafond=0),
        {**mk("S3", "Trois scores les plus probables", cell[0][0], sur(lambda G: G[i0][j0]), "score", plafond=0),
         "proba": None, "liste": top5[:3]},
        {**mk("SF", "Score à la fin du match", cell[0][0], sur(lambda G: G[i0][j0]), "score", plafond=0),
         "proba": None, "liste": top5},
    ]

    # Groupe mi-temps (modèle par mi-temps, recalé sur le résultat final)
    s1 = c["s1"]
    H = _grille_simple(lh * s1, la * s1, 7)
    S = _grille_simple(lh * (1 - s1), la * (1 - s1), 7)
    J = [[0.0] * 3 for _ in range(3)]
    for a1 in range(7):
        for b1 in range(7):
            r1 = 0 if a1 > b1 else (1 if a1 == b1 else 2)
            for a2 in range(7):
                for b2 in range(7):
                    fa_, fb_ = a1 + a2, b1 + b2
                    r2 = 0 if fa_ > fb_ else (1 if fa_ == fb_ else 2)
                    J[r1][r2] += H[a1][b1] * S[a2][b2]
    tot = sum(map(sum, J))
    J = [[v / tot for v in ligne] for ligne in J]
    ht_brut = [sum(ligne) for ligne in J]
    col = [sum(J[r][j] for r in range(3)) for j in range(3)]
    for j, pj in enumerate((P1, PN, P2)):
        for r in range(3):
            J[r][j] *= pj / max(col[j], 1e-9)
    ht = [sum(ligne) for ligne in J]
    noms_r = [nd, "Nul", ne]
    g_mt = []
    for r, nom in enumerate((f"Mi-temps : victoire {nd}", "Mi-temps : nul", f"Mi-temps : victoire {ne}")):
        g_mt.append(mk(f"MT{r}", nom, ht[r], [ht_brut[r]], "mt", plafond=1))
    ht_scores = sorted(((H[i][j], i, j) for i in range(7) for j in range(7)), reverse=True)[:3]
    g_mt.append({**mk("MTS", "Score à la mi-temps", ht_scores[0][0], [ht_scores[0][0]], "mt", plafond=0),
                 "proba": None,
                 "liste": [{"label": f"{i}-{j}", "proba": round(100 * p, 1)} for p, i, j in ht_scores]})
    combos = sorted(((J[r1][r2], r1, r2) for r1 in range(3) for r2 in range(3)), reverse=True)
    g_mt.append({**mk("MTFT", "Mi-temps / fin de match", combos[0][0], [combos[0][0]], "mt", plafond=0),
                 "proba": None,
                 "liste": [{"label": f"{noms_r[r1]} / {noms_r[r2]}", "proba": round(100 * p, 1)}
                           for p, r1, r2 in combos]})

    # Groupe statistiques
    stats = [_marche_stat(c, cle, nom, eh, ea, pas) for cle, nom, pas in STATS_MARCHES]
    stats.insert(2, {"id": "poss", "nom": "Possession", "proba": None, "indisponible": True,
                     "explication": "Non disponible : aucune source gratuite ne fournit la possession avant le match."})

    methodes = [("Poisson (buts)", _res(Gp)), ("Dixon-Coles", _res(G0))]
    if px:
        methodes.append(("Indice de tirs (pas du xG)", _res(Gx)))
    methodes.append(("Elo", pe))
    if pm:
        methodes.append(("Apprentissage automatique", pm))
    if ph:
        methodes.append(("Historique domicile/extérieur", ph))
    methodes.append(("Fusion finale", (P1, PN, P2)))

    ml = c["ml"]
    res = {
        "disponible": True, "domicile": nd, "exterieur": ne,
        "buts_attendus": [round(lh, 2), round(la, 2)],
        "groupes": [
            {"titre": "Résultat (fin du match)", "marches": g_res, "ouvert": True},
            {"titre": "Buts", "marches": g_buts, "ouvert": False},
            {"titre": "Scores", "marches": g_scores, "ouvert": False},
            {"titre": "Mi-temps", "marches": g_mt, "ouvert": False},
            {"titre": "Statistiques du match", "marches": stats, "ouvert": False}],
        "methodes": [{"nom": n, "p1": round(100 * v[0], 1), "pn": round(100 * v[1], 1),
                      "p2": round(100 * v[2], 1)} for n, v in methodes],
        "qualite": {"matchs_historique": len(c["matchs"]), "rho": rho,
                    "ml": ({k: ml[k] for k in ("n_train", "n_test", "precision", "logloss", "logloss_base")}
                           if ml else None)},
        "avertissements": [
            "Probabilités estimées par des modèles statistiques : aucune n'est une certitude.",
            "Les xG réels ne sont pas disponibles gratuitement : un indice calculé avec les tirs "
            "et tirs cadrés (non officiel) les remplace dans une partie du calcul.",
            "Blessés, suspendus, compositions, motivation et météo ne sont pas pris en compte.",
            "La possession n'est pas disponible avant le match.",
        ]}
    return res, lh, la


# ---------- Mise à jour bayésienne en direct ----------
def _direct(m, lh, la, s1):
    try:
        from live import infos_direct
        i = infos_direct([m]).get(m.id)
    except Exception:
        return None
    if not i or i.get("score_dom") is None or i.get("score_ext") is None:
        return None
    if i.get("libelle") == "Mi-temps":
        minute = 45
    else:
        mt = re.match(r"\d+", str(i.get("minute") or ""))
        if not mt:
            return None
        minute = int(mt.group())
    ecoule = s1 * min(minute, 45) / 45 if minute <= 45 else s1 + (1 - s1) * min(1.0, (minute - 45) / 45)
    r = max(0.0, 1 - ecoule)
    ph, pa = _pois(lh * r), _pois(la * r)
    sd, se = i["score_dom"], i["score_ext"]
    out = defaultdict(float)
    for x in range(N):
        for y in range(N):
            p = ph[x] * pa[y]
            fx, fy = sd + x, se + y
            out["p1" if fx > fy else ("pn" if fx == fy else "p2")] += p
            for kk, nom in ((1, "o15"), (2, "o25"), (3, "o35")):
                if fx + fy > kk:
                    out[nom] += p
            if fx >= 1 and fy >= 1:
                out["btts"] += p
    return {"minute": minute, "score": f"{sd}-{se}", **{k: round(100 * v, 1) for k, v in out.items()}}


def predire(m):
    code = m.competition.id_externe
    if code not in FICHIERS:
        raise ErreurPred("Prédictions complètes disponibles pour les 5 grands championnats "
                         "(pas d'historique gratuit pour la Champions League et les coupes).")
    c = modele_ligue(code)
    eh = _trouver(c["noms"], m.domicile.nom)
    ea = _trouver(c["noms"], m.exterieur.nom)
    if not eh or not ea:
        manquant = m.domicile.nom if not eh else m.exterieur.nom
        raise ErreurPred(f"Équipe introuvable dans l'historique ({manquant}).")
    en = _pred_cache.get(m.id)
    if en and time.time() - en[0] < 10800:
        res, lh, la = en[1]
    else:
        res, lh, la = _construire(m, c, eh, ea)
        _pred_cache[m.id] = (time.time(), (res, lh, la))
    out = dict(res)
    d = _direct(m, lh, la, c["s1"])
    if d:
        out["direct"] = d
    return out
