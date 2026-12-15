"""Banco SQLite local (SQLModel). Fica em <pasta de dados>/lampworks.db."""

from __future__ import annotations

from datetime import date, datetime, timezone
from functools import lru_cache
from typing import Optional

from sqlalchemy import Engine
from sqlmodel import Field, Session, SQLModel, create_engine, func, select

from lampworks.config import pasta_dados


def agora() -> datetime:
    return datetime.now(timezone.utc)


class Canal(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    nome: str
    youtube_id: Optional[str] = Field(default=None, index=True)
    idioma: str = "pt-BR"
    nicho: str = ""
    inscritos: int = 0
    ativo: bool = True
    criado_em: datetime = Field(default_factory=agora)


class Video(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    canal_id: Optional[int] = Field(default=None, foreign_key="canal.id", index=True)
    titulo: str = ""
    # na_fila, produzindo, pronto, enviando, agendado, publicado, erro
    status: str = "na_fila"
    views: int = 0
    agendado_para: Optional[datetime] = None
    criado_em: datetime = Field(default_factory=agora)


class CustoIA(SQLModel, table=True):
    """Quanto cada chamada de IA custou (princípio 5: custo visível)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    video_id: Optional[int] = Field(default=None, foreign_key="video.id", index=True)
    canal_id: Optional[int] = Field(default=None, foreign_key="canal.id", index=True)
    provedor: str
    tarefa: str  # texto, visao, voz, imagem
    valor_brl: float = 0.0
    criado_em: datetime = Field(default_factory=agora)


class UsoCota(SQLModel, table=True):
    """Unidades da API do YouTube gastas por dia."""

    id: Optional[int] = Field(default=None, primary_key=True)
    dia: date = Field(index=True)
    api: str = "youtube"
    unidades: int = 0


@lru_cache(maxsize=None)
def _engine_para(url: str) -> Engine:
    engine = create_engine(url, connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return engine


def obter_engine() -> Engine:
    return _engine_para(f"sqlite:///{pasta_dados() / 'lampworks.db'}")


def sessao() -> Session:
    return Session(obter_engine())


def resumo_painel() -> dict:
    """Números do topo do Dashboard. Sem dados falsos: zero até existir algo real."""
    inicio_mes = agora().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    with sessao() as s:
        canais_ativos = s.exec(select(func.count()).select_from(Canal).where(Canal.ativo)).one()
        views = s.exec(select(func.coalesce(func.sum(Video.views), 0))).one()
        custo_mes = s.exec(
            select(func.coalesce(func.sum(CustoIA.valor_brl), 0.0)).where(
                CustoIA.criado_em >= inicio_mes
            )
        ).one()
        na_fila = s.exec(
            select(func.count())
            .select_from(Video)
            .where(Video.status.in_(["na_fila", "produzindo"]))
        ).one()
        canais = s.exec(select(Canal).where(Canal.ativo).order_by(Canal.inscritos.desc())).all()
    return {
        "canais_ativos": canais_ativos,
        "views": views,
        "receita": 0.0,  # vem da YouTube Analytics API na Fase 6
        "custo_mes": float(custo_mes),
        "na_fila": na_fila,
        "canais": canais,
    }
