import os
import re
from urllib.parse import quote, unquote

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker, DeclarativeBase


def _nettoyer(brut):
    """Corrige les erreurs fréquentes de copier-coller dans DATABASE_URL."""
    u = (brut or "").strip()
    m = re.search(r"postgres(?:ql)?://\S+", u)      # commande « psql '...' » collée en entier
    if m:
        u = m.group(0)
    u = u.strip("'\"` ")
    if u.startswith("postgres://"):
        u = "postgresql://" + u[len("postgres://"):]
    if "?" in u:                                     # retire channel_binding
        base, requete = u.split("?", 1)
        params = [p for p in requete.split("&") if p and not p.startswith("channel_binding=")]
        u = base + ("?" + "&".join(params) if params else "")
    m = re.match(r"^(postgresql://)([^:/@]+):(.*)@([^@/]+)(/[^?]*)?(\?.*)?$", u)
    if m:                                            # encode les caractères spéciaux du mot de passe
        schema, user, mdp, hote, chemin, requete = m.groups()
        u = f"{schema}{user}:{quote(unquote(mdp), safe='')}@{hote}{chemin or ''}{requete or ''}"
    if u.startswith("postgresql://"):                # pilote installé sur Render : psycopg2
        u = "postgresql+psycopg2://" + u[len("postgresql://"):]
    return u


url = _nettoyer(os.getenv("DATABASE_URL", ""))
if url:
    try:
        make_url(url)
    except Exception:
        # Jamais le mot de passe dans les logs : seulement des indices sur le format
        print("DATABASE_URL invalide : commence par postgresql ? ->", url.startswith("postgresql"),
              "| contient un espace ->", " " in url, "| nombre de @ ->", url.count("@"),
              "| longueur ->", len(url))
        print("Base de données : retour à la base temporaire (l'historique ne sera pas conservé).")
        url = ""
if not url:
    url = "sqlite:///./zezaye.db"

TYPE_BASE = "sqlite" if url.startswith("sqlite") else "postgresql"
print("Base de données utilisée :", TYPE_BASE)

options = {"check_same_thread": False} if TYPE_BASE == "sqlite" else {}
engine = create_engine(url, connect_args=options, pool_pre_ping=True,
                       **({} if TYPE_BASE == "sqlite" else {"pool_recycle": 280}))
SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
