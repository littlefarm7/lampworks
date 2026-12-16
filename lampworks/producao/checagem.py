"""Etapa 10: checagem final antes de liberar para o upload."""

from __future__ import annotations

import re
from pathlib import Path

from lampworks import midia


CONTEXTUAIS = {"arte_2d": "arte original", "arte_3d": "arte 3D", "agente": "imagem do agente",
               "pexels": "foto do Pexels", "pixabay": "foto do Pixabay"}


def _assinatura(caminho: str):
    """Média e desvio do quadro em tons de cinza + hash de média (8x8) para achar cenas repetidas."""
    import numpy as np
    from PIL import Image

    with Image.open(caminho) as img:
        cinza = img.convert("L")
        arr = np.asarray(cinza.resize((160, 90)), dtype=np.float32)
        mini = np.asarray(cinza.resize((8, 8)), dtype=np.float32)
    return float(arr.std()), tuple((mini > mini.mean()).flatten().tolist())


def checar_cenas(cenas: list[dict]) -> tuple[list[dict], list[dict]]:
    """Validação visual de cada cena. Devolve (itens gerais, resultado por cena)."""
    por_cena, genericas, vazias, hashes = [], [], [], {}
    for c in cenas:
        problemas = []
        fonte = c.get("fonte", "?")
        if fonte not in CONTEXTUAIS:
            problemas.append("fundo genérico: a cena não tem arte, imagem ou foto ligada à narração")
            genericas.append(c["indice"] + 1)
        desvio, h = (0.0, None)
        if c.get("quadro") and Path(c["quadro"]).exists():
            desvio, h = _assinatura(c["quadro"])
            if desvio < 6:
                problemas.append("quadro quase liso: sem conteúdo visual")
                vazias.append(c["indice"] + 1)
        else:
            problemas.append("quadro da cena não existe")
            vazias.append(c["indice"] + 1)
        if h is not None:
            hashes.setdefault(h, []).append(c["indice"] + 1)
        por_cena.append({"indice": c["indice"], "fonte": fonte, "origem": CONTEXTUAIS.get(fonte, "genérica"),
                         "contraste": round(desvio, 1), "ok": not problemas, "problemas": problemas})
    repetidas = [v for v in hashes.values() if len(v) > 1]
    itens = [
        {"nome": "Cenas com visual da narração", "ok": not genericas, "grave": True,
         "detalhe": "todas as cenas têm arte, imagem ou foto" if not genericas else
         f"cenas genéricas: {', '.join(map(str, genericas))} (mande arte para elas e use corrigir_cena)"},
        {"nome": "Cenas com conteúdo", "ok": not vazias, "grave": True,
         "detalhe": "nenhuma cena vazia" if not vazias else f"cenas vazias: {', '.join(map(str, vazias))}"},
        {"nome": "Cenas variadas", "ok": not repetidas, "grave": False,
         "detalhe": "nenhuma cena repetida" if not repetidas else
         "cenas muito parecidas: " + "; ".join("/".join(map(str, r)) for r in repetidas)},
    ]
    return itens, por_cena


def checar(video: Path, duracao_alvo: int, formato: str, legenda_cabe: bool, largura: int | None = None,
           altura: int | None = None, fps: int | None = None, cenas: list[dict] | None = None) -> dict:
    """Devolve {'ok': bool, 'itens': [{nome, ok, detalhe, grave}], 'cenas': [...]}."""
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
    if largura and altura:
        item("Resolução", (info["largura"], info["altura"]) == (largura, altura),
             f"{info['largura']}×{info['altura']} (esperado {largura}×{altura})")
    if fps:
        item("Taxa de quadros", abs(info["fps"] - fps) < 0.5, f"{info['fps']:.2f} fps (esperado {fps})")
    item("Tem áudio", info["tem_audio"], "faixa de áudio presente" if info["tem_audio"] else "vídeo sem áudio")
    item("Codec H.264", info.get("codec", "h264") == "h264", f"codec {info.get('codec', 'h264')}")
    por_cena = []
    if cenas is not None:
        itens_cenas, por_cena = checar_cenas(cenas)
        itens += itens_cenas
    return {"ok": all(i["ok"] for i in itens if i["grave"]), "duracao_s": round(dur, 2), "itens": itens,
            "cenas": por_cena}
