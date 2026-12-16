"""Marca do LampWorks 2.0: claquete minimalista com botão de play e órbita.

Um único desenho vetorial (512 x 512) gera todas as versões: símbolo, logo com nome,
ícone do app, favicon e splash, em preto sobre branco ou branco sobre preto.
"""

from __future__ import annotations

import math

PRETO = "#080808"
BRANCO = "#FFFFFF"


def _arco_frente(cx: float, cy: float, rx: float, ry: float, giro: float, a0: float, a1: float, n: int = 48) -> str:
    g = math.radians(giro)
    pts = []
    for i in range(n + 1):
        t = math.radians(a0 + (a1 - a0) * i / n)
        x, y = rx * math.cos(t), ry * math.sin(t)
        pts.append((cx + x * math.cos(g) - y * math.sin(g), cy + x * math.sin(g) + y * math.cos(g)))
    return "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts)


def _listras(x0: float, x1: float, y0: float, y1: float, passo: float, cor: str) -> str:
    h = y1 - y0
    out, x = [], x0 + passo * 0.25
    while x < x1 - passo * 0.3:
        out.append(f'<polygon points="{x:.1f},{y1:.1f} {x + passo * 0.5:.1f},{y1:.1f} '
                   f'{x + passo * 0.5 + h * 0.75:.1f},{y0:.1f} {x + h * 0.75:.1f},{y0:.1f}" fill="{cor}"/>')
        x += passo
    return "".join(out)


def simbolo(tinta: str = PRETO, papel: str = BRANCO, fundo: str | None = None) -> str:
    """O símbolo em 512 x 512. tinta = traço; papel = cor que recorta (deve ser a cor do fundo onde fica)."""
    cx, cy, rx, ry, giro = 256, 292, 236, 80, -15
    corpo = (
        # prancheta com recorte (separa da órbita que passa atrás)
        f'<rect x="146" y="208" width="226" height="176" rx="24" fill="{papel}" stroke="{papel}" stroke-width="34"/>'
        f'<rect x="146" y="208" width="226" height="176" rx="24" fill="{papel}" stroke="{tinta}" stroke-width="15"/>'
        f'<clipPath id="faixa"><rect x="162" y="222" width="194" height="34"/></clipPath>'
        f'<g clip-path="url(#faixa)">{_listras(150, 372, 222, 256, 52, tinta)}</g>'
        f'<rect x="166" y="264" width="186" height="102" rx="12" fill="{tinta}"/>'
        f'<path d="M238 287 L238 343 L288 315 Z" fill="{papel}" stroke="{papel}" stroke-width="8" stroke-linejoin="round"/>'
        # braço da claquete, aberto
        f'<g transform="rotate(-17 164 206)">'
        f'<rect x="150" y="164" width="226" height="40" rx="12" fill="{papel}" stroke="{papel}" stroke-width="30"/>'
        f'<rect x="150" y="164" width="226" height="40" rx="12" fill="{papel}" stroke="{tinta}" stroke-width="13"/>'
        f'<clipPath id="braco"><rect x="186" y="172" width="182" height="24"/></clipPath>'
        f'<g clip-path="url(#braco)">{_listras(176, 380, 172, 196, 56, tinta)}</g></g>'
        f'<circle cx="166" cy="212" r="17" fill="{tinta}" stroke="{papel}" stroke-width="7"/>'
    )
    frente = _arco_frente(cx, cy, rx, ry, giro, 15, 172)
    recorte = _arco_frente(cx, cy, rx, ry, giro, 45, 150)  # só onde passa na frente da claquete
    orbita = (f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" transform="rotate({giro} {cx} {cy})" '
              f'fill="none" stroke="{tinta}" stroke-width="17"/>')
    orbita_frente = (f'<path d="{recorte}" fill="none" stroke="{papel}" stroke-width="37" stroke-linecap="butt"/>'
                     f'<path d="{frente}" fill="none" stroke="{tinta}" stroke-width="17" stroke-linecap="round"/>')
    base = f'<rect width="512" height="512" fill="{fundo}"/>' if fundo else ""
    return base + orbita + corpo + orbita_frente


def svg_simbolo(tinta: str = PRETO, papel: str = BRANCO, fundo: str | None = None, tamanho: int = 512) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="{tamanho}" height="{tamanho}" '
            f'role="img" aria-label="LampWorks">{simbolo(tinta, papel, fundo)}</svg>')


def svg_icone(escuro: bool = True, tamanho: int = 512) -> str:
    """Ícone do app: símbolo num quadrado de cantos suaves."""
    fundo, tinta = (PRETO, BRANCO) if escuro else (BRANCO, PRETO)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="{tamanho}" height="{tamanho}">'
            f'<rect width="512" height="512" rx="104" fill="{fundo}"/>'
            f'<g transform="translate(40 34) scale(0.84)">{simbolo(tinta, fundo)}</g></svg>')


def svg_logo(escuro: bool = True) -> str:
    """Logo principal: símbolo + nome."""
    fundo, tinta = (PRETO, BRANCO) if escuro else (BRANCO, PRETO)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1500 420" width="1500" height="420">'
            f'<rect width="1500" height="420" fill="{fundo}"/>'
            f'<g transform="translate(10 -46) scale(0.98)">{simbolo(tinta, fundo)}</g>'
            f'<text x="540" y="262" font-family="Montserrat" font-weight="800" font-size="150" '
            f'letter-spacing="-4" fill="{tinta}">LampWorks</text></svg>')


def svg_splash() -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 760" width="1200" height="760">'
            f'<rect width="1200" height="760" fill="{PRETO}"/>'
            f'<g transform="translate(400 60) scale(0.78)">{simbolo(BRANCO, PRETO)}</g>'
            f'<text x="600" y="560" text-anchor="middle" font-family="Montserrat" font-weight="800" '
            f'font-size="92" letter-spacing="-2" fill="{BRANCO}">LampWorks</text>'
            f'<text x="600" y="620" text-anchor="middle" font-family="Montserrat" font-weight="800" '
            f'font-size="26" letter-spacing="6" fill="#808080">ESTÚDIO DE VÍDEO</text></svg>')
