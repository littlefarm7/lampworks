"""Módulo 1 — Ideias: caçador de outliers, ângulos novos e envio para produção."""

from __future__ import annotations

import json
import statistics
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable

import httpx
from pydantic import BaseModel, Field
from sqlmodel import col, select

from lampworks import cota
from lampworks.config import ler_chave
from lampworks.db import Angulo, Busca, CanalYT, CustoIA, Ideia, VideoYT, agora, como_utc, sessao
from lampworks.provedores import texto
from lampworks.youtube import ErroYouTube, YouTube, data_iso, duracao_segundos, melhor_thumb

CACHE = timedelta(hours=24)
MULTIPLICADOR_MINIMO = 3.0
MINIMO_VIDEOS_CANAL = 5
LIMITE_SHORT_S = 180
IDIOMAS = {"pt": "Português", "en": "Inglês", "es": "Espanhol"}

__all__ = ["cacar", "gerar_angulos", "guardar_ideia", "ResultadoCaca", "SemChave",
           "CotaEsgotada", "ErroYouTube"]
CotaEsgotada = cota.CotaEsgotada


class SemChave(Exception):
    pass


# Fábrica do cliente HTTP (os testes trocam por um falso).
novo_cliente: Callable[[], httpx.AsyncClient] = lambda: httpx.AsyncClient(timeout=20)


def normalizar(nicho: str) -> str:
    return " ".join(nicho.lower().split())


@dataclass
class ResultadoCaca:
    nicho: str
    idioma: str
    do_cache: bool
    busca_em: datetime
    canais: int
    videos: list[dict] = field(default_factory=list)

    def para_dict(self) -> dict:
        return {"nicho": self.nicho, "idioma": self.idioma, "do_cache": self.do_cache,
                "busca_em": self.busca_em.isoformat(), "canais": self.canais,
                "videos": self.videos}


def _card(v: VideoYT, c: CanalYT | None, momento: datetime) -> dict:
    idade = max(0, (momento - como_utc(v.publicado_em)).days)
    return {
        "id": v.id, "titulo": v.titulo, "thumbnail": v.thumbnail,
        "url": f"https://www.youtube.com/watch?v={v.id}",
        "canal": c.titulo if c else "", "canal_id": v.canal_id,
        "inscritos": c.inscritos if c else 0, "views": v.views,
        "multiplicador": round(v.multiplicador, 1), "velocidade": round(v.velocidade, 1),
        "idade_dias": idade, "short": 0 < v.duracao_s <= LIMITE_SHORT_S,
        "duracao_s": v.duracao_s,
    }


def calcular_metricas(videos: list[VideoYT], momento: datetime) -> float:
    """Preenche multiplicador e velocidade dos vídeos de UM canal. Devolve a mediana."""
    views = [v.views for v in videos]
    if len(views) < MINIMO_VIDEOS_CANAL:
        return 0.0
    mediana = statistics.median(views)
    for v in videos:
        horas = max(1.0, (momento - como_utc(v.publicado_em)).total_seconds() / 3600)
        v.velocidade = v.views / horas
        v.multiplicador = v.views / mediana if mediana > 0 else 0.0
    return float(mediana)


async def _atualizar_canais(yt: YouTube, ids: list[str]) -> None:
    """Busca canais e últimos 30 vídeos de cada um; grava tudo com as métricas."""
    momento = agora()
    infos = await yt.canais(ids)
    for info in infos:
        cid = info["id"]
        playlist = info.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads", "")
        stats = info.get("statistics", {})
        canal = CanalYT(
            id=cid, titulo=info.get("snippet", {}).get("title", ""),
            inscritos=0 if stats.get("hiddenSubscriberCount") else int(stats.get("subscriberCount", 0)),
            thumbnail=melhor_thumb(info.get("snippet", {}).get("thumbnails", {})),
            playlist_uploads=playlist, atualizado_em=momento)
        videos: list[VideoYT] = []
        if playlist:
            try:
                ids_videos = await yt.ultimos_videos(playlist)
                for item in await yt.videos(ids_videos):
                    if "viewCount" not in item.get("statistics", {}):
                        continue  # views ocultas: não dá para comparar
                    sn = item.get("snippet", {})
                    videos.append(VideoYT(
                        id=item["id"], canal_id=cid, titulo=sn.get("title", ""),
                        thumbnail=melhor_thumb(sn.get("thumbnails", {})),
                        views=int(item["statistics"]["viewCount"]),
                        publicado_em=data_iso(sn["publishedAt"]),
                        duracao_s=duracao_segundos(item.get("contentDetails", {}).get("duration", "")),
                        atualizado_em=momento))
            except ErroYouTube:
                videos = []  # canal sem vídeos públicos: segue para o próximo
        canal.mediana_views = calcular_metricas(videos, momento)
        with sessao() as s:
            s.merge(canal)
            for v in videos:
                s.merge(v)
            s.commit()


def _resultado(busca: Busca, do_cache: bool, formato: str, limite: int) -> ResultadoCaca:
    canal_ids = json.loads(busca.canal_ids)
    momento = agora()
    with sessao() as s:
        consulta = select(VideoYT).where(
            col(VideoYT.canal_id).in_(canal_ids),
            VideoYT.multiplicador >= MULTIPLICADOR_MINIMO)
        if formato == "shorts":
            consulta = consulta.where(VideoYT.duracao_s > 0, VideoYT.duracao_s <= LIMITE_SHORT_S)
        elif formato == "longos":
            consulta = consulta.where(VideoYT.duracao_s > LIMITE_SHORT_S)
        videos = s.exec(consulta.order_by(col(VideoYT.multiplicador).desc()).limit(limite)).all()
        canais = {c.id: c for c in s.exec(select(CanalYT).where(col(CanalYT.id).in_(canal_ids)))}
        cards = [_card(v, canais.get(v.canal_id), momento) for v in videos]
    return ResultadoCaca(busca.nicho, busca.idioma, do_cache, como_utc(busca.criada_em),
                         len(canal_ids), cards)


async def cacar(nicho: str, idioma: str = "pt", formato: str = "todos",
                forcar: bool = False, limite: int = 40) -> ResultadoCaca:
    """Acha vídeos com multiplicador >= 3x no nicho. Usa o cache de 24 h quando pode."""
    chave_nicho = normalizar(nicho)
    if not chave_nicho:
        raise ValueError("Digite um nicho para caçar.")
    idioma = idioma if idioma in IDIOMAS else "pt"
    limite_cache = agora() - CACHE

    if not forcar:
        with sessao() as s:
            busca = s.exec(select(Busca).where(Busca.nicho == chave_nicho, Busca.idioma == idioma)
                           .order_by(col(Busca.criada_em).desc())).first()
        if busca and como_utc(busca.criada_em) > limite_cache:
            return _resultado(busca, True, formato, limite)

    chave = ler_chave("YOUTUBE_API_KEY")
    if not chave:
        raise SemChave("Cole a chave da YouTube Data API em Configurações para caçar ideias.")

    async with novo_cliente() as cliente:
        yt = YouTube(chave, cliente)
        canal_ids = await yt.canais_do_nicho(chave_nicho, idioma)
        with sessao() as s:
            frescos = {c.id for c in s.exec(select(CanalYT).where(col(CanalYT.id).in_(canal_ids)))
                       if como_utc(c.atualizado_em) > limite_cache}
        velhos = [c for c in canal_ids if forcar or c not in frescos]
        if velhos:
            await _atualizar_canais(yt, velhos)

    busca = Busca(nicho=chave_nicho, idioma=idioma, canal_ids=json.dumps(canal_ids))
    with sessao() as s:
        s.add(busca)
        s.commit()
        s.refresh(busca)
    return _resultado(busca, False, formato, limite)


def buscas_recentes(quantidade: int = 6) -> list[dict]:
    with sessao() as s:
        buscas = s.exec(select(Busca).order_by(col(Busca.criada_em).desc()).limit(30)).all()
    vistos, saida = set(), []
    for b in buscas:
        if (b.nicho, b.idioma) not in vistos:
            vistos.add((b.nicho, b.idioma))
            saida.append({"nicho": b.nicho, "idioma": b.idioma})
    return saida[:quantidade]


def ja_cacou() -> bool:
    with sessao() as s:
        return s.exec(select(Busca.id).limit(1)).first() is not None


# ---------- Ângulos (IA de texto) ----------

class AnguloIA(BaseModel):
    titulo: str = Field(description="Título novo, curto e chamativo, no idioma pedido")
    gancho: str = Field(description="Frase dos 3 primeiros segundos do vídeo")
    porque: str = Field(description="Por que essa ideia deve funcionar, em 1 frase")


class AngulosIA(BaseModel):
    angulos: list[AnguloIA]


SISTEMA_ANGULOS = (
    "Você cria ideias de vídeos para canais faceless do YouTube. Recebe um vídeo que "
    "viralizou e cria ideias NOVAS inspiradas no tema e no ângulo dele. Nunca copie o título, "
    "o roteiro nem a estrutura exata do vídeo original: cada ideia precisa ter valor próprio "
    "e ser diferente das outras. Escreva no idioma pedido, com frases curtas."
)


def angulos_salvos(video_id: str) -> list[Angulo]:
    with sessao() as s:
        return list(s.exec(select(Angulo).where(Angulo.video_id == video_id)
                            .order_by(col(Angulo.id))))


async def gerar_angulos(video_id: str, quantidade: int = 5) -> list[Angulo]:
    """Cria 5 ideias novas inspiradas num vídeo outlier. Grava o custo da IA."""
    with sessao() as s:
        video = s.get(VideoYT, video_id)
        canal = s.get(CanalYT, video.canal_id) if video else None
        busca = s.exec(select(Busca).where(col(Busca.canal_ids).contains(video.canal_id))
                       .order_by(col(Busca.criada_em).desc())).first() if video else None
    if video is None:
        raise ValueError("Vídeo não encontrado. Cace o nicho de novo.")
    idioma = IDIOMAS.get(busca.idioma if busca else "pt", "Português")
    pedido = (
        f"Vídeo viral: \"{video.titulo}\"\n"
        f"Canal: {canal.titulo if canal else '?'} ({canal.inscritos if canal else 0} inscritos)\n"
        f"Nicho: {busca.nicho if busca else '?'}\n"
        f"Desempenho: {video.multiplicador:.1f}x a mediana do canal, {video.views} views\n"
        f"Formato: {'Short (vertical, até 3 min)' if 0 < video.duracao_s <= LIMITE_SHORT_S else 'vídeo longo'}\n\n"
        f"Crie exatamente {quantidade} ideias novas em {idioma}."
    )
    resposta = await texto.gerar_estruturado(SISTEMA_ANGULOS, pedido, AngulosIA, nivel="barato")
    novos = [Angulo(video_id=video_id, titulo=a.titulo.strip(), gancho=a.gancho.strip(),
                    porque=a.porque.strip())
             for a in resposta.dados.angulos[:quantidade] if a.titulo.strip()]
    with sessao() as s:
        for a in novos:
            s.add(a)
        s.add(CustoIA(provedor=resposta.provedor, tarefa="texto:angulos",
                      valor_brl=resposta.custo_brl))
        s.commit()
        for a in novos:
            s.refresh(a)
    return novos


def instrucoes_angulos(video_id: str, quantidade: int = 5) -> dict:
    """Para o agente (Hermes) escrever os ângulos ele mesmo, sem API paga."""
    with sessao() as s:
        video = s.get(VideoYT, video_id)
        canal = s.get(CanalYT, video.canal_id) if video else None
    if video is None:
        raise ValueError("Vídeo não encontrado. Cace o nicho de novo.")
    return {
        "video": {"id": video.id, "titulo": video.titulo, "canal": canal.titulo if canal else "",
                  "views": video.views, "multiplicador": round(video.multiplicador, 1),
                  "formato": "short" if 0 < video.duracao_s <= LIMITE_SHORT_S else "longo",
                  "url": f"https://www.youtube.com/watch?v={video.id}"},
        "papel": SISTEMA_ANGULOS, "quantidade": quantidade,
        "formato": AngulosIA.model_json_schema(),
        "depois": "Envie com salvar_angulos(video_id, angulos). Depois guarde a melhor com guardar_ideia.",
    }


def salvar_angulos(video_id: str, angulos: list[dict]) -> list[Angulo]:
    """Grava ângulos escritos pelo agente (sem custo de IA no LampWorks)."""
    with sessao() as s:
        if s.get(VideoYT, video_id) is None:
            raise ValueError("Vídeo não encontrado. Cace o nicho de novo.")
    validos = [AnguloIA.model_validate(a) for a in angulos]
    novos = [Angulo(video_id=video_id, titulo=a.titulo.strip()[:200], gancho=a.gancho.strip()[:300],
                    porque=a.porque.strip()[:300]) for a in validos if a.titulo.strip()]
    if not novos:
        raise ValueError("Nenhum ângulo válido (cada um precisa de titulo, gancho e porque).")
    with sessao() as s:
        for a in novos:
            s.add(a)
        s.commit()
        for a in novos:
            s.refresh(a)
    return novos


def guardar_ideia(angulo_id: int) -> Ideia:
    """'Mandar para produção': guarda a ideia para virar vídeo (Moldes, Fase 3)."""
    with sessao() as s:
        existente = s.exec(select(Ideia).where(Ideia.angulo_id == angulo_id)).first()
        if existente:
            return existente
        angulo = s.get(Angulo, angulo_id)
        if angulo is None:
            raise ValueError("Ângulo não encontrado.")
        busca = s.exec(select(Busca).order_by(col(Busca.criada_em).desc())).first()
        video = s.get(VideoYT, angulo.video_id)
        if video:
            busca = s.exec(select(Busca).where(col(Busca.canal_ids).contains(video.canal_id))
                           .order_by(col(Busca.criada_em).desc())).first() or busca
        ideia = Ideia(angulo_id=angulo.id, titulo=angulo.titulo, gancho=angulo.gancho,
                      porque=angulo.porque, nicho=busca.nicho if busca else "",
                      idioma=busca.idioma if busca else "pt", video_origem=angulo.video_id)
        s.add(ideia)
        s.commit()
        s.refresh(ideia)
        return ideia


def ideias_guardadas() -> list[Ideia]:
    with sessao() as s:
        return list(s.exec(select(Ideia).order_by(col(Ideia.criada_em).desc())))
