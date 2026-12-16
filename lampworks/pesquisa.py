"""Hybrid Research Engine: pesquisa de ideias SEM a YouTube Data API.

Quem pesquisa é o agente (Hermes), com as ferramentas de busca e navegação dele. O LampWorks
recebe o que ele achou, tira duplicados, guarda o histórico e calcula os outliers do jeito de
sempre (views do vídeo / mediana do canal). A API do YouTube continua só para postar e para
as estatísticas privadas do seu canal.
"""

from __future__ import annotations

import hashlib
import json
import re
import statistics
from datetime import datetime, timezone

from pydantic import BaseModel, Field
from sqlmodel import col, select

from lampworks.db import Busca, CanalYT, VideoYT, agora, como_utc, sessao
from lampworks.ideias import LIMITE_SHORT_S, MULTIPLICADOR_MINIMO, normalizar

ID_YT = re.compile(r"(?:v=|youtu\.be/|shorts/|embed/)([A-Za-z0-9_-]{11})")


class VideoPesquisado(BaseModel):
    titulo: str = Field(min_length=1, max_length=300)
    url: str = Field("", max_length=500)
    canal: str = Field(min_length=1, max_length=120)
    canal_id: str = Field("", max_length=60)
    views: int = Field(ge=0)
    publicado: str = Field("", description="data ISO (AAAA-MM-DD) se souber")
    duracao_s: int = Field(0, ge=0)
    inscritos: int = Field(0, ge=0)
    mediana_views_canal: float = Field(0, ge=0, description="mediana de views dos últimos vídeos do canal, se souber")
    thumbnail: str = Field("", max_length=500)


def _id_video(v: VideoPesquisado) -> str:
    m = ID_YT.search(v.url or "")
    return m.group(1) if m else "web-" + hashlib.sha1(f"{v.canal}|{v.titulo}".lower().encode()).hexdigest()[:12]


def _id_canal(v: VideoPesquisado) -> str:
    if v.canal_id:
        return v.canal_id
    return "web-" + hashlib.sha1(v.canal.lower().strip().encode()).hexdigest()[:12]


def _data(texto: str) -> datetime:
    try:
        d = datetime.fromisoformat(texto.replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return agora()


def registrar(nicho: str, videos: list[dict], fonte: str, idioma: str = "pt") -> dict:
    """Guarda os vídeos achados na pesquisa web, sem duplicar, e calcula os outliers."""
    chave = normalizar(nicho)
    if not chave:
        raise ValueError("Informe o nicho da pesquisa.")
    validos = [VideoPesquisado.model_validate(v) for v in videos]
    if not validos:
        raise ValueError("Nenhum vídeo para registrar.")
    momento = agora()
    novos, atualizados, canais = 0, 0, set()
    with sessao() as s:
        for v in validos:
            vid, cid = _id_video(v), _id_canal(v)
            canais.add(cid)
            canal = s.get(CanalYT, cid) or CanalYT(id=cid, titulo=v.canal)
            canal.inscritos = max(canal.inscritos, v.inscritos)
            if v.mediana_views_canal:
                canal.mediana_views = v.mediana_views_canal
            canal.atualizado_em = momento
            s.merge(canal)
            existente = s.get(VideoYT, vid)
            if existente:
                atualizados += 1
            else:
                novos += 1
            s.merge(VideoYT(id=vid, canal_id=cid, titulo=v.titulo, thumbnail=v.thumbnail, views=v.views,
                            publicado_em=_data(v.publicado) if v.publicado else (existente.publicado_em if existente else momento),
                            duracao_s=v.duracao_s, url=v.url, fonte=fonte[:120], atualizado_em=momento))
        s.commit()
        # mediana do canal: a informada pelo agente ou a dos vídeos do canal que já temos (mínimo 3)
        sem_base = []
        for cid in canais:
            canal = s.get(CanalYT, cid)
            vids = list(s.exec(select(VideoYT).where(VideoYT.canal_id == cid)))
            mediana = canal.mediana_views or (statistics.median([x.views for x in vids]) if len(vids) >= 3 else 0)
            if not mediana:
                sem_base.append(canal.titulo)
            for x in vids:
                horas = max(1.0, (momento - como_utc(x.publicado_em)).total_seconds() / 3600)
                x.velocidade = x.views / horas
                x.multiplicador = x.views / mediana if mediana else 0.0
                s.add(x)
        anterior = s.exec(select(Busca).where(Busca.nicho == chave, Busca.idioma == idioma, Busca.fonte != "youtube_api")
                          .order_by(col(Busca.criada_em).desc())).first()
        todos = set(json.loads(anterior.canal_ids)) | canais if anterior else canais
        s.add(Busca(nicho=chave, idioma=idioma, canal_ids=json.dumps(sorted(todos)), fonte=fonte[:120]))
        s.commit()
    return {"nicho": chave, "novos": novos, "atualizados": atualizados, "canais": len(canais),
            "canais_sem_mediana": sem_base,
            "aviso": ("Sem a mediana do canal não dá para calcular o multiplicador. Informe mediana_views_canal "
                      "ou registre pelo menos 3 vídeos recentes de cada canal.") if sem_base else ""}


def relatorio_viral(nicho: str, idioma: str = "pt", limite: int = 20) -> dict:
    """Outliers do nicho com as evidências e os limites dos dados."""
    chave = normalizar(nicho)
    with sessao() as s:
        buscas = list(s.exec(select(Busca).where(Busca.nicho == chave, Busca.idioma == idioma)))
        canal_ids = sorted({c for b in buscas for c in json.loads(b.canal_ids)})
        videos = list(s.exec(select(VideoYT).where(col(VideoYT.canal_id).in_(canal_ids))
                             .order_by(col(VideoYT.multiplicador).desc())))
        canais = {c.id: c for c in s.exec(select(CanalYT).where(col(CanalYT.id).in_(canal_ids)))}
    momento = agora()
    outliers = [v for v in videos if v.multiplicador >= MULTIPLICADOR_MINIMO][:limite]
    fontes = sorted({b.fonte for b in buscas})
    titulos = [v.titulo for v in outliers]
    padroes = {
        "titulos_com_numero": sum(bool(re.search(r"\d", t)) for t in titulos),
        "titulos_com_pergunta": sum("?" in t for t in titulos),
        "shorts": sum(0 < v.duracao_s <= LIMITE_SHORT_S for v in outliers),
        "tamanho_medio_titulo": round(statistics.mean([len(t) for t in titulos]), 1) if titulos else 0,
    }
    return {
        "nicho": chave, "fontes": fontes, "videos_analisados": len(videos), "canais": len(canal_ids),
        "outliers": [{"id": v.id, "titulo": v.titulo, "canal": canais[v.canal_id].titulo if v.canal_id in canais else "",
                      "views": v.views, "mediana_canal": round(canais[v.canal_id].mediana_views or 0) if v.canal_id in canais else 0,
                      "multiplicador": round(v.multiplicador, 1), "idade_dias": (momento - como_utc(v.publicado_em)).days,
                      "views_por_hora": round(v.velocidade, 1), "url": v.url or (f"https://www.youtube.com/watch?v={v.id}"
                                                                                  if not v.id.startswith("web-") else ""),
                      "fonte": v.fonte} for v in outliers],
        "padroes": padroes,
        "limitacoes": [
            "Números de pesquisa web são os que estavam visíveis na data da coleta; podem estar arredondados.",
            "O multiplicador depende da mediana do canal; canais com poucos vídeos registrados têm base fraca.",
            "Sem dados de retenção, CTR ou receita: isso só a dona ou o dono do canal vê.",
        ],
    }
