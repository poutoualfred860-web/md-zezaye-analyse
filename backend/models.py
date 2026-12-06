from datetime import datetime
from typing import Optional
from sqlalchemy import String, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship
from database import Base


class Competition(Base):
    __tablename__ = "competitions"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    nom: Mapped[str] = mapped_column(String(100))
    pays: Mapped[str] = mapped_column(String(50))
    drapeau: Mapped[str] = mapped_column(String(20), default="")
    source: Mapped[str] = mapped_column(String(30), default="")
    id_externe: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    actif: Mapped[bool] = mapped_column(default=True)


class Team(Base):
    __tablename__ = "teams"
    id: Mapped[int] = mapped_column(primary_key=True)
    nom: Mapped[str] = mapped_column(String(100), unique=True)
    logo: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)


class Match(Base):
    __tablename__ = "matches"
    id: Mapped[int] = mapped_column(primary_key=True)
    competition_id: Mapped[int] = mapped_column(ForeignKey("competitions.id"))
    domicile_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    exterieur_id: Mapped[int] = mapped_column(ForeignKey("teams.id"))
    date_match: Mapped[datetime]
    journee: Mapped[str] = mapped_column(String(40), default="")
    statut: Mapped[str] = mapped_column(String(20), default="A_VENIR")
    score_dom: Mapped[Optional[int]] = mapped_column(nullable=True)
    score_ext: Mapped[Optional[int]] = mapped_column(nullable=True)
    id_externe: Mapped[Optional[str]] = mapped_column(String(30), unique=True, nullable=True)
    debut_utc: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    detail: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    tab_dom: Mapped[Optional[int]] = mapped_column(nullable=True)
    tab_ext: Mapped[Optional[int]] = mapped_column(nullable=True)

    competition: Mapped["Competition"] = relationship()
    domicile: Mapped["Team"] = relationship(foreign_keys=[domicile_id])
    exterieur: Mapped["Team"] = relationship(foreign_keys=[exterieur_id])
    prediction: Mapped[Optional["Prediction"]] = relationship(back_populates="match")


class Prediction(Base):
    __tablename__ = "predictions"
    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"), unique=True)
    p1: Mapped[int]
    pn: Mapped[int]
    p2: Mapped[int]
    over25: Mapped[int]
    btts: Mapped[int]
    score: Mapped[str] = mapped_column(String(10))
    confiance: Mapped[int]
    points: Mapped[list] = mapped_column(JSON)

    match: Mapped["Match"] = relationship(back_populates="prediction")
