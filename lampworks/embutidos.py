"""Programas e modelos que vêm DENTRO do LampWorks (instaladores .exe, .dmg e .AppImage).

Ninguém precisa instalar nada à parte: Node.js, HyperFrames + GSAP, Chrome sem tela (headless shell), modelo de
transcrição Whisper, voz Piper em português e modelo de recorte (U²-Net) vão na pasta `vendor` do app.
O app usa sempre o embutido primeiro e só cai para o do sistema (ou para baixar) se ele não existir.

Fora do app empacotado (desenvolvimento), a pasta é `packaging/vendor` (gerada por packaging/baixar_dependencias.py)
ou a apontada por LAMPWORKS_EMBUTIDOS.
"""
from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path

WINDOWS = sys.platform.startswith("win")


@lru_cache(maxsize=1)
def raiz() -> Path | None:
    candidatos = []
    if os.environ.get("LAMPWORKS_EMBUTIDOS"):
        candidatos.append(Path(os.environ["LAMPWORKS_EMBUTIDOS"]))
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        exe = Path(sys.executable).resolve()
        candidatos += [base / "vendor", exe.parent / "vendor",
                       exe.parent.parent / "Resources" / "vendor"]  # macOS: LampWorks.app/Contents/Resources/vendor
    candidatos.append(Path(__file__).resolve().parent.parent / "packaging" / "vendor")
    for c in candidatos:
        if c.is_dir():
            return c
    return None


def _existe(*partes: str) -> Path | None:
    r = raiz()
    if r is None:
        return None
    p = r.joinpath(*partes)
    return p if p.exists() else None


def node() -> str | None:
    p = _existe("node", "node.exe" if WINDOWS else "node")
    return str(p) if p else None


def node_modules() -> Path | None:
    p = _existe("hyperframes", "node_modules")
    return p if p and (p / "hyperframes" / "bin" / "hyperframes.mjs").exists() else None


def chrome() -> str | None:
    r = _existe("chrome")
    if r is None:
        return None
    nomes = ("chrome-headless-shell.exe",) if WINDOWS else ("chrome-headless-shell",)
    for nome in nomes:
        achados = sorted(r.rglob(nome))
        for a in achados:
            if a.is_file():
                return str(a)
    return None


def modelo_whisper() -> str | None:
    """Pasta do modelo faster-whisper 'base' embutido (model.bin, config.json, tokenizer.json, vocabulary.txt)."""
    p = _existe("modelos", "whisper-base")
    return str(p) if p and (p / "model.bin").exists() else None


def pasta_piper() -> Path | None:
    return _existe("modelos", "piper")


def modelo_recorte() -> str | None:
    p = _existe("modelos", "u2netp.onnx")
    return str(p) if p else None


def resumo() -> dict:
    return {"pasta": str(raiz()) if raiz() else None, "node": node(), "hyperframes": bool(node_modules()),
            "chrome": chrome(), "whisper": modelo_whisper(), "piper": str(pasta_piper()) if pasta_piper() else None,
            "recorte": modelo_recorte()}


def whisper(download_root: Path):
    """Modelo do faster-whisper: o embutido, senão o 'base' baixado uma vez para a pasta de dados."""
    from faster_whisper import WhisperModel

    from lampworks.config import ler_chave

    escolhido = ler_chave("LAMPWORKS_WHISPER_MODELO")
    caminho = modelo_whisper()
    if caminho and (not escolhido or escolhido == "base"):
        return WhisperModel(caminho, device="cpu", compute_type="int8")
    return WhisperModel(escolhido or "base", device="cpu", compute_type="int8", download_root=str(download_root))
