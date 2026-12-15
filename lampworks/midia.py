"""Utilitários de FFmpeg/ffprobe usados por estilos, análise e (Fase 4) render."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path


class ErroMidia(Exception):
    pass


def _binario(nome: str) -> str:
    caminho = shutil.which(nome)
    if not caminho:
        raise ErroMidia(f"{nome} não encontrado. Rode o instalador de novo (ele instala o FFmpeg).")
    return caminho


def rodar(args: list[str], tempo_limite: int = 600) -> subprocess.CompletedProcess:
    """Roda ffmpeg/ffprobe. Em erro, mostra as últimas linhas da saída."""
    try:
        proc = subprocess.run(args, capture_output=True, text=True, timeout=tempo_limite)
    except subprocess.TimeoutExpired as e:
        raise ErroMidia("O FFmpeg demorou demais e foi interrompido.") from e
    if proc.returncode != 0:
        fim = "\n".join(proc.stderr.strip().splitlines()[-6:])
        raise ErroMidia(f"O FFmpeg falhou:\n{fim}")
    return proc


def ffmpeg(*args: str, tempo_limite: int = 600) -> subprocess.CompletedProcess:
    return rodar([_binario("ffmpeg"), "-hide_banner", "-nostdin", "-y", *args], tempo_limite)


def sondar(caminho: Path) -> dict:
    """Duração, tamanho, fps e se tem áudio."""
    proc = rodar([_binario("ffprobe"), "-v", "error", "-print_format", "json",
                  "-show_format", "-show_streams", str(caminho)], 120)
    dados = json.loads(proc.stdout or "{}")
    video = next((s for s in dados.get("streams", []) if s.get("codec_type") == "video"), None)
    if video is None:
        raise ErroMidia("O arquivo não tem vídeo. Envie um MP4, MOV, MKV ou WEBM.")
    num, _, den = (video.get("avg_frame_rate") or "30/1").partition("/")
    fps = float(num) / float(den or 1) if float(den or 1) else 30.0
    largura, altura = int(video.get("width", 0)), int(video.get("height", 0))
    rotacao = 0
    for lado in video.get("side_data_list", []) or []:
        rotacao = abs(int(lado.get("rotation", 0) or 0))
    if rotacao in (90, 270):
        largura, altura = altura, largura
    return {
        "duracao_s": float(dados.get("format", {}).get("duration") or video.get("duration") or 0),
        "largura": largura, "altura": altura, "fps": round(fps, 2),
        "tem_audio": any(s.get("codec_type") == "audio" for s in dados.get("streams", [])),
    }


def loudness(caminho: Path) -> float | None:
    """Volume integrado em LUFS (o YouTube normaliza perto de -14)."""
    proc = ffmpeg("-i", str(caminho), "-vn", "-af", "ebur128=framelog=quiet", "-f", "null", "-")
    achados = re.findall(r"I:\s+(-?[\d.]+) LUFS", proc.stderr)
    return float(achados[-1]) if achados else None


@lru_cache(maxsize=1)
def codificadores() -> set[str]:
    proc = rodar([_binario("ffmpeg"), "-hide_banner", "-encoders"], 30)
    return {linha.split()[1] for linha in proc.stdout.splitlines()
            if len(linha.split()) > 1 and linha.startswith(" V")}


def codec_h264() -> list[str]:
    """Argumentos de vídeo H.264. O ffmpeg-free do Fedora não tem libx264."""
    cods = codificadores()
    if "libx264" in cods:
        return ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p"]
    if "libopenh264" in cods:
        return ["-c:v", "libopenh264", "-b:v", "8M", "-pix_fmt", "yuv420p"]
    return ["-c:v", "mpeg4", "-q:v", "3", "-pix_fmt", "yuv420p"]
