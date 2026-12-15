"""Os 14 pacotes de estilo de edição + estilos aprendidos de vídeos de referência.

Cada pacote é um JSON (pasta pacotes/) e vira filtros do FFmpeg pelas funções abaixo.
Estilos aprendidos ficam na pasta de dados do usuário, em estilos/.
"""

from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from lampworks import midia
from lampworks.config import pasta_dados

PASTA_PACOTES = Path(__file__).parent / "pacotes"

TRANSICOES = {
    "fade", "fadeblack", "fadewhite", "dissolve", "wipeleft", "wiperight", "wipeup", "wipedown",
    "slideleft", "slideright", "slideup", "slidedown", "smoothleft", "smoothright", "circleopen",
    "circleclose", "radial", "pixelize", "zoomin", "distance", "hblur", "squeezeh", "squeezev",
}
Movimento = Literal["zoom_in", "zoom_out", "pan_esquerda", "pan_direita", "tremor", "alternar", "nenhum"]
Sobreposicao = Literal["vinheta", "granulado", "scanlines", "quadriculado", "pixelado", "vhs"]
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


class MovimentoCfg(BaseModel):
    tipo: Movimento = "zoom_in"
    intensidade: float = Field(0.15, ge=0, le=0.6)


class LegendaCfg(BaseModel):
    animacao: Literal["pop", "karaoke", "maquina_escrever", "fade", "nenhuma"] = "pop"
    palavras_por_vez: int = Field(2, ge=1, le=8)
    posicao: Literal["topo", "centro", "baixo"] = "centro"
    caixa_alta: bool = True


class EstiloPacote(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9-]{2,40}$")
    nome: str
    descricao: str = ""
    visual: Literal["banco", "ia", "codigo"] = "banco"
    duracao_cena: tuple[float, float] = (2.0, 4.0)
    transicoes: list[str] = Field(default_factory=lambda: ["fade"], min_length=1)
    duracao_transicao: float = Field(0.3, ge=0.05, le=1.5)
    movimento: MovimentoCfg = MovimentoCfg()
    filtro_cor: str = ""
    sobreposicoes: list[Sobreposicao] = Field(default_factory=list)
    fonte: str = "Montserrat ExtraBold"
    cor_texto: str = "#FFFFFF"
    cor_destaque: str = "#FFD400"
    legenda: LegendaCfg = LegendaCfg()
    efeitos_sonoros: list[str] = Field(default_factory=list)
    paleta: list[str] = Field(default_factory=list)
    personalizado: bool = False

    @field_validator("transicoes")
    @classmethod
    def _transicoes(cls, v: list[str]) -> list[str]:
        ruins = [t for t in v if t not in TRANSICOES]
        if ruins:
            raise ValueError(f"transições desconhecidas: {', '.join(ruins)}")
        return v

    @field_validator("filtro_cor")
    @classmethod
    def _filtro(cls, v: str) -> str:
        # Só filtros de cor conhecidos, para nada estranho chegar ao FFmpeg.
        for parte in filter(None, v.split(",")):
            nome = parte.split("=", 1)[0].strip()
            if nome not in {"eq", "hue", "curves", "colorbalance", "colorchannelmixer", "unsharp"}:
                raise ValueError(f"filtro de cor não permitido: {nome}")
            if re.search(r"[;\[\]']", parte):
                raise ValueError("filtro de cor com caracteres não permitidos")
        return v

    @field_validator("cor_texto", "cor_destaque")
    @classmethod
    def _cor(cls, v: str) -> str:
        if not HEX.match(v):
            raise ValueError("use cores no formato #RRGGBB")
        return v.upper()

    @field_validator("paleta")
    @classmethod
    def _paleta(cls, v: list[str]) -> list[str]:
        return [c.upper() for c in v if HEX.match(c)][:8]


def _pasta_usuario() -> Path:
    pasta = pasta_dados() / "estilos"
    pasta.mkdir(exist_ok=True)
    return pasta


@lru_cache(maxsize=1)
def _embutidos() -> dict[str, EstiloPacote]:
    saida = {}
    for arq in sorted(PASTA_PACOTES.glob("*.json")):
        e = EstiloPacote.model_validate_json(arq.read_text(encoding="utf-8"))
        saida[e.slug] = e
    return saida


ORDEM = ["dinamico", "colagem", "3d", "pixel-rpg", "cartoon-1930", "keynote", "screencast-vivo",
         "terminal-ascii", "backrooms", "documentario", "quadro-branco", "mapa-animado",
         "jornal-antigo", "neon"]


def listar() -> list[EstiloPacote]:
    """Os 14 prontos (na ordem do catálogo) e depois os aprendidos pelo usuário."""
    emb = _embutidos()
    estilos = [emb[s] for s in ORDEM if s in emb]
    for arq in sorted(_pasta_usuario().glob("*.json")):
        try:
            e = EstiloPacote.model_validate_json(arq.read_text(encoding="utf-8"))
        except ValueError:
            continue  # arquivo estragado: ignora
        if e.slug not in emb:
            estilos.append(e.model_copy(update={"personalizado": True}))
    return estilos


def obter(slug: str) -> EstiloPacote | None:
    return next((e for e in listar() if e.slug == slug), None)


def slug_de(texto: str) -> str:
    base = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")[:32] or "estilo"
    return base if len(base) >= 2 else f"{base}-x"


def salvar_personalizado(estilo: EstiloPacote) -> EstiloPacote:
    slug = estilo.slug
    n = 2
    while slug in _embutidos() or (_pasta_usuario() / f"{slug}.json").exists():
        slug = f"{estilo.slug[:36]}-{n}"
        n += 1
    final = estilo.model_copy(update={"slug": slug, "personalizado": True})
    (_pasta_usuario() / f"{slug}.json").write_text(final.model_dump_json(indent=2), encoding="utf-8")
    return final


# ---------- Funções FFmpeg ----------

MOVIMENTOS_ALTERNADOS = ["zoom_in", "pan_direita", "zoom_out", "pan_esquerda"]


def filtro_movimento(mov: MovimentoCfg, largura: int, altura: int, duracao: float,
                     fps: int = 30, indice: int = 0) -> str:
    """zoompan para dar movimento a uma imagem parada (efeito Ken Burns)."""
    n = max(1, round(duracao * fps))
    i = mov.intensidade
    tipo = MOVIMENTOS_ALTERNADOS[indice % 4] if mov.tipo == "alternar" else mov.tipo
    centro_x, centro_y = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if tipo == "zoom_in":
        z, x, y = f"1+{i}*on/{n}", centro_x, centro_y
    elif tipo == "zoom_out":
        z, x, y = f"1+{i}-{i}*on/{n}", centro_x, centro_y
    elif tipo == "pan_direita":
        z, x, y = f"1+{max(i, 0.05)}", f"(iw-iw/zoom)*on/{n}", centro_y
    elif tipo == "pan_esquerda":
        z, x, y = f"1+{max(i, 0.05)}", f"(iw-iw/zoom)*(1-on/{n})", centro_y
    elif tipo == "tremor":
        z = f"1+{i * 4}"
        x = f"{centro_x}+sin(on*1.7)*iw*{i / 2}"
        y = f"{centro_y}+cos(on*2.3)*ih*{i / 2}"
    else:
        z, x, y = "1", "0", "0"
    return (f"zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={largura}x{altura}:fps={fps}")


def filtro_sobreposicoes(lista: list[str], largura: int, altura: int) -> list[str]:
    mapa = {
        "vinheta": ["vignette=PI/5"],
        "granulado": ["noise=alls=10:allf=t+u"],
        "scanlines": ["drawgrid=w=iw:h=4:t=1:c=black@0.35"],
        "quadriculado": [f"drawgrid=w={max(16, largura // 20)}:h={max(16, largura // 20)}:t=1:c=0x93C5FD@0.35"],
        "pixelado": [f"scale={max(1, largura // 10)}:{max(1, altura // 10)}:flags=neighbor",
                     f"scale={largura}:{altura}:flags=neighbor"],
        "vhs": ["rgbashift=rh=-4:bh=4", "noise=alls=6:allf=t"],
    }
    saida: list[str] = []
    for nome in lista:
        saida += mapa.get(nome, [])
    return saida


def cadeia_cena(estilo: EstiloPacote, largura: int, altura: int, duracao: float,
                fps: int = 30, indice: int = 0) -> str:
    """Filtro completo para transformar UMA imagem numa cena com o estilo."""
    partes = [
        f"scale={largura * 2}:{altura * 2}:force_original_aspect_ratio=increase",
        f"crop={largura * 2}:{altura * 2}",
        filtro_movimento(estilo.movimento, largura, altura, duracao, fps, indice),
    ]
    if estilo.filtro_cor:
        partes.append(estilo.filtro_cor)
    partes += filtro_sobreposicoes(estilo.sobreposicoes, largura, altura)
    partes += ["setsar=1", "format=yuv420p"]
    return ",".join(partes)


def transicao(estilo: EstiloPacote, indice: int) -> str:
    return estilo.transicoes[indice % len(estilo.transicoes)]


# ---------- Prévias ----------

def _amostras() -> list[Path]:
    """Duas imagens de exemplo desenhadas com Pillow (sem baixar nada)."""
    from PIL import Image, ImageDraw

    pasta = pasta_dados() / "cache" / "previas"
    pasta.mkdir(parents=True, exist_ok=True)
    caminhos = [pasta / "amostra_a.png", pasta / "amostra_b.png"]
    if all(c.exists() for c in caminhos):
        return caminhos
    for n, c in enumerate(caminhos):
        img = Image.new("RGB", (1280, 720))
        d = ImageDraw.Draw(img)
        topo, baixo = ((18, 40, 110), (240, 140, 70)) if n == 0 else ((10, 20, 40), (60, 120, 200))
        for yy in range(720):
            t = yy / 719
            d.line([(0, yy), (1280, yy)], fill=tuple(int(topo[k] + (baixo[k] - topo[k]) * t) for k in range(3)))
        if n == 0:
            d.ellipse((820, 170, 1020, 370), fill=(255, 214, 90))
            d.polygon([(0, 720), (0, 520), (260, 330), (520, 560), (760, 380), (1050, 600), (1280, 470), (1280, 720)], fill=(30, 50, 70))
        else:
            for k in range(60):
                x, y = (k * 211) % 1280, (k * 97) % 420
                d.ellipse((x, y, x + 4, y + 4), fill=(255, 255, 255))
            d.ellipse((480, 260, 800, 580), fill=(70, 110, 190), outline=(160, 200, 255), width=6)
            d.arc((380, 360, 900, 480), 200, 340, fill=(230, 230, 255), width=8)
        img.save(c)
    return caminhos


def previa_imagem(estilo: EstiloPacote, formato: str = "longo") -> Path:
    """Um quadro do meio da cena, com o estilo aplicado. Fica em cache."""
    largura, altura = (480, 270) if formato == "longo" else (270, 480)
    destino = pasta_dados() / "cache" / "previas" / f"{estilo.slug}-{formato}.jpg"
    if destino.exists() and not estilo.personalizado:
        return destino
    cadeia = cadeia_cena(estilo, largura, altura, 1.0, fps=30, indice=0)
    midia.ffmpeg("-i", str(_amostras()[0]), "-vf", f"{cadeia},select='eq(n\\,15)'",
                 "-frames:v", "1", "-update", "1", "-q:v", "3", str(destino), tempo_limite=60)
    _desenhar_legenda(destino, estilo)
    return destino


def cor_contorno(cor_texto: str) -> str:
    """Contorno que contrasta com o texto: branco para texto escuro, preto para claro."""
    r, g, b = (int(cor_texto[i:i + 2], 16) for i in (1, 3, 5))
    return "#FFFFFF" if (0.299 * r + 0.587 * g + 0.114 * b) < 110 else "#000000"


def _desenhar_legenda(caminho: Path, estilo: EstiloPacote) -> None:
    """Escreve uma legenda de exemplo na prévia, com a cor e a posição do estilo."""
    from PIL import Image, ImageDraw

    img = Image.open(caminho).convert("RGB")
    d = ImageDraw.Draw(img)
    from lampworks import fontes

    palavras = ["essa", "ideia", "muda", "tudo", "hoje"][: max(2, min(4, estilo.legenda.palavras_por_vez))]
    texto = " ".join(palavras)
    texto = texto.upper() if estilo.legenda.caixa_alta else texto.capitalize()
    tamanho = max(14, img.width // 18)
    fonte = fontes.pillow(estilo.fonte, tamanho)
    while tamanho > 10 and d.textlength(texto, font=fonte) > img.width * 0.88:
        tamanho -= 1
        fonte = fontes.pillow(estilo.fonte, tamanho)
    caixa = d.textbbox((0, 0), texto, font=fonte, stroke_width=3)
    w, h = caixa[2] - caixa[0], caixa[3] - caixa[1]
    y = {"topo": img.height * 0.12, "centro": (img.height - h) / 2, "baixo": img.height * 0.8 - h}[estilo.legenda.posicao]
    x = (img.width - w) / 2
    ultima = texto.split(" ")[-1]
    inicio = texto[: len(texto) - len(ultima)]
    contorno = cor_contorno(estilo.cor_texto)
    d.text((x, y), inicio, font=fonte, fill=estilo.cor_texto, stroke_width=3, stroke_fill=contorno)
    x2 = x + d.textlength(inicio, font=fonte)
    d.text((x2, y), ultima, font=fonte, fill=estilo.cor_destaque, stroke_width=3, stroke_fill=contorno)
    img.save(caminho, quality=88)


def previa_clipe(estilo: EstiloPacote) -> Path:
    """Clipe de 4 s com 2 cenas e a transição do estilo (para ver o movimento)."""
    largura, altura, dur = 640, 360, 2.0
    destino = pasta_dados() / "cache" / "previas" / f"{estilo.slug}.mp4"
    if destino.exists() and not estilo.personalizado:
        return destino
    a, b = _amostras()
    td = estilo.duracao_transicao
    grafo = (f"[0:v]{cadeia_cena(estilo, largura, altura, dur, indice=0)}[a];"
             f"[1:v]{cadeia_cena(estilo, largura, altura, dur, indice=1)}[b];"
             f"[a][b]xfade=transition={transicao(estilo, 0)}:duration={td}:offset={dur - td}[v]")
    midia.ffmpeg("-i", str(a), "-i", str(b), "-filter_complex", grafo, "-map", "[v]",
                 *midia.codec_h264(), "-r", "30", "-movflags", "+faststart", str(destino),
                 tempo_limite=120)
    return destino


def para_dict(e: EstiloPacote) -> dict:
    return json.loads(e.model_dump_json())
