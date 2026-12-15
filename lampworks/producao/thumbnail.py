"""Etapa 8: duas opções de thumbnail (1280x720, menos de 2 MB, como o YouTube pede)."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from lampworks import fontes

LARGURA, ALTURA = 1280, 720


def _cobrir(img: Image.Image, w: int, h: int) -> Image.Image:
    esc = max(w / img.width, h / img.height)
    img = img.resize((max(w, int(img.width * esc)), max(h, int(img.height * esc))), Image.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


def _hex(c: str) -> tuple[int, int, int]:
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def _linhas(d, palavras: list[str], fonte, largura: int) -> list[list[str]]:
    linhas, atual = [], []
    for w in palavras:
        if atual and d.textlength(" ".join(atual + [w]), font=fonte) > largura:
            linhas.append(atual)
            atual = [w]
        else:
            atual.append(w)
    return linhas + ([atual] if atual else [])


def _texto(img: Image.Image, texto: str, caixa: tuple[int, int, int, int], cores: list[str],
           fonte_nome: str, alinhar: str = "esquerda") -> None:
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = caixa
    palavras = texto.split()
    tam = 170
    while tam > 40:
        f = fontes.pillow(fonte_nome, tam)
        linhas = _linhas(d, palavras, f, x1 - x0)
        if len(linhas) * tam * 1.22 <= y1 - y0 and all(d.textlength(w, font=f) <= x1 - x0 for w in palavras):
            break
        tam -= 6
    f = fontes.pillow(fonte_nome, tam)
    linhas = _linhas(d, palavras, f, x1 - x0)
    y = y0 + ((y1 - y0) - len(linhas) * tam * 1.22) / 2
    principal = _hex(cores[0]) if cores else (255, 212, 0)
    extra = _hex(cores[1]) if len(cores) > 1 else (255, 255, 255)
    ultima = len(palavras) - 1
    n = 0
    for linha in linhas:
        largura_linha = d.textlength(" ".join(linha), font=f)
        x = x0 if alinhar == "esquerda" else x0 + ((x1 - x0) - largura_linha) / 2
        for w in linha:
            cor = extra if (n == ultima and ultima > 0) else principal
            d.text((x, y), w, font=f, fill=cor, stroke_width=max(6, tam // 11), stroke_fill=(0, 0, 0))
            x += d.textlength(w + " ", font=f)
            n += 1
        y += tam * 1.22


def gerar(imagens: list[Path], texto: str, cores: list[str], fonte_nome: str, pasta: Path) -> list[Path]:
    base1 = Image.open(imagens[0]).convert("RGB")
    base2 = Image.open(imagens[len(imagens) // 2] if len(imagens) > 1 else imagens[0]).convert("RGB")
    fonte_nome = fontes.resolver(fonte_nome)

    # Opção 1: imagem à direita, texto grande à esquerda sobre escurecido.
    t1 = ImageEnhance.Contrast(_cobrir(base1, LARGURA, ALTURA)).enhance(1.15)
    sombra = Image.linear_gradient("L").rotate(90).resize((LARGURA, ALTURA))
    preto = Image.new("RGB", (LARGURA, ALTURA), (0, 0, 0))
    t1 = Image.composite(t1, preto, sombra.point(lambda v: int(60 + v * 0.75)))
    _texto(t1, texto, (50, 60, int(LARGURA * 0.62), ALTURA - 60), cores, fonte_nome)

    # Opção 2: imagem desfocada no fundo, recorte nítido e texto embaixo.
    fundo = _cobrir(base2, LARGURA, ALTURA).filter(ImageFilter.GaussianBlur(14))
    fundo = ImageEnhance.Brightness(fundo).enhance(0.55)
    recorte = _cobrir(base2, 760, 430)
    fundo.paste(recorte, ((LARGURA - 760) // 2, 40))
    ImageDraw.Draw(fundo).rectangle(((LARGURA - 760) // 2, 40, (LARGURA + 760) // 2, 470),
                                    outline=_hex(cores[0]) if cores else (255, 212, 0), width=8)
    _texto(fundo, texto, (60, 490, LARGURA - 60, ALTURA - 36), cores, fonte_nome, alinhar="centro")

    saidas = []
    for n, img in enumerate((t1, fundo), start=1):
        destino = pasta / f"thumb_{n}.jpg"
        qualidade = 92
        img.save(destino, "JPEG", quality=qualidade)
        while destino.stat().st_size > 1_900_000 and qualidade > 50:
            qualidade -= 8
            img.save(destino, "JPEG", quality=qualidade)
        saidas.append(destino)
    return saidas
