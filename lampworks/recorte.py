"""Recorte e rotoscopia locais (4.2).

- recortar_imagem: tira o fundo de uma foto (pessoa, objeto, produto) → PNG com transparência.
- rotoscopia: recorta o assunto em cada quadro de um vídeo, com a máscara estabilizada no tempo (sem tremer),
  e grava um vídeo com transparência (WebM VP9 com alfa, que o Chrome/HyperFrames toca) e a máscara em P&B.
- chroma: tira um fundo de cor chapada (verde, azul) pelo FFmpeg, mais preciso quando a gravação permite.

O modelo é o U²-Net pequeno (u2netp, Apache-2.0, ~4,5 MB), que já vem dentro do app; fora do app empacotado ele é
baixado uma vez. Roda na CPU com onnxruntime (o mesmo que já vem para a transcrição).
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from lampworks import embutidos, midia
from lampworks.config import pasta_dados

URL_U2NETP = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx"
LADO = 320
_sessao: dict = {}


class ErroRecorte(Exception):
    pass


def _modelo() -> str:
    caminho = embutidos.modelo_recorte()
    if caminho:
        return caminho
    destino = pasta_dados() / "modelos" / "u2netp.onnx"
    if not destino.exists():
        import httpx

        destino.parent.mkdir(parents=True, exist_ok=True)
        with httpx.stream("GET", URL_U2NETP, follow_redirects=True, timeout=120) as r:
            r.raise_for_status()
            with open(destino.with_suffix(".parcial"), "wb") as f:
                for parte in r.iter_bytes(1 << 16):
                    f.write(parte)
        destino.with_suffix(".parcial").replace(destino)
    return str(destino)


def _rodar(rgb: np.ndarray) -> np.ndarray:
    """Máscara 0..1 do assunto principal, no tamanho da imagem."""
    if "s" not in _sessao:
        import onnxruntime as ort

        opcoes = ort.SessionOptions()
        opcoes.log_severity_level = 3
        _sessao["s"] = ort.InferenceSession(_modelo(), opcoes, providers=["CPUExecutionProvider"])
    s = _sessao["s"]
    h, w = rgb.shape[:2]
    x = np.asarray(Image.fromarray(rgb).resize((LADO, LADO), Image.BILINEAR), dtype=np.float32) / 255.0
    x = (x - np.array([0.485, 0.456, 0.406], np.float32)) / np.array([0.229, 0.224, 0.225], np.float32)
    x = x.transpose(2, 0, 1)[None]
    saida = s.run(None, {s.get_inputs()[0].name: x})[0][0, 0]
    m = (saida - saida.min()) / (saida.max() - saida.min() + 1e-8)
    return np.asarray(Image.fromarray((m * 255).astype(np.uint8)).resize((w, h), Image.BILINEAR), np.float32) / 255


def _refinar(m: np.ndarray, dureza: float = 0.5) -> np.ndarray:
    """Bordas mais firmes (curva suave em volta de 0,5) sem serrilhar."""
    lo, hi = 0.5 - 0.35 * (1 - dureza), 0.5 + 0.35 * (1 - dureza)
    t = np.clip((m - lo) / max(hi - lo, 1e-3), 0, 1)
    return t * t * (3 - 2 * t)


def recortar_imagem(origem: Path, destino: Path | None = None, dureza: float = 0.5, borda_px: float = 1.0) -> dict:
    origem = Path(origem)
    if not origem.is_file():
        raise ErroRecorte("Imagem não encontrada.")
    img = Image.open(origem).convert("RGB")
    rgb = np.asarray(img)
    alfa = _refinar(_rodar(rgb), dureza)
    a = Image.fromarray((alfa * 255).astype(np.uint8))
    if borda_px > 0:
        a = a.filter(ImageFilter.GaussianBlur(borda_px))
    rgba = img.copy()
    rgba.putalpha(a)
    destino = Path(destino) if destino else origem.with_name(origem.stem + "_recorte.png")
    destino.parent.mkdir(parents=True, exist_ok=True)
    rgba.save(destino)
    caixa = a.point(lambda v: 255 if v > 128 else 0).getbbox()
    area = float((np.asarray(a) > 128).mean())
    return {"arquivo": str(destino), "caixa": caixa, "area_do_assunto": round(area, 3),
            "aviso": None if 0.02 < area < 0.95 else "O assunto ocupa quase nada ou quase tudo: confira o resultado."}


def rotoscopia(origem: Path, destino: Path | None = None, suavidade: float = 0.6, dureza: float = 0.5,
               largura_max: int = 1280, fps: float | None = None) -> dict:
    """Recorta o assunto quadro a quadro. suavidade (0..0,9): quanto a máscara segue a anterior (tira o tremido)."""
    origem = Path(origem)
    info = midia.sondar(origem)
    w0, h0 = int(info.get("largura") or 0), int(info.get("altura") or 0)
    if not w0:
        raise ErroRecorte("Vídeo inválido.")
    escala = min(1.0, largura_max / w0)
    w, h = int(w0 * escala) // 2 * 2, int(h0 * escala) // 2 * 2
    fps = fps or float(info.get("fps") or 30)
    destino = Path(destino) if destino else origem.with_name(origem.stem + "_roto.webm")
    mascara_arq = destino.with_name(destino.stem + "_mascara.mp4")
    ff = midia._binario("ffmpeg")
    ler = subprocess.Popen([ff, "-hide_banner", "-loglevel", "error", "-i", str(origem), "-vf",
                            f"fps={fps},scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                           stdout=subprocess.PIPE)
    gravar = subprocess.Popen([ff, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba",
                               "-s", f"{w}x{h}", "-r", str(fps), "-i", "-", "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p",
                               "-b:v", "0", "-crf", "30", "-row-mt", "1", "-auto-alt-ref", "0", str(destino)],
                              stdin=subprocess.PIPE)
    matte = subprocess.Popen([ff, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray",
                              "-s", f"{w}x{h}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                              "-crf", "18", str(mascara_arq)], stdin=subprocess.PIPE)
    n, anterior, tremor = 0, None, []
    tam = w * h * 3
    try:
        while True:
            bruto = ler.stdout.read(tam)
            if len(bruto) < tam:
                break
            rgb = np.frombuffer(bruto, np.uint8).reshape(h, w, 3)
            m = _refinar(_rodar(rgb), dureza)
            if anterior is not None:
                tremor.append(float(np.abs(m - anterior).mean()))
                # Estabilidade no tempo sem rastro: onde a máscara mudou muito (o assunto
                # andou), vale o quadro novo; onde mudou pouco (tremido), segue a anterior.
                peso = suavidade * np.clip(1.0 - np.abs(m - anterior) / 0.25, 0.0, 1.0)
                m = peso * anterior + (1 - peso) * m
            anterior = m
            a = (np.clip(m, 0, 1) * 255).astype(np.uint8)
            gravar.stdin.write(np.dstack([rgb, a]).tobytes())
            matte.stdin.write(a.tobytes())
            n += 1
    finally:
        ler.stdout.close()
        ler.wait()
        for p in (gravar, matte):
            p.stdin.close()
            p.wait()
    if n == 0:
        raise ErroRecorte("Nenhum quadro lido do vídeo.")
    return {"arquivo": str(destino), "mascara": str(mascara_arq), "quadros": n, "fps": fps, "tamanho": [w, h],
            "variacao_media_da_mascara": round(float(np.mean(tremor)) if tremor else 0.0, 4),
            "como_usar": "HyperFrames: <video src='assets/...webm' muted> (tem transparência). LampWorks: camada "
                         "{'tipo':'video','dados':{'arquivo':...}}."}


def chroma(origem: Path, destino: Path | None = None, cor: str = "0x00FF00", similaridade: float = 0.25,
           mistura: float = 0.08) -> dict:
    """Fundo chapado (verde/azul) → vídeo com transparência, pelo FFmpeg (rápido e preciso)."""
    import re

    if not re.fullmatch(r"0x[0-9A-Fa-f]{6}", cor):
        raise ErroRecorte("cor no formato 0xRRGGBB (ex.: 0x00FF00)")
    if not (0.01 <= similaridade <= 0.6 and 0 <= mistura <= 0.5):
        raise ErroRecorte("similaridade 0,01–0,6 e mistura 0–0,5")
    origem = Path(origem)
    destino = Path(destino) if destino else origem.with_name(origem.stem + "_chroma.webm")
    midia.ffmpeg("-i", str(origem), "-vf", f"chromakey={cor}:{similaridade}:{mistura},despill=type=green"
                 if cor.lower() == "0x00ff00" else f"chromakey={cor}:{similaridade}:{mistura}",
                 "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "30", "-an", str(destino),
                 tempo_limite=3600)
    return {"arquivo": str(destino)}
