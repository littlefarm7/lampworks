"""Gráfico de linha em SVG puro, montado no servidor (sem biblioteca de JavaScript)."""

from __future__ import annotations

import math
from datetime import date


def _redondo(valor: float) -> float:
    """Teto 'bonito' para o eixo (1, 2, 2.5, 5 × 10^n)."""
    if valor <= 0:
        return 1
    potencia = 10 ** math.floor(math.log10(valor))
    for passo in (1, 2, 2.5, 5, 10):
        if valor <= passo * potencia:
            return passo * potencia
    return 10 * potencia


def linha(serie: list[tuple[str, float]], largura: int = 640, altura: int = 200) -> dict | None:
    """Coordenadas de uma série diária. None se houver menos de 2 dias."""
    if len(serie) < 2:
        return None
    esq, dir_, topo, base = 48, 12, 12, 26
    pw, ph = largura - esq - dir_, altura - topo - base
    teto = _redondo(max(v for _, v in serie))
    n = len(serie)
    passo = pw / (n - 1)

    def xy(i: int, v: float) -> tuple[float, float]:
        return round(esq + i * passo, 1), round(topo + ph - (v / teto) * ph, 1)

    pontos = []
    for i, (dia, v) in enumerate(serie):
        x, y = xy(i, v)
        d = date.fromisoformat(dia)
        pontos.append({"x": x, "y": y, "valor": v, "rotulo": d.strftime("%d/%m"),
                       "hit_x": round(max(esq, x - passo / 2), 1), "hit_w": round(passo, 1)})
    caminho = "M" + " L".join(f"{p['x']},{p['y']}" for p in pontos)
    area = f"{caminho} L{pontos[-1]['x']},{topo + ph} L{pontos[0]['x']},{topo + ph} Z"
    marcas_y = [{"y": round(topo + ph - f * ph, 1), "valor": teto * f} for f in (0, 0.5, 1)]
    idx_x = sorted({0, n // 3, 2 * n // 3, n - 1})
    marcas_x = [{"x": pontos[i]["x"], "rotulo": pontos[i]["rotulo"]} for i in idx_x]
    return {"largura": largura, "altura": altura, "caminho": caminho, "area": area, "pontos": pontos,
            "marcas_y": marcas_y, "marcas_x": marcas_x, "topo": topo, "base_y": topo + ph,
            "esq": esq, "dir": largura - dir_, "ultimo": pontos[-1]}
