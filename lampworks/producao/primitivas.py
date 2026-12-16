"""Primitivas animadas do motor 2D: personagens, gráficos, contadores, texto cinético, mapas, HUD e partículas.

Cada primitiva é descrita em dados (JSON validado) e desenhada QUADRO A QUADRO como SVG:
o movimento é calculado, não é um desenho parado com zoom. O agente escolhe a primitiva e os
parâmetros; nenhum código do agente é executado.
Coordenadas x, y, largura e altura são frações do quadro (0 a 1).
"""

from __future__ import annotations

import math
import random
from typing import Literal

from pydantic import BaseModel, Field

COR = r"^#[0-9A-Fa-f]{6}$"


def _suave(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def _esc(t: str) -> str:
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ---------------------------------------------------------------- personagem

class Personagem(BaseModel):
    """Personagem 2D articulado (pernas, braços com cotovelo e joelho, rosto com expressões)."""
    acao: Literal["parado", "andar", "correr", "acenar", "apontar", "falar", "pensar", "comemorar", "assustado",
                  "trabalhar"] = "parado"
    expressao: Literal["neutro", "feliz", "triste", "surpreso", "bravo", "pensativo"] = "neutro"
    falando: bool = False
    x: float = Field(0.5, ge=-0.5, le=1.5)
    y: float = Field(0.92, ge=0, le=1.5, description="altura dos pés")
    andar_ate: float | None = Field(None, ge=-0.5, le=1.5, description="x no fim da cena (anda até lá)")
    escala: float = Field(1.0, ge=0.2, le=3)
    olhar: Literal["esquerda", "direita", "frente"] = "direita"
    pele: str = Field("#E0B48C", pattern=COR)
    roupa: str = Field("#3C5A78", pattern=COR)
    calca: str = Field("#2B2B2B", pattern=COR)
    cabelo: str = Field("#2A1E14", pattern=COR)
    penteado: Literal["curto", "longo", "careca", "coque"] = "curto"
    acessorio: Literal["nenhum", "chapeu", "cartola", "oculos", "capacete", "bigode"] = "nenhum"
    contorno: str = Field("#1A1A1A", pattern=COR)


def _ponta(x: float, y: float, ang: float, comp: float) -> tuple[float, float]:
    """Ângulo em graus: 0 = para baixo, positivo = para a frente (direita)."""
    a = math.radians(ang)
    return x + math.sin(a) * comp, y + math.cos(a) * comp


def _membro(x, y, a1, a2, c1, c2, cor, larg, contorno) -> str:
    jx, jy = _ponta(x, y, a1, c1)
    px, py = _ponta(jx, jy, a1 + a2, c2)
    d = f"M{x:.1f} {y:.1f} L{jx:.1f} {jy:.1f} L{px:.1f} {py:.1f}"
    return (f'<path d="{d}" stroke="{contorno}" stroke-width="{larg + 8}" stroke-linecap="round" '
            f'stroke-linejoin="round" fill="none"/>'
            f'<path d="{d}" stroke="{cor}" stroke-width="{larg}" stroke-linecap="round" stroke-linejoin="round" fill="none"/>')


def personagem(p: Personagem, t: float, dur: float, W: int, H: int) -> str:
    prog = 0.0 if dur <= 0 else min(1.0, t / dur)
    x = p.x if p.andar_ate is None else p.x + (p.andar_ate - p.x) * prog
    andando = p.acao in ("andar", "correr") or (p.andar_ate is not None and abs(p.andar_ate - p.x) > 0.01)
    rapido = p.acao == "correr"
    freq = 2.6 if rapido else 1.6
    fase = 2 * math.pi * freq * t
    sentido = -1 if (p.olhar == "esquerda" or (p.andar_ate is not None and p.andar_ate < p.x)) else 1
    amp = 38 if rapido else 24
    # ângulos (coxa, canela) e (braço, antebraço)
    if andando:
        pe = (amp * math.sin(fase), max(0, -amp * 0.9 * math.sin(fase + 0.6)))
        pd = (-amp * math.sin(fase), max(0, amp * 0.9 * math.sin(fase - 2.5)))
        be = (-amp * 0.9 * math.sin(fase), -25 if rapido else -12)
        bd = (amp * 0.9 * math.sin(fase), -25 if rapido else -12)
        quique = abs(math.sin(fase)) * (14 if rapido else 7)
    else:
        respira = math.sin(2 * math.pi * t / 3.2)
        # ângulo 0 = para baixo; positivo = para a frente (lado do olhar). Pernas abertas para fora.
        pe, pd = (-6, 2), (6, 2)
        be, bd = (-10 - respira * 2, 10), (10 + respira * 2, 12)
        quique = respira * 2
        if p.acao == "acenar":
            bd = (150, 25 * math.sin(2 * math.pi * t * 1.8) + 15)
        elif p.acao == "apontar":
            bd = (95, -5)
        elif p.acao == "falar":
            bd = (35 + 12 * math.sin(2 * math.pi * t * 0.9), 45 + 15 * math.sin(2 * math.pi * t * 1.3))
            be = (-20, 25)
        elif p.acao == "pensar":
            bd = (25, 140)
        elif p.acao == "comemorar":
            pulo = abs(math.sin(2 * math.pi * t * 1.4))
            be, bd = (-165 - 8 * pulo, -10), (165 + 8 * pulo, 10)
            quique = pulo * 30
        elif p.acao == "assustado":
            treme = math.sin(2 * math.pi * t * 9) * 3
            be, bd = (-125 + treme, -45), (125 - treme, 45)
            quique = treme
        elif p.acao == "trabalhar":
            golpe = math.sin(2 * math.pi * t * 1.5)
            bd = (70 + 40 * golpe, 45)
            be = (50 + 30 * golpe, 55)
    tronco_y = -330 - quique
    quadril = -170 - quique
    corpo = []
    # pernas (de trás primeiro)
    corpo.append(_membro(-12, quadril, pe[0], pe[1], 90, 85, p.calca, 30, p.contorno))
    corpo.append(_membro(-18, tronco_y + 22, be[0], be[1], 75, 70, p.roupa, 24, p.contorno))
    corpo.append(f'<rect x="-48" y="{tronco_y:.1f}" width="96" height="{quadril - tronco_y + 14:.1f}" rx="30" '
                 f'fill="{p.roupa}" stroke="{p.contorno}" stroke-width="7"/>')
    corpo.append(_membro(12, quadril, pd[0], pd[1], 90, 85, p.calca, 30, p.contorno))
    corpo.append(_membro(18, tronco_y + 22, bd[0], bd[1], 75, 70, p.roupa, 24, p.contorno))
    for bx, ang in ((-18, be), (18, bd)):
        jx, jy = _ponta(bx, tronco_y + 22, ang[0], 75)
        mx, my = _ponta(jx, jy, ang[0] + ang[1], 78)
        corpo.append(f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="15" fill="{p.pele}" stroke="{p.contorno}" stroke-width="6"/>')
    # cabeça
    cy = tronco_y - 62
    inclina = -10 if p.acao == "pensar" else 0
    cab = [f'<rect x="-14" y="{tronco_y - 22:.1f}" width="28" height="30" fill="{p.pele}" stroke="{p.contorno}" stroke-width="6"/>',
           f'<circle cx="0" cy="{cy:.1f}" r="58" fill="{p.pele}" stroke="{p.contorno}" stroke-width="7"/>']
    if p.penteado == "curto":
        cab.append(f'<path d="M-58 {cy - 4:.1f} A58 58 0 0 1 58 {cy - 4:.1f} Q30 {cy - 30:.1f} -58 {cy - 4:.1f} Z" '
                   f'fill="{p.cabelo}" stroke="{p.contorno}" stroke-width="6"/>')
    elif p.penteado == "longo":
        cab.insert(1, f'<path d="M-62 {cy:.1f} Q-70 {cy + 90:.1f} -40 {cy + 95:.1f} L40 {cy + 95:.1f} Q70 {cy + 90:.1f} 62 {cy:.1f} '
                      f'A62 62 0 0 0 -62 {cy:.1f} Z" fill="{p.cabelo}" stroke="{p.contorno}" stroke-width="6"/>')
        cab.append(f'<path d="M-58 {cy - 6:.1f} A58 58 0 0 1 58 {cy - 6:.1f} Q0 {cy - 34:.1f} -58 {cy - 6:.1f} Z" fill="{p.cabelo}"/>')
    elif p.penteado == "coque":
        cab.insert(1, f'<circle cx="0" cy="{cy - 66:.1f}" r="26" fill="{p.cabelo}" stroke="{p.contorno}" stroke-width="6"/>')
        cab.append(f'<path d="M-58 {cy - 4:.1f} A58 58 0 0 1 58 {cy - 4:.1f} Q0 {cy - 24:.1f} -58 {cy - 4:.1f} Z" fill="{p.cabelo}"/>')
    # rosto (desloca para o lado do olhar)
    ox = 0 if p.olhar == "frente" and p.andar_ate is None else 14 * sentido
    piscando = (t % 3.4) < 0.13
    ex = p.expressao if p.acao != "assustado" else "surpreso"
    olho_r = 11 if ex == "surpreso" else 8
    for dx in (-22, 22):
        if piscando:
            cab.append(f'<line x1="{dx + ox - 9}" y1="{cy - 6:.1f}" x2="{dx + ox + 9}" y2="{cy - 6:.1f}" '
                       f'stroke="{p.contorno}" stroke-width="5" stroke-linecap="round"/>')
        elif ex == "feliz":
            cab.append(f'<path d="M{dx + ox - 9} {cy - 3:.1f} Q{dx + ox} {cy - 16:.1f} {dx + ox + 9} {cy - 3:.1f}" '
                       f'stroke="{p.contorno}" stroke-width="5" fill="none" stroke-linecap="round"/>')
        else:
            cab.append(f'<circle cx="{dx + ox}" cy="{cy - 6:.1f}" r="{olho_r}" fill="#ffffff" stroke="{p.contorno}" stroke-width="3"/>'
                       f'<circle cx="{dx + ox + 3 * sentido}" cy="{cy - 5:.1f}" r="{olho_r * 0.5:.1f}" fill="{p.contorno}"/>')
        if ex in ("bravo", "triste", "pensativo"):
            inc = {"bravo": 1, "triste": -1, "pensativo": 0.4}[ex] * (1 if dx < 0 else -1)
            cab.append(f'<line x1="{dx + ox - 12}" y1="{cy - 24 - inc * 6:.1f}" x2="{dx + ox + 12}" y2="{cy - 24 + inc * 6:.1f}" '
                       f'stroke="{p.contorno}" stroke-width="6" stroke-linecap="round"/>')
    boca_y = cy + 26
    aberta = p.falando and (math.sin(2 * math.pi * t * 7.3) + math.sin(2 * math.pi * t * 4.1)) > 0
    if aberta or ex == "surpreso":
        cab.append(f'<ellipse cx="{ox}" cy="{boca_y:.1f}" rx="{12 if ex != "surpreso" else 10}" '
                   f'ry="{9 if ex != "surpreso" else 14}" fill="#5a1a1a" stroke="{p.contorno}" stroke-width="4"/>')
    elif ex == "feliz":
        cab.append(f'<path d="M{ox - 20} {boca_y - 4:.1f} Q{ox} {boca_y + 18:.1f} {ox + 20} {boca_y - 4:.1f}" '
                   f'stroke="{p.contorno}" stroke-width="6" fill="none" stroke-linecap="round"/>')
    elif ex in ("triste", "bravo"):
        cab.append(f'<path d="M{ox - 18} {boca_y + 8:.1f} Q{ox} {boca_y - 8:.1f} {ox + 18} {boca_y + 8:.1f}" '
                   f'stroke="{p.contorno}" stroke-width="6" fill="none" stroke-linecap="round"/>')
    else:
        cab.append(f'<line x1="{ox - 14}" y1="{boca_y:.1f}" x2="{ox + 14}" y2="{boca_y:.1f}" stroke="{p.contorno}" '
                   f'stroke-width="6" stroke-linecap="round"/>')
    if p.acessorio == "chapeu":
        cab.append(f'<rect x="-80" y="{cy - 52:.1f}" width="160" height="16" rx="6" fill="#4a3a2a" stroke="{p.contorno}" stroke-width="5"/>'
                   f'<rect x="-48" y="{cy - 100:.1f}" width="96" height="54" rx="14" fill="#4a3a2a" stroke="{p.contorno}" stroke-width="5"/>')
    elif p.acessorio == "cartola":
        cab.append(f'<rect x="-74" y="{cy - 54:.1f}" width="148" height="14" fill="#151515"/>'
                   f'<rect x="-44" y="{cy - 140:.1f}" width="88" height="90" fill="#151515" stroke="#333" stroke-width="4"/>')
    elif p.acessorio == "oculos":
        cab.append(f'<g fill="none" stroke="{p.contorno}" stroke-width="5"><circle cx="{-22 + ox}" cy="{cy - 6:.1f}" r="16"/>'
                   f'<circle cx="{22 + ox}" cy="{cy - 6:.1f}" r="16"/><line x1="{-6 + ox}" y1="{cy - 6:.1f}" x2="{6 + ox}" y2="{cy - 6:.1f}"/></g>')
    elif p.acessorio == "capacete":
        cab.append(f'<path d="M-66 {cy - 10:.1f} A66 66 0 0 1 66 {cy - 10:.1f} Z" fill="#d9a400" stroke="{p.contorno}" stroke-width="6"/>')
    elif p.acessorio == "bigode":
        cab.append(f'<path d="M{ox - 26} {boca_y - 8:.1f} Q{ox - 10} {boca_y - 22:.1f} {ox} {boca_y - 10:.1f} '
                   f'Q{ox + 10} {boca_y - 22:.1f} {ox + 26} {boca_y - 8:.1f} Q{ox} {boca_y - 4:.1f} {ox - 26} {boca_y - 8:.1f} Z" fill="{p.cabelo}"/>')
    escala = p.escala * H / 1000
    vira = -1 if sentido < 0 else 1
    return (f'<g transform="translate({x * W:.1f} {p.y * H:.1f}) scale({escala * vira:.4f} {escala:.4f})">'
            f'<ellipse cx="0" cy="6" rx="80" ry="14" fill="#000" fill-opacity=".18"/>{"".join(corpo)}'
            f'<g transform="rotate({inclina} 0 {cy:.1f})">{"".join(cab)}</g></g>')


# ---------------------------------------------------------------- gráficos e dados

class Caixa(BaseModel):
    x: float = Field(0.1, ge=0, le=1)
    y: float = Field(0.2, ge=0, le=1)
    largura: float = Field(0.8, gt=0, le=1)
    altura: float = Field(0.6, gt=0, le=1)


class ItemBarra(BaseModel):
    rotulo: str = Field(max_length=40)
    valor: float
    cor: str | None = Field(None, pattern=COR)


class GraficoBarras(Caixa):
    itens: list[ItemBarra] = Field(min_length=1, max_length=12)
    unidade: str = Field("", max_length=12)
    titulo: str = Field("", max_length=80)
    cor: str = Field("#E8E8E8", pattern=COR)
    cor_texto: str = Field("#FFFFFF", pattern=COR)
    fonte: str = "Montserrat"
    horizontal: bool = True
    duracao_s: float = Field(2.5, gt=0, le=30)


def grafico_barras(g: GraficoBarras, t: float, W: int, H: int) -> str:
    x0, y0, w, h = g.x * W, g.y * H, g.largura * W, g.altura * H
    maior = max(abs(i.valor) for i in g.itens) or 1
    n = len(g.itens)
    partes = []
    topo = 0
    if g.titulo:
        partes.append(f'<text x="{x0:.0f}" y="{y0 + h * 0.08:.0f}" font-family="{g.fonte}" font-weight="800" '
                      f'font-size="{h * 0.09:.0f}" fill="{g.cor_texto}">{_esc(g.titulo)}</text>')
        topo = h * 0.16
    area_y, area_h = y0 + topo, h - topo
    for k, it in enumerate(g.itens):
        p = _suave((t - k * 0.25) / g.duracao_s)
        cor = it.cor or g.cor
        valor = it.valor * p
        texto = f"{valor:,.0f}".replace(",", ".") if abs(it.valor) >= 10 else f"{valor:.1f}".replace(".", ",")
        if g.horizontal:
            faixa = area_h / n
            by = area_y + k * faixa + faixa * 0.18
            bh = faixa * 0.64
            rot_w = w * 0.36
            bw = (w - rot_w - w * 0.16) * abs(it.valor) / maior * p
            partes.append(f'<text x="{x0 + rot_w - 16:.0f}" y="{by + bh * 0.68:.0f}" text-anchor="end" font-family="{g.fonte}" '
                          f'font-size="{min(bh * 0.5, rot_w / max(6, len(it.rotulo)) * 1.5):.0f}" fill="{g.cor_texto}">{_esc(it.rotulo)}</text>'
                          f'<rect x="{x0 + rot_w:.0f}" y="{by:.0f}" width="{max(bw, 0.1):.1f}" height="{bh:.0f}" fill="{cor}"/>'
                          f'<text x="{x0 + rot_w + bw + 14:.0f}" y="{by + bh * 0.7:.0f}" font-family="{g.fonte}" font-weight="800" '
                          f'font-size="{bh * 0.56:.0f}" fill="{g.cor_texto}" opacity="{min(1, p * 3):.2f}">{texto} {_esc(g.unidade)}</text>')
        else:
            faixa = w / n
            bw = faixa * 0.6
            bx = x0 + k * faixa + faixa * 0.2
            base = area_y + area_h * 0.86
            bh = area_h * 0.72 * abs(it.valor) / maior * p
            partes.append(f'<rect x="{bx:.0f}" y="{base - bh:.1f}" width="{bw:.0f}" height="{max(bh, 0.1):.1f}" fill="{cor}"/>'
                          f'<text x="{bx + bw / 2:.0f}" y="{base + area_h * 0.09:.0f}" text-anchor="middle" font-family="{g.fonte}" '
                          f'font-size="{area_h * 0.06:.0f}" fill="{g.cor_texto}">{_esc(it.rotulo)}</text>'
                          f'<text x="{bx + bw / 2:.0f}" y="{base - bh - 14:.1f}" text-anchor="middle" font-family="{g.fonte}" '
                          f'font-weight="800" font-size="{area_h * 0.07:.0f}" fill="{g.cor_texto}" opacity="{min(1, p * 3):.2f}">'
                          f'{texto}{_esc(g.unidade)}</text>')
    return "".join(partes)


class GraficoLinha(Caixa):
    valores: list[float] = Field(min_length=2, max_length=60)
    rotulos: list[str] = Field(default_factory=list, max_length=60)
    titulo: str = Field("", max_length=80)
    cor: str = Field("#FFFFFF", pattern=COR)
    cor_texto: str = Field("#FFFFFF", pattern=COR)
    fonte: str = "Montserrat"
    duracao_s: float = Field(3.0, gt=0, le=30)


def grafico_linha(g: GraficoLinha, t: float, W: int, H: int) -> str:
    x0, y0, w, h = g.x * W, g.y * H, g.largura * W, g.altura * H
    lo, hi = min(g.valores), max(g.valores)
    amp = (hi - lo) or 1
    n = len(g.valores)
    pts = [(x0 + w * k / (n - 1), y0 + h * 0.9 - h * 0.75 * (v - lo) / amp) for k, v in enumerate(g.valores)]
    p = _suave(t / g.duracao_s)
    alvo = p * (n - 1)
    k = int(alvo)
    vis = pts[:k + 1]
    if k < n - 1:
        f = alvo - k
        vis.append((pts[k][0] + (pts[k + 1][0] - pts[k][0]) * f, pts[k][1] + (pts[k + 1][1] - pts[k][1]) * f))
    d = "M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in vis)
    area = d + f" L{vis[-1][0]:.1f} {y0 + h * 0.9:.1f} L{x0:.1f} {y0 + h * 0.9:.1f} Z"
    partes = [f'<line x1="{x0:.0f}" y1="{y0 + h * 0.9:.0f}" x2="{x0 + w:.0f}" y2="{y0 + h * 0.9:.0f}" stroke="{g.cor_texto}" '
              f'stroke-opacity=".4" stroke-width="3"/>',
              f'<path d="{area}" fill="{g.cor}" fill-opacity=".14"/>',
              f'<path d="{d}" stroke="{g.cor}" stroke-width="{max(4, h * 0.012):.1f}" fill="none" stroke-linejoin="round" stroke-linecap="round"/>',
              f'<circle cx="{vis[-1][0]:.1f}" cy="{vis[-1][1]:.1f}" r="{max(8, h * 0.02):.1f}" fill="{g.cor}"/>']
    if g.titulo:
        partes.append(f'<text x="{x0:.0f}" y="{y0 + h * 0.06:.0f}" font-family="{g.fonte}" font-weight="800" '
                      f'font-size="{h * 0.08:.0f}" fill="{g.cor_texto}">{_esc(g.titulo)}</text>')
    for k2, r in enumerate(g.rotulos[:n]):
        if pts[k2][0] <= vis[-1][0] + 1:
            partes.append(f'<text x="{pts[k2][0]:.0f}" y="{y0 + h * 0.99:.0f}" text-anchor="middle" font-family="{g.fonte}" '
                          f'font-size="{h * 0.05:.0f}" fill="{g.cor_texto}" fill-opacity=".8">{_esc(r)}</text>')
    return "".join(partes)


class Contador(BaseModel):
    de: float = 0
    ate: float
    casas: int = Field(0, ge=0, le=3)
    prefixo: str = Field("", max_length=12)
    sufixo: str = Field("", max_length=16)
    rotulo: str = Field("", max_length=60)
    x: float = Field(0.5, ge=0, le=1)
    y: float = Field(0.5, ge=0, le=1)
    tamanho: float = Field(0.16, gt=0, le=0.6, description="fração da altura")
    cor: str = Field("#FFFFFF", pattern=COR)
    fonte: str = "Anton"
    duracao_s: float = Field(2.0, gt=0, le=30)


def contador(c: Contador, t: float, W: int, H: int) -> str:
    v = c.de + (c.ate - c.de) * _suave(t / c.duracao_s)
    num = f"{v:,.{c.casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    tam = c.tamanho * H
    rot = (f'<text x="{c.x * W:.0f}" y="{c.y * H + tam * 0.55:.0f}" text-anchor="middle" font-family="Montserrat" '
           f'font-weight="800" font-size="{tam * 0.24:.0f}" fill="{c.cor}" fill-opacity=".8">{_esc(c.rotulo)}</text>') if c.rotulo else ""
    return (f'<text x="{c.x * W:.0f}" y="{c.y * H:.0f}" text-anchor="middle" font-family="{c.fonte}" font-size="{tam:.0f}" '
            f'fill="{c.cor}">{_esc(c.prefixo)}{num}{_esc(c.sufixo)}</text>{rot}')


class TextoCinetico(BaseModel):
    texto: str = Field(max_length=200)
    efeito: Literal["maquina", "palavras", "subir", "escala", "letras"] = "palavras"
    x: float = Field(0.5, ge=0, le=1)
    y: float = Field(0.5, ge=0, le=1)
    tamanho: float = Field(0.09, gt=0, le=0.4)
    cor: str = Field("#FFFFFF", pattern=COR)
    destaque: str | None = Field(None, pattern=COR, description="cor da última palavra")
    fonte: str = "Montserrat"
    alinhar: Literal["centro", "esquerda"] = "centro"
    velocidade: float = Field(1.0, gt=0, le=5)


def texto_cinetico(k: TextoCinetico, t: float, W: int, H: int) -> str:
    tam = k.tamanho * H
    anc = "middle" if k.alinhar == "centro" else "start"
    peso = ' font-weight="800"' if k.fonte in ("Montserrat", "Poppins") else ""
    base = f'font-family="{k.fonte}"{peso} font-size="{tam:.0f}" text-anchor="{anc}"'
    tt = t * k.velocidade
    if k.efeito == "maquina":
        n = int(tt * 18)
        cursor = "▍" if int(t * 2) % 2 == 0 else ""
        return f'<text x="{k.x * W:.0f}" y="{k.y * H:.0f}" {base} fill="{k.cor}">{_esc(k.texto[:n])}{cursor}</text>'
    palavras = k.texto.split()
    spans = []
    for i, p in enumerate(palavras):
        e = _suave((tt - i * 0.18) / 0.35)
        cor = k.destaque if (k.destaque and i == len(palavras) - 1) else k.cor
        if k.efeito == "subir":
            spans.append(f'<tspan fill="{cor}" fill-opacity="{e:.2f}" dy="{(1 - e) * tam * 0.4 if i == 0 else 0:.1f}">{_esc(p)} </tspan>')
        elif k.efeito == "escala":
            spans.append(f'<tspan fill="{cor}" fill-opacity="{e:.2f}" font-size="{tam * (0.6 + 0.4 * e):.0f}">{_esc(p)} </tspan>')
        else:
            spans.append(f'<tspan fill="{cor}" fill-opacity="{e:.2f}">{_esc(p)} </tspan>')
    return f'<text x="{k.x * W:.0f}" y="{k.y * H:.0f}" {base}>{"".join(spans)}</text>'


class MapaRota(BaseModel):
    pontos: list[list[float]] = Field(min_length=2, max_length=40, description="[[x, y], ...] em frações do quadro")
    rotulos: list[str] = Field(default_factory=list, max_length=40)
    cor: str = Field("#C0392B", pattern=COR)
    cor_texto: str = Field("#1A1A1A", pattern=COR)
    tracejado: bool = True
    largura: float = Field(0.008, gt=0, le=0.05)
    duracao_s: float = Field(2.5, gt=0, le=30)
    marcador: bool = True


def mapa_rota(m: MapaRota, t: float, W: int, H: int) -> str:
    pts = [(a * W, b * H) for a, b in (p[:2] for p in m.pontos)]
    segs = [math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    total = sum(segs) or 1
    alvo = _suave(t / m.duracao_s) * total
    vis, acum = [pts[0]], 0.0
    for i, s in enumerate(segs):
        if acum + s <= alvo:
            vis.append(pts[i + 1])
            acum += s
        else:
            f = (alvo - acum) / s if s else 0
            vis.append((pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f))
            break
    lw = m.largura * H
    d = "M" + " L".join(f"{a:.1f} {b:.1f}" for a, b in vis)
    tr = f' stroke-dasharray="{lw * 3:.0f} {lw * 1.6:.0f}"' if m.tracejado else ""
    partes = [f'<path d="{d}" stroke="{m.cor}" stroke-width="{lw:.1f}" fill="none" stroke-linecap="round" stroke-linejoin="round"{tr}/>']
    acum = 0.0
    for i, (a, b) in enumerate(pts):
        if i > 0:
            acum += segs[i - 1]
        if acum <= alvo + 1:
            partes.append(f'<circle cx="{a:.1f}" cy="{b:.1f}" r="{lw * 1.6:.1f}" fill="{m.cor}" stroke="#ffffff" stroke-width="{lw * 0.4:.1f}"/>')
            if i < len(m.rotulos) and m.rotulos[i]:
                partes.append(f'<text x="{a + lw * 2.5:.1f}" y="{b - lw * 2:.1f}" font-family="Montserrat" font-weight="800" '
                              f'font-size="{H * 0.035:.0f}" fill="{m.cor_texto}">{_esc(m.rotulos[i])}</text>')
    if m.marcador and alvo < total:
        a, b = vis[-1]
        pulso = 1 + 0.3 * math.sin(t * 9)
        partes.append(f'<circle cx="{a:.1f}" cy="{b:.1f}" r="{lw * 2.2 * pulso:.1f}" fill="{m.cor}" fill-opacity=".5"/>')
    return "".join(partes)


class LinhaDoTempo(Caixa):
    eventos: list[list[str]] = Field(min_length=2, max_length=10, description="[[ano, texto], ...]")
    cor: str = Field("#FFFFFF", pattern=COR)
    destaque: str = Field("#C0392B", pattern=COR)
    fonte: str = "Montserrat"
    duracao_s: float = Field(3.0, gt=0, le=30)


def linha_do_tempo(lt: LinhaDoTempo, t: float, W: int, H: int) -> str:
    x0, w, yb = lt.x * W, lt.largura * W, (lt.y + lt.altura / 2) * H
    p = _suave(t / lt.duracao_s)
    n = len(lt.eventos)
    partes = [f'<line x1="{x0:.0f}" y1="{yb:.0f}" x2="{x0 + w * p:.0f}" y2="{yb:.0f}" stroke="{lt.cor}" stroke-width="6"/>']
    for i, ev in enumerate(lt.eventos):
        ano, texto = (ev + ["", ""])[:2]
        px = x0 + w * (i / (n - 1))
        e = _suave((p * (n - 1) - i + 0.3) / 0.6)
        if e <= 0:
            continue
        lado = -1 if i % 2 == 0 else 1
        ancora = "start" if i == 0 else "end" if i == n - 1 else "middle"
        tx = px - 14 if i == 0 else px + 14 if i == n - 1 else px
        partes.append(f'<circle cx="{px:.0f}" cy="{yb:.0f}" r="{14 * e:.1f}" fill="{lt.destaque}" stroke="{lt.cor}" stroke-width="4"/>'
                      f'<text x="{tx:.0f}" y="{yb + lado * H * 0.06 + (8 if lado > 0 else 0):.0f}" text-anchor="{ancora}" '
                      f'font-family="Anton" font-size="{H * 0.05:.0f}" fill="{lt.cor}" fill-opacity="{e:.2f}">{_esc(ano)}</text>'
                      f'<text x="{tx:.0f}" y="{yb + lado * H * 0.11 + (8 if lado > 0 else 0):.0f}" text-anchor="{ancora}" '
                      f'font-family="{lt.fonte}" font-size="{H * 0.028:.0f}" fill="{lt.cor}" fill-opacity="{e * 0.85:.2f}">{_esc(texto)}</text>')
    return "".join(partes)


class Hud(BaseModel):
    estilo: Literal["alvo", "scanner", "grade", "radar"] = "alvo"
    x: float = Field(0.5, ge=0, le=1)
    y: float = Field(0.5, ge=0, le=1)
    tamanho: float = Field(0.3, gt=0, le=1)
    cor: str = Field("#7CFFB2", pattern=COR)
    texto: str = Field("", max_length=60)


def hud(u: Hud, t: float, W: int, H: int) -> str:
    cx, cy, r = u.x * W, u.y * H, u.tamanho * H / 2
    c = u.cor
    if u.estilo == "alvo":
        a = (t * 40) % 360
        return (f'<g fill="none" stroke="{c}" stroke-width="4"><circle cx="{cx:.0f}" cy="{cy:.0f}" r="{r:.0f}" stroke-dasharray="40 18" '
                f'transform="rotate({a:.1f} {cx:.0f} {cy:.0f})"/><circle cx="{cx:.0f}" cy="{cy:.0f}" r="{r * 0.55:.0f}"/>'
                f'<line x1="{cx - r * 1.2:.0f}" y1="{cy:.0f}" x2="{cx - r * 0.3:.0f}" y2="{cy:.0f}"/>'
                f'<line x1="{cx + r * 0.3:.0f}" y1="{cy:.0f}" x2="{cx + r * 1.2:.0f}" y2="{cy:.0f}"/></g>'
                + (f'<text x="{cx + r * 1.1:.0f}" y="{cy - r * 0.9:.0f}" font-family="Share Tech Mono" font-size="{H * 0.03:.0f}" '
                   f'fill="{c}">{_esc(u.texto)}</text>' if u.texto else ""))
    if u.estilo == "scanner":
        y = cy - r + (2 * r) * ((t * 0.6) % 1)
        return (f'<rect x="{cx - r * 1.6:.0f}" y="{cy - r:.0f}" width="{r * 3.2:.0f}" height="{2 * r:.0f}" fill="none" stroke="{c}" stroke-width="3"/>'
                f'<line x1="{cx - r * 1.6:.0f}" y1="{y:.1f}" x2="{cx + r * 1.6:.0f}" y2="{y:.1f}" stroke="{c}" stroke-width="5"/>'
                f'<rect x="{cx - r * 1.6:.0f}" y="{y - 40:.1f}" width="{r * 3.2:.0f}" height="40" fill="{c}" fill-opacity=".15"/>')
    if u.estilo == "radar":
        a = math.radians((t * 120) % 360)
        return (f'<g fill="none" stroke="{c}" stroke-width="3">' + "".join(
            f'<circle cx="{cx:.0f}" cy="{cy:.0f}" r="{r * f:.0f}" stroke-opacity=".5"/>' for f in (0.33, 0.66, 1))
            + f'<line x1="{cx:.0f}" y1="{cy:.0f}" x2="{cx + math.cos(a) * r:.1f}" y2="{cy + math.sin(a) * r:.1f}" stroke-width="5"/></g>')
    passo = H / 12
    off = (t * 40) % passo
    linhas = "".join(f'<line x1="0" y1="{y + off:.0f}" x2="{W}" y2="{y + off:.0f}"/>' for y in [k * passo for k in range(13)])
    colunas = "".join(f'<line x1="{x:.0f}" y1="0" x2="{x:.0f}" y2="{H}"/>' for x in [k * passo for k in range(int(W / passo) + 1)])
    return f'<g stroke="{c}" stroke-opacity=".18" stroke-width="2">{linhas}{colunas}</g>'


class Particulas(BaseModel):
    tipo: Literal["fumaca", "poeira", "chuva", "neve", "faiscas", "brasas", "bolhas", "vapor"] = "poeira"
    quantidade: int = Field(40, ge=1, le=300)
    cor: str | None = Field(None, pattern=COR)
    area: Caixa = Field(default_factory=lambda: Caixa(x=0, y=0, largura=1, altura=1))
    semente: int = 7
    intensidade: float = Field(1.0, gt=0, le=3)


_COR_PART = {"fumaca": "#8A8A8A", "poeira": "#D8CBA8", "chuva": "#AFC6D8", "neve": "#FFFFFF", "faiscas": "#FFC34D",
             "brasas": "#FF7A2E", "bolhas": "#CFEFFF", "vapor": "#EDEDED"}


def particulas(pa: Particulas, t: float, W: int, H: int) -> str:
    rnd = random.Random(pa.semente)
    ax, ay, aw, ah = pa.area.x * W, pa.area.y * H, pa.area.largura * W, pa.area.altura * H
    cor = pa.cor or _COR_PART[pa.tipo]
    out = []
    for _ in range(pa.quantidade):
        x0, y0, vel, tam, fase = rnd.random(), rnd.random(), 0.5 + rnd.random(), rnd.random(), rnd.random()
        if pa.tipo in ("fumaca", "vapor"):
            vida = 4.0 / pa.intensidade
            idade = ((t + fase * vida) % vida) / vida
            x = ax + aw * (x0 * 0.4 + 0.3) + math.sin(t * 0.8 + fase * 6) * aw * 0.05 + idade * aw * 0.08
            y = ay + ah * (1 - idade * vel * 0.9)
            r = (H * 0.02 + tam * H * 0.03) * (1 + idade * 2.5)
            op = (0.5 if pa.tipo == "fumaca" else 0.35) * (1 - idade) * min(1, idade * 5)
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{cor}" fill-opacity="{op:.3f}"/>')
        elif pa.tipo in ("chuva",):
            y = ay + ((y0 * ah + t * H * 1.6 * vel * pa.intensidade) % ah)
            x = ax + (x0 * aw + (y - ay) * 0.15) % aw
            out.append(f'<line x1="{x:.1f}" y1="{y:.1f}" x2="{x + H * 0.008:.1f}" y2="{y + H * 0.05:.1f}" stroke="{cor}" '
                       f'stroke-opacity=".55" stroke-width="2"/>')
        elif pa.tipo == "neve":
            y = ay + ((y0 * ah + t * H * 0.08 * vel) % ah)
            x = ax + (x0 * aw + math.sin(t + fase * 6) * W * 0.02) % aw
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{2 + tam * 4:.1f}" fill="{cor}" fill-opacity=".85"/>')
        elif pa.tipo == "faiscas":
            vida = 1.2
            idade = ((t * pa.intensidade + fase * vida) % vida) / vida
            ox, oy = ax + aw * 0.5, ay + ah * 0.6
            ang = -math.pi / 2 + (x0 - 0.5) * 2.2
            v = H * 0.5 * vel
            x = ox + math.cos(ang) * v * idade
            y = oy + math.sin(ang) * v * idade + 0.5 * H * 1.4 * idade * idade
            out.append(f'<line x1="{x:.1f}" y1="{y:.1f}" x2="{x - math.cos(ang) * 14:.1f}" y2="{y - math.sin(ang) * 14:.1f}" '
                       f'stroke="{cor}" stroke-width="3" stroke-opacity="{1 - idade:.2f}"/>')
        elif pa.tipo == "brasas":
            y = ay + ah - ((y0 * ah + t * H * 0.12 * vel) % ah)
            x = ax + (x0 * aw + math.sin(t * 2 + fase * 9) * W * 0.01) % aw
            brilho = 0.5 + 0.5 * math.sin(t * 8 + fase * 20)
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{2 + tam * 3:.1f}" fill="{cor}" fill-opacity="{0.4 + 0.6 * brilho:.2f}"/>')
        elif pa.tipo == "bolhas":
            y = ay + ah - ((y0 * ah + t * H * 0.15 * vel) % ah)
            x = ax + x0 * aw + math.sin(t * 2 + fase * 6) * W * 0.008
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{4 + tam * 12:.1f}" fill="none" stroke="{cor}" stroke-width="2" stroke-opacity=".6"/>')
        else:  # poeira
            x = ax + (x0 * aw + t * W * 0.01 * vel) % aw
            y = ay + (y0 * ah + math.sin(t * 0.7 + fase * 6) * H * 0.02) % ah
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{1.5 + tam * 2.5:.1f}" fill="{cor}" fill-opacity="{0.25 + 0.4 * tam:.2f}"/>')
    return "".join(out)


TIPOS = {
    "personagem": (Personagem, lambda d, t, dur, W, H: personagem(d, t, dur, W, H)),
    "grafico_barras": (GraficoBarras, lambda d, t, dur, W, H: grafico_barras(d, t, W, H)),
    "grafico_linha": (GraficoLinha, lambda d, t, dur, W, H: grafico_linha(d, t, W, H)),
    "contador": (Contador, lambda d, t, dur, W, H: contador(d, t, W, H)),
    "texto_cinetico": (TextoCinetico, lambda d, t, dur, W, H: texto_cinetico(d, t, W, H)),
    "mapa_rota": (MapaRota, lambda d, t, dur, W, H: mapa_rota(d, t, W, H)),
    "linha_do_tempo": (LinhaDoTempo, lambda d, t, dur, W, H: linha_do_tempo(d, t, W, H)),
    "hud": (Hud, lambda d, t, dur, W, H: hud(d, t, W, H)),
    "particulas": (Particulas, lambda d, t, dur, W, H: particulas(d, t, W, H)),
}


def regiao(tipo: str, m: BaseModel, W: int, H: int) -> tuple[int, int, int, int]:
    """Retângulo (x0, y0, x1, y1) onde a primitiva pode desenhar: rasterizar só ele é muito mais rápido."""
    def caixa(x0, y0, x1, y1):
        x0, x1 = sorted((x0, x1))
        y0, y1 = sorted((y0, y1))
        return (max(0, int(x0)), max(0, int(y0)), min(W, int(math.ceil(x1))), min(H, int(math.ceil(y1))))

    if tipo == "personagem":
        alt = 0.62 * m.escala * H
        xs = [m.x * W] + ([m.andar_ate * W] if m.andar_ate is not None else [])
        return caixa(min(xs) - alt * 0.45, m.y * H - alt, max(xs) + alt * 0.45, m.y * H + alt * 0.06)
    if tipo in ("grafico_barras", "grafico_linha", "linha_do_tempo"):
        return caixa(m.x * W - W * 0.12, m.y * H - H * 0.06, (m.x + m.largura) * W + W * 0.18, (m.y + m.altura) * H + H * 0.1)
    if tipo == "contador":
        tam = m.tamanho * H
        return caixa(m.x * W - tam * 4, m.y * H - tam * 1.1, m.x * W + tam * 4, m.y * H + tam * 0.75)
    if tipo == "texto_cinetico":
        tam = m.tamanho * H
        return caixa(0, m.y * H - tam * 1.4, W, m.y * H + tam * 0.6)
    if tipo == "mapa_rota":
        xs, ys = [p[0] * W for p in m.pontos], [p[1] * H for p in m.pontos]
        return caixa(min(xs) - H * 0.05, min(ys) - H * 0.08, max(xs) + W * 0.2, max(ys) + H * 0.05)
    if tipo == "hud":
        r = m.tamanho * H / 2
        return (0, 0, W, H) if m.estilo == "grade" else caixa(m.x * W - r * 1.8, m.y * H - r * 1.2,
                                                              m.x * W + r * 1.8 + W * 0.2, m.y * H + r * 1.2)
    if tipo == "particulas":
        a = m.area
        extra = H * 0.15
        return caixa(a.x * W - extra, a.y * H - extra * 2, (a.x + a.largura) * W + extra, (a.y + a.altura) * H + extra)
    return (0, 0, W, H)


def validar(tipo: str, dados: dict) -> BaseModel:
    if tipo not in TIPOS:
        raise ValueError(f"primitiva desconhecida: {tipo} (use {', '.join(TIPOS)})")
    return TIPOS[tipo][0].model_validate(dados)


def svg_quadro(tipo: str, modelo: BaseModel, t: float, dur: float, W: int, H: int) -> str:
    corpo = TIPOS[tipo][1](modelo, t, dur, W, H)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">{corpo}</svg>'


def esquemas() -> dict:
    """Formato de cada primitiva, para o agente."""
    return {nome: modelo.model_json_schema() for nome, (modelo, _) in TIPOS.items()}
