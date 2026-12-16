"""Arte vetorial do vídeo de demonstração (o polvo de três corações).

Serve de exemplo do formato que o agente usa: camadas SVG com profundidade, entrada e movimento.
"""

from __future__ import annotations

import math

from lampworks.producao.roteiro import Arte, Camada, SomCena


def _svg(w: int, h: int, corpo: str) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">{corpo}</svg>'


def _mar(w: int, h: int, claro: str = "#1f6f8b", escuro: str = "#06202e") -> str:
    raios = "".join(f'<polygon points="{x},0 {x + w * .08},0 {x + w * .25},{h} {x + w * .1},{h}" fill="#ffffff" opacity=".05"/>'
                    for x in (w * .05, w * .4, w * .7))
    return _svg(w, h, f'<defs><linearGradient id="m" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{claro}"/>'
                      f'<stop offset="1" stop-color="{escuro}"/></linearGradient></defs>'
                      f'<rect width="{w}" height="{h}" fill="url(#m)"/>{raios}'
                      f'<path d="M0 {h * .9} Q {w * .3} {h * .84} {w * .55} {h * .9} T {w} {h * .88} V {h} H 0 Z" fill="#0b2d22"/>')


def _polvo(cx: float, cy: float, r: float, cor: str = "#e0603f", olho: bool = True) -> str:
    tent = []
    for k in range(8):
        a = math.pi * (0.15 + 0.7 * k / 7)
        x0, y0 = cx + math.cos(a) * r * .55, cy + r * .45
        x1, y1 = cx + math.cos(a) * r * 1.6, cy + r * 1.3 + (k % 2) * r * .3
        x2, y2 = cx + math.cos(a) * r * 2.1, cy + r * 2.0
        tent.append(f'<path d="M{x0:.0f} {y0:.0f} Q {x1:.0f} {y1:.0f} {x2:.0f} {y2:.0f}" stroke="{cor}" '
                    f'stroke-width="{r * .22:.0f}" stroke-linecap="round" fill="none"/>')
    olhos = (f'<circle cx="{cx - r * .32:.0f}" cy="{cy + r * .05:.0f}" r="{r * .16:.0f}" fill="#fff"/>'
             f'<circle cx="{cx + r * .32:.0f}" cy="{cy + r * .05:.0f}" r="{r * .16:.0f}" fill="#fff"/>'
             f'<circle cx="{cx - r * .3:.0f}" cy="{cy + r * .08:.0f}" r="{r * .08:.0f}" fill="#111"/>'
             f'<circle cx="{cx + r * .34:.0f}" cy="{cy + r * .08:.0f}" r="{r * .08:.0f}" fill="#111"/>') if olho else ""
    return ("".join(tent) + f'<ellipse cx="{cx:.0f}" cy="{cy - r * .2:.0f}" rx="{r * .75:.0f}" ry="{r:.0f}" fill="{cor}"/>'
            + f'<ellipse cx="{cx - r * .25:.0f}" cy="{cy - r * .6:.0f}" rx="{r * .18:.0f}" ry="{r * .3:.0f}" fill="#fff" opacity=".25"/>'
            + olhos)


def _coracao(cx: float, cy: float, s: float, cor: str) -> str:
    return (f'<path transform="translate({cx:.0f} {cy:.0f}) scale({s:.2f})" fill="{cor}" '
            'd="M0 30 C -40 0 -40 -30 -20 -40 C -8 -46 0 -38 0 -30 C 0 -38 8 -46 20 -40 C 40 -30 40 0 0 30 Z"/>')


def _bolhas(w: int, h: int, n: int = 14) -> str:
    return "".join(f'<circle cx="{(k * 137) % w}" cy="{(k * 251) % h}" r="{6 + (k * 7) % 18}" fill="none" '
                   f'stroke="#cfefff" stroke-width="3" opacity=".5"/>' for k in range(n))


def arte(indice: int, w: int, h: int) -> Arte:
    """Arte da cena `indice` (0 a 5) do roteiro de demonstração, no quadro w x h."""
    m = min(w, h)
    cx, cy = w / 2, h * .45
    bolhas = Camada(svg=_svg(w, h, _bolhas(w, h)), nome="bolhas", profundidade=.9, movimento="flutuar")
    if indice == 0:
        camadas = [Camada(svg=_mar(w, h), nome="mar", profundidade=0),
                   Camada(svg=_svg(w, h, _polvo(cx, cy, m * .16)), nome="polvo", profundidade=.6,
                          entrada="subir", movimento="flutuar", atraso_s=.2, som="whoosh"),
                   Camada(svg=_svg(w, h, "".join(_coracao(cx + dx * m * .12, h * .18, m / 420, "#ff4d6d")
                                                 for dx in (-1, 0, 1))), nome="3 corações", profundidade=1,
                          entrada="crescer", movimento="pulsar", atraso_s=1.0, som="brilho"), bolhas]
        return Arte(tecnica="animacao_2d", camera="zoom_in", camadas=camadas)
    if indice == 1:
        guelras = "".join(f'<path d="M{cx - m * .3:.0f} {cy + k * m * .06:.0f} q {m * .3:.0f} {-m * .05:.0f} {m * .6:.0f} 0" '
                          f'stroke="#ffb199" stroke-width="{m * .02:.0f}" fill="none"/>' for k in range(4))
        camadas = [Camada(svg=_mar(w, h, "#2a5c74", "#0a1c29"), nome="mar", profundidade=0),
                   Camada(svg=_svg(w, h, f'<ellipse cx="{cx:.0f}" cy="{cy + m * .08:.0f}" rx="{m * .38:.0f}" '
                                         f'ry="{m * .3:.0f}" fill="#d9573a"/>' + guelras), nome="guelras",
                          profundidade=.5, entrada="crescer", atraso_s=.1),
                   Camada(svg=_svg(w, h, _coracao(cx - m * .2, h * .2, m / 380, "#ff4d6d")
                                   + _coracao(cx + m * .2, h * .2, m / 380, "#ff4d6d")), nome="2 corações",
                          profundidade=1, entrada="deslizar_esquerda", movimento="pulsar", atraso_s=.8, som="impacto")]
        return Arte(tecnica="animacao_2d", camera="pan_direita", camadas=camadas)
    if indice == 2:
        camadas = [Camada(svg=_mar(w, h), nome="mar", profundidade=0),
                   Camada(svg=_svg(w, h, _polvo(cx, cy - m * .05, m * .2)), nome="polvo", profundidade=.6,
                          entrada="surgir", movimento="balancar"),
                   Camada(svg=_svg(w, h, _coracao(cx, h * .17, m / 300, "#ff4d6d")), nome="1 coração",
                          profundidade=1, entrada="crescer", movimento="pulsar", atraso_s=.9, som="brilho"), bolhas]
        return Arte(tecnica="animacao_2d", camera="zoom_out", camadas=camadas)
    if indice == 3:
        gotas = "".join(f'<path transform="translate({w * (.2 + .15 * k):.0f} {h * .3:.0f}) scale({m / 500:.2f})" '
                        f'd="M0 -40 C 20 -10 30 10 0 40 C -30 10 -20 -10 0 -40 Z" fill="#3a7bff"/>' for k in range(5))
        camadas = [Camada(svg=_mar(w, h, "#0e3d6b", "#020a18"), nome="mar profundo", profundidade=0),
                   Camada(svg=_svg(w, h, gotas), nome="sangue azul", profundidade=.7, entrada="descer",
                          movimento="flutuar", atraso_s=.3, som="vapor"),
                   Camada(svg=_svg(w, h, f'<text x="{w / 2:.0f}" y="{h * .62:.0f}" text-anchor="middle" '
                                         f'font-family="Anton" font-size="{m * .2:.0f}" fill="#b8d8ff">Cu</text>'),
                          nome="cobre", profundidade=1, entrada="desenhar", atraso_s=1.0)]
        return Arte(tecnica="animacao_2d", camera="subir", camadas=camadas)
    if indice == 4:
        pedra = (f'<path d="M{w * .15:.0f} {h * .95:.0f} Q {w * .3:.0f} {h * .55:.0f} {w * .55:.0f} {h * .7:.0f} '
                 f'T {w * .9:.0f} {h * .95:.0f} Z" fill="#4a4a42"/>')
        braco = (f'<path d="M{w * 1.05:.0f} {h * .2:.0f} Q {w * .7:.0f} {h * .35:.0f} {w * .5:.0f} {h * .66:.0f}" '
                 f'stroke="#e0603f" stroke-width="{m * .07:.0f}" stroke-linecap="round" fill="none"/>'
                 + "".join(f'<circle cx="{w * (.95 - .09 * k):.0f}" cy="{h * (.27 + .08 * k):.0f}" r="{m * .015:.0f}" '
                           f'fill="#ffd2c2"/>' for k in range(5)))
        camadas = [Camada(svg=_mar(w, h), nome="mar", profundidade=0),
                   Camada(svg=_svg(w, h, pedra), nome="pedra", profundidade=.3),
                   Camada(svg=_svg(w, h, braco), nome="braço", profundidade=.8, entrada="deslizar_direita",
                          atraso_s=.2, som="whoosh")]
        return Arte(tecnica="animacao_2d", camera="pan_esquerda", camadas=camadas,
                    sons=[SomCena(efeito="clique", em_s=1.0)])
    olho = (f'<ellipse cx="{cx:.0f}" cy="{h / 2:.0f}" rx="{m * .38:.0f}" ry="{m * .24:.0f}" fill="#f4e9d8"/>'
            f'<rect x="{cx - m * .2:.0f}" y="{h / 2 - m * .05:.0f}" width="{m * .4:.0f}" height="{m * .1:.0f}" '
            f'rx="{m * .05:.0f}" fill="#111"/>')
    camadas = [Camada(svg=_svg(w, h, f'<rect width="{w}" height="{h}" fill="#c4502f"/>'), nome="pele", profundidade=0),
               Camada(svg=_svg(w, h, olho), nome="olho", profundidade=.7, entrada="crescer", atraso_s=.1),
               Camada(svg=_svg(w, h, "".join(_coracao(cx + dx * m * .14, h * .15, m / 420, "#ffffff")
                                             for dx in (-1, 0, 1))), nome="3 corações", profundidade=1,
                      entrada="subir", movimento="pulsar", atraso_s=.9, som="sino")]
    return Arte(tecnica="animacao_2d", camera="zoom_in", camadas=camadas)
