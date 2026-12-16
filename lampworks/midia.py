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


def _pasta_embutida() -> Path | None:
    """FFmpeg que vem dentro do app empacotado (Windows, macOS, AppImage)."""
    import os
    import sys

    if os.environ.get("LAMPWORKS_FFMPEG_DIR"):
        return Path(os.environ["LAMPWORKS_FFMPEG_DIR"])
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        return base / "ffmpeg"
    return None


def _binario(nome: str) -> str:
    import sys

    pasta = _pasta_embutida()
    if pasta is not None:
        exe = pasta / (nome + (".exe" if sys.platform.startswith("win") else ""))
        if exe.exists():
            return str(exe)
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


def ffmpeg_bytes(*args: str, tempo_limite: int = 120) -> bytes:
    """Roda o FFmpeg e devolve a saída binária (ex.: um quadro em PNG pelo pipe)."""
    try:
        proc = subprocess.run([_binario("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", *args],
                              capture_output=True, timeout=tempo_limite)
    except subprocess.TimeoutExpired as e:
        raise ErroMidia("O FFmpeg demorou demais.") from e
    if proc.returncode != 0 or not proc.stdout:
        raise ErroMidia(f"O FFmpeg falhou: {proc.stderr.decode(errors='replace')[-300:]}")
    return proc.stdout


def audio_16k(caminho: Path | str, tempo_limite: int = 600):
    """Áudio mono 16 kHz em float32 (numpy), decodificado pelo FFmpeg. É o formato que o faster-whisper aceita
    direto, sem depender do PyAV (versões novas do PyAV quebram a leitura de arquivos no faster-whisper)."""
    import numpy as np

    bruto = ffmpeg_bytes("-i", str(caminho), "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-",
                         tempo_limite=tempo_limite)
    return np.frombuffer(bruto, dtype=np.float32).copy()


def ffmpeg(*args: str, tempo_limite: int = 600) -> subprocess.CompletedProcess:
    return rodar([_binario("ffmpeg"), "-hide_banner", "-nostdin", "-y", *args], tempo_limite)


def _sondar_av(caminho: Path) -> dict | None:
    """Lê o arquivo com o PyAV (no app empacotado não vai o ffprobe)."""
    try:
        import av
    except ImportError:
        return None
    try:
        with av.open(str(caminho)) as c:
            videos = c.streams.video
            if not videos:
                raise ErroMidia("O arquivo não tem vídeo. Envie um MP4, MOV, MKV ou WEBM.")
            vs = videos[0]
            largura, altura = vs.codec_context.width, vs.codec_context.height
            fps = float(vs.average_rate) if vs.average_rate else 30.0
            rotacao = 0
            try:
                rotacao = abs(int(next(c.decode(video=0)).rotation or 0))
            except (StopIteration, AttributeError, av.error.FFmpegError):
                pass
            duracao = (c.duration or 0) / 1e6 or float((vs.duration or 0) * (vs.time_base or 0))
            tem_audio = bool(c.streams.audio)
            codec = vs.codec_context.name
    except av.error.FFmpegError as e:
        raise ErroMidia("Não deu para ler o vídeo. O arquivo pode estar corrompido.") from e
    if rotacao in (90, 270):
        largura, altura = altura, largura
    return {"duracao_s": float(duracao), "largura": largura, "altura": altura,
            "fps": round(fps, 2), "tem_audio": tem_audio, "codec": codec}


def sondar(caminho: Path) -> dict:
    """Duração, tamanho, fps e se tem áudio."""
    pelo_av = _sondar_av(caminho)
    if pelo_av is not None:
        return pelo_av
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
        "codec": video.get("codec_name", ""),
    }


def sondar_audio(caminho: Path) -> float:
    """Duração de um arquivo de áudio, em segundos."""
    try:
        import av

        with av.open(str(caminho)) as c:
            if c.duration:
                return c.duration / 1e6
            st = c.streams.audio[0]
            return float(st.duration * st.time_base)
    except ImportError:
        pass
    except Exception as e:  # arquivo ruim
        raise ErroMidia("Não deu para ler o áudio gerado.") from e
    proc = rodar([_binario("ffprobe"), "-v", "error", "-show_entries", "format=duration",
                  "-of", "default=nw=1:nk=1", str(caminho)], 60)
    try:
        return float(proc.stdout.strip())
    except ValueError as e:
        raise ErroMidia("Não deu para ler o áudio gerado.") from e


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


def codec_h264(rapido: bool = False) -> list[str]:
    """Argumentos de vídeo H.264. O ffmpeg-free do Fedora não tem libx264.

    rapido=True: arquivos intermediários (qualidade alta, compressão leve).
    """
    cods = codificadores()
    if "libx264" in cods:
        if rapido:
            return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p"]
        return ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
                "-profile:v", "high"]
    if "libopenh264" in cods:
        return ["-c:v", "libopenh264", "-b:v", "20M" if rapido else "10M", "-pix_fmt", "yuv420p"]
    return ["-c:v", "mpeg4", "-q:v", "2" if rapido else "3", "-pix_fmt", "yuv420p"]


@lru_cache(maxsize=1)
def codificador_gpu() -> list[str] | None:
    """Codificador H.264 da placa de vídeo, se houver e funcionar (testa com 1 segundo de vídeo).

    LAMPWORKS_GPU=0 desliga. Ordem: NVENC (NVIDIA), AMF (AMD no Windows), VAAPI (AMD/Intel no Linux),
    VideoToolbox (Mac), QSV (Intel). Sem placa compatível, o app usa a CPU (libx264).
    """
    import os
    import sys
    import tempfile

    if os.environ.get("LAMPWORKS_GPU", "") == "0":
        return None
    cods = codificadores()
    opcoes = []
    if "h264_nvenc" in cods:
        opcoes.append(["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "21", "-pix_fmt", "yuv420p"])
    if "h264_amf" in cods and sys.platform.startswith("win"):
        opcoes.append(["-c:v", "h264_amf", "-quality", "quality", "-rc", "cqp", "-qp_i", "20", "-qp_p", "22",
                       "-pix_fmt", "yuv420p"])
    if "h264_vaapi" in cods and Path("/dev/dri/renderD128").exists():
        opcoes.append(["-vaapi_device", "/dev/dri/renderD128", "-vf", "format=nv12,hwupload", "-c:v", "h264_vaapi",
                       "-qp", "21"])
    if "h264_videotoolbox" in cods and sys.platform == "darwin":
        opcoes.append(["-c:v", "h264_videotoolbox", "-q:v", "65", "-pix_fmt", "yuv420p"])
    if "h264_qsv" in cods:
        opcoes.append(["-c:v", "h264_qsv", "-global_quality", "21", "-pix_fmt", "nv12"])
    for args in opcoes:
        with tempfile.TemporaryDirectory() as d:
            saida = Path(d) / "t.mp4"
            try:
                rodar([_binario("ffmpeg"), "-hide_banner", "-y", "-f", "lavfi", "-i", "testsrc=s=320x240:d=1",
                       *args, str(saida)], 60)
            except ErroMidia:
                continue  # o codificador existe no FFmpeg, mas não há placa/driver para ele
            if saida.exists() and saida.stat().st_size > 0:
                return args
    return None


def tem_h264() -> bool:
    return bool({"libx264", "libopenh264"} & codificadores())
