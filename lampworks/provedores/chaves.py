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
    Chave("ANTHROPIC_API_KEY", "Claude (Anthropic)", "Texto e visão",
          "Padrão do LampWorks. Sozinha já faz o app inteiro funcionar (modo só Claude).",
          "https://console.anthropic.com/settings/keys", recomendada=True),
    Chave("GEMINI_API_KEY", "Gemini (Google)", "Texto e visão",
          "Alternativa com plano grátis.", "https://aistudio.google.com/apikey"),
    Chave("OPENAI_API_KEY", "OpenAI", "Texto e visão",
          "Alternativa para texto, visão e voz.", "https://platform.openai.com/api-keys"),
    Chave("ELEVENLABS_API_KEY", "ElevenLabs", "Voz",
          "Opcional. Sem ela, o LampWorks usa Edge TTS ou Piper (grátis).",
          "https://elevenlabs.io/app/settings/api-keys"),
    Chave("PEXELS_API_KEY", "Pexels", "Imagens e vídeos de banco",
          "Grátis. Fotos e vídeos livres para as cenas.", "https://www.pexels.com/api/"),
    Chave("PIXABAY_API_KEY", "Pixabay", "Imagens e vídeos de banco",
          "Grátis. Banco extra de imagens e vídeos.", "https://pixabay.com/api/docs/"),
    Chave("YOUTUBE_API_KEY", "YouTube Data API", "YouTube",
          "Usada pelo caçador de ideias (Fase 2). Grátis, com cota diária.",
          "https://console.cloud.google.com/apis/library/youtube.googleapis.com",
          recomendada=True),
    Chave("GOOGLE_CLIENT_SECRET_FILE", "Arquivo OAuth do Google", "YouTube",
          "Caminho do arquivo client_secret.json. Usado para postar (Fase 5).",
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


async def _testar_anthropic(c: httpx.AsyncClient, v: str) -> Resultado:
    return await _get(c, "https://api.anthropic.com/v1/models", "Chave do Claude funcionando.",
                      headers={"x-api-key": v, "anthropic-version": "2023-06-01"})


async def _testar_gemini(c: httpx.AsyncClient, v: str) -> Resultado:
    return await _get(c, "https://generativelanguage.googleapis.com/v1beta/models",
                      "Chave do Gemini funcionando.", headers={"x-goog-api-key": v})


async def _testar_openai(c: httpx.AsyncClient, v: str) -> Resultado:
    return await _get(c, "https://api.openai.com/v1/models", "Chave da OpenAI funcionando.",
                      headers={"Authorization": f"Bearer {v}"})


async def _testar_elevenlabs(c: httpx.AsyncClient, v: str) -> Resultado:
    return await _get(c, "https://api.elevenlabs.io/v1/user", "Chave da ElevenLabs funcionando.",
                      headers={"xi-api-key": v})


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
    "ANTHROPIC_API_KEY": _testar_anthropic,
    "GEMINI_API_KEY": _testar_gemini,
    "OPENAI_API_KEY": _testar_openai,
    "ELEVENLABS_API_KEY": _testar_elevenlabs,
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
