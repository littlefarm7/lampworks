"""Cliente mínimo da YouTube Data API v3 (só leitura): com chave de API ou com o login do canal.

Cada chamada passa pelo contador de cota antes de sair.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

import httpx

from lampworks import cota

BASE = "https://www.googleapis.com/youtube/v3"


class ErroYouTube(Exception):
    pass


def duracao_segundos(iso: str) -> int:
    """'PT1H2M3S' -> 3723."""
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def data_iso(texto: str) -> datetime:
    return datetime.fromisoformat(texto.replace("Z", "+00:00"))


def melhor_thumb(thumbs: dict) -> str:
    for chave in ("maxres", "standard", "high", "medium", "default"):
        if chave in thumbs:
            return thumbs[chave]["url"]
    return ""


def _lotes(itens: list[str], tamanho: int = 50):
    for i in range(0, len(itens), tamanho):
        yield itens[i:i + tamanho]


class YouTube:
    def __init__(self, chave: str | None, cliente: httpx.AsyncClient, token: str | None = None):
        self.chave = chave
        self.token = token
        self.cliente = cliente

    async def _get(self, recurso: str, params: dict) -> dict:
        cota.gastar(recurso)
        try:
            if self.chave:
                resp = await self.cliente.get(f"{BASE}/{recurso}", params={**params, "key": self.chave})
            else:
                resp = await self.cliente.get(f"{BASE}/{recurso}", params=params,
                                              headers={"Authorization": f"Bearer {self.token}"})
        except httpx.TimeoutException as e:
            raise ErroYouTube("O YouTube demorou demais para responder. Tente de novo.") from e
        except httpx.HTTPError as e:
            raise ErroYouTube("Sem conexão com o YouTube. Confira sua internet.") from e
        if resp.status_code == 200:
            return resp.json()
        texto = resp.text
        if resp.status_code == 403 and ("quotaExceeded" in texto or "dailyLimitExceeded" in texto):
            cota.esgotar()
            raise cota.CotaEsgotada("O Google avisou que a cota do YouTube de hoje acabou.")
        if resp.status_code in (400, 403) and ("API key" in texto or "keyInvalid" in texto):
            raise ErroYouTube("A chave do YouTube foi recusada. Teste-a em Ajustes.")
        if resp.status_code == 401:
            raise ErroYouTube("O login do canal venceu. Conecte o canal de novo em Canais.")
        if resp.status_code == 403:
            raise ErroYouTube("Sem acesso. Ative a 'YouTube Data API v3' no seu projeto do Google Cloud "
                              "(passo 2 do assistente em Canais).")
        raise ErroYouTube(f"O YouTube respondeu com erro {resp.status_code}.")

    async def canais_do_nicho(self, nicho: str, idioma: str, maximo: int = 15) -> list[str]:
        """Usa 1 search.list (100 unidades) para achar canais ativos do nicho."""
        depois = (datetime.now(timezone.utc) - timedelta(days=180)).strftime("%Y-%m-%dT%H:%M:%SZ")
        dados = await self._get("search", {
            "part": "snippet", "q": nicho, "type": "video", "maxResults": 50,
            "relevanceLanguage": idioma, "publishedAfter": depois, "order": "relevance",
        })
        ids: list[str] = []
        for item in dados.get("items", []):
            cid = item.get("snippet", {}).get("channelId")
            if cid and cid not in ids:
                ids.append(cid)
        return ids[:maximo]

    async def canais(self, ids: list[str]) -> list[dict]:
        saida = []
        for lote in _lotes(ids):
            dados = await self._get("channels", {
                "part": "snippet,statistics,contentDetails", "id": ",".join(lote), "maxResults": 50})
            saida.extend(dados.get("items", []))
        return saida

    async def ultimos_videos(self, playlist_uploads: str, quantidade: int = 30) -> list[str]:
        dados = await self._get("playlistItems", {
            "part": "contentDetails", "playlistId": playlist_uploads, "maxResults": quantidade})
        return [i["contentDetails"]["videoId"] for i in dados.get("items", [])
                if i.get("contentDetails", {}).get("videoId")]

    async def videos(self, ids: list[str]) -> list[dict]:
        saida = []
        for lote in _lotes(ids):
            dados = await self._get("videos", {
                "part": "snippet,statistics,contentDetails", "id": ",".join(lote), "maxResults": 50})
            saida.extend(dados.get("items", []))
        return saida
