"""Etapa 10: checagem final antes de liberar para o upload."""

from __future__ import annotations

import re
from pathlib import Path

from lampworks import midia


def checar(video: Path, duracao_alvo: int, formato: str, legenda_cabe: bool) -> dict:
    """Devolve {'ok': bool, 'itens': [{nome, ok, detalhe, grave}]}."""
    itens = []

    def item(nome, ok, detalhe, grave=True):
        itens.append({"nome": nome, "ok": bool(ok), "detalhe": detalhe, "grave": grave})

    info = midia.sondar(video)
    dur = info["duracao_s"]
    if formato == "short":
        item("Duração de Short", dur <= 180, f"{dur:.1f} s (máximo 180 s)")
        item("Vídeo vertical", info["altura"] > info["largura"], f"{info['largura']}×{info['altura']}")
    else:
        item("Vídeo horizontal", info["largura"] > info["altura"], f"{info['largura']}×{info['altura']}")
    desvio = abs(dur - duracao_alvo) / max(1, duracao_alvo)
    item("Duração perto do alvo", desvio <= 0.5, f"{dur:.1f} s para alvo de {duracao_alvo} s", grave=False)

    proc = midia.ffmpeg("-i", str(video), "-vf", "blackdetect=d=1.0:pix_th=0.03",
                        "-af", "silencedetect=n=-45dB:d=2.5", "-f", "null", "-", tempo_limite=3600)
    pretos = re.findall(r"black_start:([\d.]+)", proc.stderr)
    silencios = re.findall(r"silence_start: ([\d.]+)", proc.stderr)
    item("Sem tela preta", not pretos,
         "nenhum trecho preto" if not pretos else f"tela preta em {', '.join(pretos[:3])} s")
    item("Sem silêncio longo", not silencios,
         "nenhum silêncio de 2,5 s ou mais" if not silencios else f"silêncio em {', '.join(silencios[:3])} s")
    item("Legenda dentro da tela", legenda_cabe, "todas as palavras cabem na área segura"
         if legenda_cabe else "alguma palavra é larga demais para a tela")
    lufs = midia.loudness(video) if info["tem_audio"] else None
    item("Volume no padrão (-14 LUFS)", lufs is not None and -16.5 <= lufs <= -11.5,
         f"{lufs:.1f} LUFS" if lufs is not None else "sem áudio")
    return {"ok": all(i["ok"] for i in itens if i["grave"]), "duracao_s": round(dur, 2), "itens": itens}
