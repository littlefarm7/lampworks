"""Etapa 5: a imagem de cada cena.

Ordem conforme o estilo: IA de imagem (opcional, desligada por padrão) -> banco grátis
(Pexels, Pixabay) -> cena desenhada por código. Imagens baixadas ficam em cache.
"""

from __future__ import annotations

import base64
import hashlib
import io
import math
import random
from dataclasses import dataclass
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFilter

from lampworks import fontes
from lampworks.config import ler_chave, pasta_dados
from lampworks.estilos import EstiloPacote
from lampworks.provedores.texto import cotacao_dolar


@dataclass
class Visual:
    arquivo: Path
    fonte: str  # ia, pexels, pixabay, codigo
    credito: str = ""
    custo_brl: float = 0.0


def _cache() -> Path:
    p = pasta_dados() / "cache" / "imagens"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _salvar_jpeg(dados: bytes, destino: Path) -> Path:
    img = Image.open(io.BytesIO(dados)).convert("RGB")
    img.thumbnail((2160, 2160))
    img.save(destino, "JPEG", quality=90)
    return destino


async def _baixar(url: str, cliente: httpx.AsyncClient) -> Path:
    destino = _cache() / (hashlib.sha1(url.encode()).hexdigest()[:20] + ".jpg")
    if not destino.exists():
        resp = await cliente.get(url, follow_redirects=True)
        resp.raise_for_status()
        _salvar_jpeg(resp.content, destino)
    return destino


async def _pexels(busca: str, vertical: bool, usados: set, cliente) -> Visual | None:
    chave = ler_chave("PEXELS_API_KEY")
    if not chave or not busca:
        return None
    resp = await cliente.get("https://api.pexels.com/v1/search", headers={"Authorization": chave},
                             params={"query": busca, "per_page": 10,
                                     "orientation": "portrait" if vertical else "landscape"})
    if resp.status_code != 200:
        return None
    for foto in resp.json().get("photos", []):
        ident = f"pexels:{foto['id']}"
        if ident in usados:
            continue
        usados.add(ident)
        arq = await _baixar(foto["src"].get("large2x") or foto["src"]["original"], cliente)
        return Visual(arq, "pexels", f"Foto de {foto.get('photographer', '?')} no Pexels")
    return None


async def _pixabay(busca: str, vertical: bool, usados: set, cliente) -> Visual | None:
    chave = ler_chave("PIXABAY_API_KEY")
    if not chave or not busca:
        return None
    resp = await cliente.get("https://pixabay.com/api/", params={
        "key": chave, "q": busca[:100], "image_type": "photo", "per_page": 10, "safesearch": "true",
        "orientation": "vertical" if vertical else "horizontal"})
    if resp.status_code != 200:
        return None
    for hit in resp.json().get("hits", []):
        ident = f"pixabay:{hit['id']}"
        if ident in usados:
            continue
        usados.add(ident)
        arq = await _baixar(hit["largeImageURL"], cliente)
        return Visual(arq, "pixabay", f"Imagem de {hit.get('user', '?')} no Pixabay")
    return None


async def _ia(descricao: str, estilo: EstiloPacote, vertical: bool, cliente) -> Visual | None:
    """IA de imagem (OpenAI). Só roda se LAMPWORKS_IMAGEM_IA=openai, porque custa mais."""
    if (ler_chave("LAMPWORKS_IMAGEM_IA") or "").lower() != "openai" or not ler_chave("OPENAI_API_KEY"):
        return None
    prompt = (f"{descricao}. Estilo visual: {estilo.nome} ({estilo.descricao}). "
              "Sem texto escrito na imagem.")
    destino = _cache() / ("ia_" + hashlib.sha1(prompt.encode()).hexdigest()[:20] + ".jpg")
    if destino.exists():
        return Visual(destino, "ia", "Imagem gerada por IA")
    resp = await cliente.post(
        "https://api.openai.com/v1/images/generations",
        headers={"Authorization": f"Bearer {ler_chave('OPENAI_API_KEY')}"}, timeout=180,
        json={"model": ler_chave("LAMPWORKS_MODELO_IMAGEM") or "gpt-image-1", "prompt": prompt, "n": 1,
              "size": "1024x1536" if vertical else "1536x1024", "quality": "low"})
    if resp.status_code != 200:
        return None
    _salvar_jpeg(base64.b64decode(resp.json()["data"][0]["b64_json"]), destino)
    usd = float(ler_chave("LAMPWORKS_CUSTO_IMAGEM_USD") or 0.016)
    return Visual(destino, "ia", "Imagem gerada por IA", usd * cotacao_dolar())


def do_agente(origem: Path, destino: Path) -> Visual:
    """Imagem que o agente (Hermes) gerou com a ferramenta dele."""
    _salvar_jpeg(origem.read_bytes(), destino)
    return Visual(destino, "agente", "Imagem fornecida pelo agente")


async def obter(cena, estilo: EstiloPacote, largura: int, altura: int, indice: int,
                destino: Path, usados: set, cliente: httpx.AsyncClient,
                posicao_legenda: str = "centro") -> Visual:
    vertical = altura > largura
    ordem = {"ia": ["ia", "banco"], "banco": ["banco"], "codigo": []}[estilo.visual]
    for fonte in ordem:
        try:
            if fonte == "ia":
                v = await _ia(cena.visual, estilo, vertical, cliente)
            else:
                v = (await _pexels(cena.busca_banco, vertical, usados, cliente)
                     or await _pixabay(cena.busca_banco, vertical, usados, cliente))
        except (httpx.HTTPError, OSError, KeyError, ValueError):
            v = None
        if v:
            return v
    desenhar(cena, estilo, largura, altura, indice, destino, posicao_legenda)
    return Visual(destino, "codigo", "Cena desenhada pelo LampWorks")


# ---------- Cenas desenhadas por código ----------

def _hex(c: str) -> tuple[int, int, int]:
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def _paleta(estilo: EstiloPacote) -> list[tuple[int, int, int]]:
    cores = [_hex(c) for c in estilo.paleta] or [(16, 24, 48), (79, 179, 255), (255, 255, 255)]
    while len(cores) < 4:
        cores.append(cores[len(cores) % max(1, len(cores))])
    return cores


def _quebrar(d: ImageDraw.ImageDraw, texto: str, fonte, largura: int) -> list[str]:
    linhas, atual = [], ""
    for w in texto.split():
        teste = f"{atual} {w}".strip()
        if d.textlength(teste, font=fonte) <= largura or not atual:
            atual = teste
        else:
            linhas.append(atual)
            atual = w
    return linhas + ([atual] if atual else [])


def _texto_central(d, texto, fonte_nome, tam, cor, caixa, contorno=None, y_rel=0.5):
    x0, y0, x1, y1 = caixa
    fonte = fontes.pillow(fonte_nome, tam)
    linhas = _quebrar(d, texto, fonte, x1 - x0)
    while tam > 18 and len(linhas) > 4:
        tam = int(tam * 0.85)
        fonte = fontes.pillow(fonte_nome, tam)
        linhas = _quebrar(d, texto, fonte, x1 - x0)
    alt = len(linhas) * tam * 1.25
    y = y0 + (y1 - y0 - alt) * y_rel
    for linha in linhas:
        w = d.textlength(linha, font=fonte)
        d.text(((x0 + x1 - w) / 2, y), linha, font=fonte, fill=cor,
               stroke_width=(tam // 14 if contorno else 0), stroke_fill=contorno)
        y += tam * 1.25


def desenhar(cena, estilo: EstiloPacote, largura: int, altura: int, indice: int, destino: Path,
             posicao_legenda: str = "centro") -> Path:
    """Desenha a cena. O texto da cena fica longe da legenda (topo ou embaixo)."""
    y0r, y1r = (0.6, 0.92) if posicao_legenda == "topo" else (0.07, 0.38)
    rnd = random.Random(f"{cena.narracao}-{indice}")
    p = _paleta(estilo)
    img = Image.new("RGB", (largura, altura), p[0])
    d = ImageDraw.Draw(img)
    titulo = (cena.texto_tela or cena.visual or "").strip()
    menor = min(largura, altura)
    m = int(menor * 0.08)
    slug = estilo.slug

    if slug == "terminal-ascii":
        img.paste((6, 20, 10), (0, 0, largura, altura))
        f = fontes.pillow("Share Tech Mono", max(18, menor // 22))
        y = m
        for linha in [f"> carregando {cena.busca_banco or 'dados'}...", "> ok", "", "+" + "-" * 24 + "+"]:
            d.text((m, y), linha, font=f, fill=(51, 255, 102))
            y += int(menor / 18)
        _texto_central(d, titulo.upper(), "Share Tech Mono", menor // 11, (182, 255, 200),
                       (m, max(y, altura * y0r), largura - m, altura * y1r))
        d.text((m, altura - m * 1.6), "> _", font=f, fill=(51, 255, 102))
    elif slug == "keynote":
        img.paste((250, 250, 252), (0, 0, largura, altura))
        d.rectangle((m, altura * y0r, m + menor * 0.12, altura * y0r + 8), fill=_hex(estilo.cor_destaque))
        _texto_central(d, titulo, "Poppins Bold", menor // 9, (17, 17, 17),
                       (m, altura * y0r + m / 2, largura - m, altura * y1r))
    elif slug == "quadro-branco":
        img.paste((252, 252, 250), (0, 0, largura, altura))
        passo = max(24, largura // 20)
        for x in range(0, largura, passo):
            d.line((x, 0, x, altura), fill=(225, 233, 245))
        for y in range(0, altura, passo):
            d.line((0, y, largura, y), fill=(225, 233, 245))
        cx, cy, r = largura / 2, altura * (0.72 if y0r < 0.5 else 0.3), menor * 0.16
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(37, 99, 235), width=max(4, menor // 120))
        d.line((cx + r, cy + r, cx + r * 1.8, cy + r * 1.5), fill=(220, 38, 38), width=max(4, menor // 120))
        _texto_central(d, titulo, "Patrick Hand", menor // 8, (31, 41, 55),
                       (m, altura * y0r, largura - m, altura * y1r))
    elif slug == "mapa-animado":
        img.paste((14, 59, 67), (0, 0, largura, altura))
        for _ in range(5):
            cx, cy, r = rnd.uniform(0, largura), rnd.uniform(0, altura), rnd.uniform(menor * .12, menor * .3)
            pts = [(cx + math.cos(a) * r * rnd.uniform(.6, 1.2), cy + math.sin(a) * r * rnd.uniform(.6, 1.2))
                   for a in [i * math.pi / 8 for i in range(16)]]
            d.polygon(pts, fill=(242, 232, 207))
        a, b = (largura * .25, altura * .7), (largura * .72, altura * .32)
        for t in range(0, 20, 2):
            x1 = a[0] + (b[0] - a[0]) * t / 20
            y1 = a[1] + (b[1] - a[1]) * t / 20 - math.sin(math.pi * t / 20) * menor * .1
            x2 = a[0] + (b[0] - a[0]) * (t + 1) / 20
            y2 = a[1] + (b[1] - a[1]) * (t + 1) / 20 - math.sin(math.pi * (t + 1) / 20) * menor * .1
            d.line((x1, y1, x2, y2), fill=(249, 115, 22), width=max(4, menor // 110))
        rp = menor * .03
        d.ellipse((b[0] - rp, b[1] - rp, b[0] + rp, b[1] + rp), fill=(249, 115, 22))
        _texto_central(d, titulo.upper(), "Anton", menor // 10, (255, 255, 255),
                       (m, altura * y0r, largura - m, altura * y1r), contorno=(0, 0, 0))
    elif slug == "pixel-rpg":
        pequena = Image.new("RGB", (64, max(36, int(64 * altura / largura))), p[0])
        pd = ImageDraw.Draw(pequena)
        h = pequena.height
        for y in range(h):
            t = y / h
            pd.line((0, y, 64, y), fill=tuple(int(p[0][k] * (1 - t) + p[3][k] * t) for k in range(3)))
        for x in range(64):
            topo = int(h * .62 + math.sin(x / 5 + indice) * 3 + rnd.uniform(-1, 1))
            pd.line((x, topo, x, h), fill=p[1])
        pd.rectangle((48, int(h * .15), 54, int(h * .15) + 6), fill=p[2])
        img = pequena.resize((largura, altura), Image.NEAREST)
        d = ImageDraw.Draw(img)
        caixa = (m / 2, altura * y0r, largura - m / 2, altura * min(y1r, y0r + 0.25))
        d.rectangle(caixa, fill=(20, 20, 40), outline=(255, 255, 255), width=max(4, menor // 100))
        _texto_central(d, titulo, "Press Start 2P", menor // 22, (255, 255, 255),
                       (caixa[0] + m / 2, caixa[1] + m / 3, caixa[2] - m / 2, caixa[3] - m / 3))
    elif slug == "screencast-vivo":
        img.paste((15, 23, 42), (0, 0, largura, altura))
        jx0, jy0, jx1, jy1 = m / 2, altura * .12, largura - m / 2, altura * .88
        d.rounded_rectangle((jx0, jy0, jx1, jy1), radius=menor // 40, fill=(30, 41, 59))
        d.rectangle((jx0, jy0, jx1, jy0 + menor * .06), fill=(51, 65, 85))
        for k, c in enumerate([(239, 68, 68), (234, 179, 8), (34, 197, 94)]):
            cx = jx0 + menor * .04 + k * menor * .04
            d.ellipse((cx - 8, jy0 + menor * .03 - 8, cx + 8, jy0 + menor * .03 + 8), fill=c)
        for k in range(6):
            y = jy0 + menor * .12 + k * menor * .06
            d.rounded_rectangle((jx0 + m / 2, y, jx0 + m / 2 + (jx1 - jx0 - m) * rnd.uniform(.4, .95),
                                 y + menor * .025), radius=6, fill=(71, 85, 105))
        _texto_central(d, titulo, "Poppins SemiBold", menor // 12, (255, 255, 255),
                       (jx0 + m / 2, max(altura * y0r, jy0 + menor * .5), jx1 - m / 2, altura * y1r + menor * .3),
                       contorno=(34, 197, 94))
    else:
        # cartão genérico: fundo escuro da paleta, degradê para a cor de destaque
        por_brilho = sorted(p, key=lambda c: 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2])
        escuro = tuple(min(v, 40) for v in por_brilho[0])
        acento = _hex(estilo.cor_destaque)
        for y in range(altura):
            t = (y / max(1, altura - 1)) ** 1.6
            d.line((0, y, largura, y), fill=tuple(int(escuro[k] * (1 - t * .45) + acento[k] * t * .45) for k in range(3)))
        for _ in range(12):
            r = rnd.uniform(menor * .02, menor * .12)
            x, y = rnd.uniform(0, largura), rnd.uniform(0, altura)
            d.ellipse((x - r, y - r, x + r, y + r), outline=acento, width=max(2, menor // 300))
        img = img.filter(ImageFilter.GaussianBlur(menor / 300))
        d = ImageDraw.Draw(img)
        _texto_central(d, titulo, estilo.fonte, menor // 9, _hex(estilo.cor_texto),
                       (m, altura * y0r, largura - m, altura * y1r), contorno=(0, 0, 0))
    img.save(destino, "JPEG", quality=92)
    return destino
