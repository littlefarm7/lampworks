"""Lista de chaves do LampWorks e teste de cada uma com um clique.

Cada teste faz uma chamada GRÁTIS (listar modelos, ver conta, buscar 1 item).
Nenhum teste gasta crédito pago.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx

from lampworks.config import ler_chave, mascarar


@dataclass(frozen=True)
class Chave:
    nome: str
    rotulo: str
    grupo: str
    descricao: str
    link: str
    recomendada: bool = False
    tipo: str = "chave"  # "chave" ou "arquivo"


CHAVES: list[Chave] = [
    Chave("PEXELS_API_KEY", "Pexels", "Imagens e vídeos de banco",
          "Opcional e grátis. Fotos livres para as cenas (sem ela, o app desenha as cenas).", "https://www.pexels.com/api/"),
    Chave("PIXABAY_API_KEY", "Pixabay", "Imagens e vídeos de banco",
          "Opcional e grátis. Banco extra de imagens.", "https://pixabay.com/api/docs/"),
    Chave("YOUTUBE_API_KEY", "YouTube Data API", "YouTube",
          "Opcional. Com o canal vinculado, a busca de ideias usa o login do canal e não precisa dela.",
          "https://console.cloud.google.com/apis/library/youtube.googleapis.com",
          ),
    Chave("GOOGLE_CLIENT_SECRET_FILE", "Arquivo OAuth do Google", "YouTube",
          "O arquivo client_secret.json. Envie pelo assistente em Canais > Vincular canal.",
          "https://console.cloud.google.com/apis/credentials", tipo="arquivo"),
]

POR_NOME = {c.nome: c for c in CHAVES}


@dataclass
class Resultado:
    ok: bool
    mensagem: str


def estado_chaves() -> list[dict]:
    """Estado de cada chave, só com a versão mascarada do valor."""
    saida = []
    for c in CHAVES:
        valor = ler_chave(c.nome)
        item = asdict(c)
        item["configurada"] = bool(valor)
        item["mascara"] = valor if c.tipo == "arquivo" else mascarar(valor)
        saida.append(item)
    return saida


def _erro_http(resp: httpx.Response) -> Resultado:
    if resp.status_code in (401, 403):
        return Resultado(False, "Chave recusada. Confira se copiou a chave inteira.")
    if resp.status_code == 429:
        return Resultado(False, "Limite de uso atingido. Tente mais tarde.")
    return Resultado(False, f"O serviço respondeu com erro {resp.status_code}.")


async def _get(cliente: httpx.AsyncClient, url: str, sucesso: str, **kw) -> Resultado:
    resp = await cliente.get(url, **kw)
    if resp.status_code == 200:
        return Resultado(True, sucesso)
    return _erro_http(resp)


async def _testar_pexels(c: httpx.AsyncClient, v: str) -> Resultado:
    return await _get(c, "https://api.pexels.com/v1/search", "Chave do Pexels funcionando.",
                      params={"query": "nature", "per_page": 1}, headers={"Authorization": v})


async def _testar_pixabay(c: httpx.AsyncClient, v: str) -> Resultado:
    resp = await c.get("https://pixabay.com/api/",
                       params={"key": v, "q": "nature", "per_page": 3})
    if resp.status_code == 200:
        return Resultado(True, "Chave do Pixabay funcionando.")
    if resp.status_code == 400:
        return Resultado(False, "Chave recusada. Confira se copiou a chave inteira.")
    return _erro_http(resp)


async def _testar_youtube(c: httpx.AsyncClient, v: str) -> Resultado:
    # videoCategories.list custa 1 unidade da cota diária.
    resp = await c.get("https://www.googleapis.com/youtube/v3/videoCategories",
                       params={"part": "snippet", "regionCode": "BR", "key": v})
    if resp.status_code == 200:
        return Resultado(True, "Chave do YouTube funcionando (gastou 1 unidade da cota).")
    if resp.status_code == 400:
        return Resultado(False, "Chave recusada. Confira se copiou a chave inteira.")
    if resp.status_code == 403:
        return Resultado(False, "Chave sem acesso. Ative a 'YouTube Data API v3' no Google Cloud.")
    return _erro_http(resp)


async def _testar_client_secret(_c: httpx.AsyncClient, v: str) -> Resultado:
    caminho = Path(v).expanduser()
    if not caminho.is_file():
        return Resultado(False, "Arquivo não encontrado nesse caminho.")
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return Resultado(False, "O arquivo não é um JSON válido.")
    bloco = dados.get("installed") or dados.get("web")
    if not bloco or "client_id" not in bloco:
        return Resultado(False, "Esse JSON não é um arquivo OAuth do Google (client_secret).")
    if "installed" not in dados:
        return Resultado(False, "Crie a credencial como 'App para computador' (Desktop).")
    return Resultado(True, "Arquivo OAuth do Google válido.")


TESTES = {
    "PEXELS_API_KEY": _testar_pexels,
    "PIXABAY_API_KEY": _testar_pixabay,
    "YOUTUBE_API_KEY": _testar_youtube,
    "GOOGLE_CLIENT_SECRET_FILE": _testar_client_secret,
}


async def testar_chave(nome: str, cliente: httpx.AsyncClient | None = None) -> Resultado:
    if nome not in TESTES:
        return Resultado(False, "Chave desconhecida.")
    valor = ler_chave(nome)
    if not valor:
        return Resultado(False, "Chave não configurada.")
    proprio = cliente is None
    cliente = cliente or httpx.AsyncClient(timeout=15)
    try:
        return await TESTES[nome](cliente, valor)
    except httpx.TimeoutException:
        return Resultado(False, "O serviço demorou demais para responder. Tente de novo.")
    except httpx.HTTPError:
        return Resultado(False, "Sem conexão com o serviço. Confira sua internet.")
    finally:
        if proprio:
            await cliente.aclose()
