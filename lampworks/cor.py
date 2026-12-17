"""Cor medida: leva o vídeo produzido até a cor medida numa referência ou num estilo próprio.

Mede luz, contraste, saturação e temperatura (vermelho menos azul) do que foi renderizado e monta um
filtro do FFmpeg que corrige a diferença. Os limites são estreitos: a correção nunca estoura a imagem.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

CHAVES = ("luz", "contraste", "saturacao", "temperatura")


def medir_quadros(quadros: np.ndarray) -> dict:
    """quadros: (n, h, w, 3) uint8 RGB."""
    f = quadros.astype(np.float32)
    g = f[..., 0] * 0.299 + f[..., 1] * 0.587 + f[..., 2] * 0.114
    mx, mn = f.max(axis=3), f.min(axis=3)
    return {
        "luz": round(float(g.mean() / 255), 4),
        "contraste": round(float(np.mean([q.std() for q in g]) / 255), 4),
        "saturacao": round(float(((mx - mn) / (mx + 1)).mean()), 4),
        "temperatura": round(float((f[..., 0] - f[..., 2]).mean() / 255), 4),
    }


def medir_videos(videos: list[Path], por_video: int = 6) -> dict:
    """Mede alguns quadros de cada vídeo (resolução baixa: rápido)."""
    from lampworks.decomposicao import ler_quadros
    from lampworks.producao import midia

    juntos = []
    for v in videos:
        dur = float(midia.sondar(Path(v)).get("duracao_s") or 1)
        q, _, _ = ler_quadros(Path(v), max(0.2, por_video / max(dur, 0.5)), largura=160)
        if len(q):
            juntos.append(q[:por_video])
    if not juntos:
        raise ValueError("Nenhum quadro para medir.")
    return medir_quadros(np.concatenate(juntos))


def alvo_valido(alvo: dict | None) -> dict:
    """Só as chaves conhecidas, dentro de faixas possíveis."""
    faixas = {"luz": (0.03, 0.97), "contraste": (0.02, 0.45), "saturacao": (0.0, 0.9), "temperatura": (-0.4, 0.4)}
    saida = {}
    for k, (a, b) in faixas.items():
        v = (alvo or {}).get(k)
        if isinstance(v, (int, float)):
            saida[k] = round(min(b, max(a, float(v))), 4)
    return saida


def filtro_para(medido: dict, alvo: dict, forca: float = 0.6) -> str:
    """Filtro FFmpeg que leva 'medido' até 'alvo'. forca 0..1 (1 = corrige tudo, até os limites)."""
    alvo = alvo_valido(alvo)
    if not alvo:
        return ""
    partes = []
    if "temperatura" in alvo:
        soma_rb = max(0.15, 2 * medido.get("luz", 0.5))
        t = float(np.clip((alvo["temperatura"] - medido.get("temperatura", 0)) / soma_rb * forca, -0.08, 0.08))
        if abs(t) > 0.004:
            partes.append(f"colorchannelmixer=rr={1 + t:.3f}:bb={1 - t:.3f}")
    eq = {}
    c = 1.0
    if "contraste" in alvo and medido.get("contraste", 0) > 0.01:
        # limites estreitos: a média de uma referência que alterna fundos claros e escuros não pode esmagar o preto
        c = float(np.clip(1 + (alvo["contraste"] / medido["contraste"] - 1) * forca, 0.88, 1.18))
        eq["contrast"] = c
    if "luz" in alvo:
        # eq aplica o contraste em volta do meio-cinza; o brilho corrige o que sobra
        luz_depois = 0.5 + c * (medido.get("luz", 0.5) - 0.5)
        eq["brightness"] = float(np.clip((alvo["luz"] - luz_depois) * forca, -0.06, 0.06))
    if "saturacao" in alvo and medido.get("saturacao", 0) > 0.01:
        eq["saturation"] = float(np.clip(1 + (alvo["saturacao"] / medido["saturacao"] - 1) * forca, 0.75, 1.3))
    mudou = {k: v for k, v in eq.items() if abs(v - (0 if k == "brightness" else 1)) > 0.01}
    if mudou:
        partes.append("eq=" + ":".join(f"{k}={v:.3f}" for k, v in mudou.items()))
    return ",".join(partes)


def distancia(a: dict, b: dict) -> float:
    """Diferença de cor 0..1 (0 = igual). Pesa cada medida pela faixa útil dela."""
    escala = {"luz": 0.35, "contraste": 0.15, "saturacao": 0.35, "temperatura": 0.2}
    ds = [min(1.0, abs(a[k] - b[k]) / escala[k]) for k in CHAVES if k in a and k in b]
    return round(float(np.mean(ds)), 3) if ds else 0.0
