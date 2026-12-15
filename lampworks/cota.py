"""Contador da cota diária da YouTube Data API.

Padrão do Google por projeto: 10.000 unidades por dia e 100 chamadas de
search.list por dia. A cota zera à meia-noite no horário do Pacífico.
Os limites podem ser trocados no .env (LAMPWORKS_COTA_UNIDADES e
LAMPWORKS_COTA_BUSCAS) se o Google liberar mais cota para o seu projeto.
"""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlmodel import select

from lampworks.config import ler_chave
from lampworks.db import UsoCota, sessao

FUSO_GOOGLE = ZoneInfo("America/Los_Angeles")
CUSTO = {"search": 100, "channels": 1, "playlistItems": 1, "videos": 1, "videoCategories": 1,
         "videos.update": 50, "thumbnails.set": 50}


class CotaEsgotada(Exception):
    pass


def hoje() -> date:
    return datetime.now(FUSO_GOOGLE).date()


def limites() -> dict:
    def numero(nome: str, padrao: int) -> int:
        try:
            return int(ler_chave(nome) or padrao)
        except ValueError:
            return padrao

    return {"unidades": numero("LAMPWORKS_COTA_UNIDADES", 10_000),
            "buscas": numero("LAMPWORKS_COTA_BUSCAS", 100),
            "uploads": numero("LAMPWORKS_COTA_UPLOADS", 100)}


def _linha(s, api: str) -> UsoCota:
    linha = s.exec(select(UsoCota).where(UsoCota.dia == hoje(), UsoCota.api == api)).first()
    if linha is None:
        linha = UsoCota(dia=hoje(), api=api, unidades=0)
        s.add(linha)
    return linha


def uso_hoje() -> dict:
    with sessao() as s:
        unidades = _linha(s, "youtube").unidades
        buscas = _linha(s, "youtube_busca").unidades
        uploads = _linha(s, "youtube_upload").unidades
    lim = limites()
    return {"dia": hoje().isoformat(), "unidades": unidades, "buscas": buscas, "uploads": uploads,
            "limite_unidades": lim["unidades"], "limite_buscas": lim["buscas"], "limite_uploads": lim["uploads"],
            "porcentagem": min(100, round(100 * unidades / max(lim["unidades"], 1)))}


def gastar(recurso: str) -> None:
    """Registra o gasto ANTES da chamada. Bloqueia se passar do limite do dia."""
    custo = CUSTO.get(recurso, 1)
    busca = recurso == "search"
    lim = limites()
    with sessao() as s:
        uni = _linha(s, "youtube")
        bus = _linha(s, "youtube_busca")
        if uni.unidades + custo > lim["unidades"] or (busca and bus.unidades + 1 > lim["buscas"]):
            raise CotaEsgotada(
                "A cota do YouTube de hoje acabou. Ela volta à meia-noite (horário do Pacífico, "
                "por volta das 4h ou 5h em Brasília). Enquanto isso, as buscas já feitas "
                "continuam no cache.")
        uni.unidades += custo
        if busca:
            bus.unidades += 1
        s.commit()


def uploads_restantes() -> int:
    u = uso_hoje()
    return max(0, u["limite_uploads"] - u["uploads"])


def gastar_upload() -> None:
    """Conta 1 upload (o Google libera 100 por dia por projeto, por padrão)."""
    with sessao() as s:
        linha = _linha(s, "youtube_upload")
        if linha.unidades + 1 > limites()["uploads"]:
            raise CotaEsgotada("O limite de uploads de hoje acabou. O resto vai amanhã.")
        linha.unidades += 1
        s.commit()


def proxima_virada() -> datetime:
    """Quando a cota volta (meia-noite no horário do Pacífico), em UTC."""
    from datetime import timedelta, timezone

    agora_pac = datetime.now(FUSO_GOOGLE)
    amanha = (agora_pac + timedelta(days=1)).replace(hour=0, minute=5, second=0, microsecond=0)
    return amanha.astimezone(timezone.utc)


def esgotar() -> None:
    """O Google disse que a cota acabou: marca o dia como cheio."""
    lim = limites()
    with sessao() as s:
        _linha(s, "youtube").unidades = lim["unidades"]
        s.commit()
