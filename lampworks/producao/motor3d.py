"""Motor 3D: monta e renderiza cenas 3D no Blender, por script, sem tela.

O agente descreve a cena em JSON (objetos, câmera, luz, animação). O LampWorks valida,
grava o JSON e roda `blender -b --python blender_cena.py`. O Blender não vem dentro do app:
se não estiver instalado, a cena 3D não acontece e o relatório diz isso.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from lampworks.config import ler_chave

SCRIPT = Path(__file__).with_name("blender_cena.py")
CAMINHOS = ["/usr/bin/blender", "/usr/local/bin/blender", "/snap/bin/blender",
            "/Applications/Blender.app/Contents/MacOS/Blender",
            r"C:\Program Files\Blender Foundation\Blender 4.2\blender.exe",
            r"C:\Program Files\Blender Foundation\Blender 4.1\blender.exe",
            r"C:\Program Files\Blender Foundation\Blender 4.0\blender.exe"]


class ErroMotor3D(Exception):
    pass


@dataclass
class Resultado3D:
    quadros: list[Path]
    segundos: float
    blender: str
    largura: int
    altura: int
    fps: int
    amostras: int


def blender() -> str | None:
    escolhido = ler_chave("LAMPWORKS_BLENDER")
    if escolhido and Path(escolhido).exists():
        return escolhido
    return shutil.which("blender") or next((c for c in CAMINHOS if Path(c).exists()), None)


def disponivel() -> dict:
    exe = blender()
    if not exe:
        return {"disponivel": False, "motivo": "Blender não encontrado. Instale o Blender (grátis) ou "
                                               "aponte LAMPWORKS_BLENDER para o executável."}
    return {"disponivel": True, "blender": exe}


def _num(nome: str, padrao: float) -> float:
    try:
        return float(ler_chave(nome) or padrao)
    except ValueError:
        return padrao


def _limpar_ruido(pasta: Path, fps: int) -> None:
    from lampworks import midia

    tmp = pasta / "limpo"
    tmp.mkdir(exist_ok=True)
    midia.ffmpeg("-framerate", str(fps), "-i", str(pasta / "q_%04d.png"),
                 "-vf", "median=radius=1,atadenoise=0a=0.08:0b=0.12:1a=0.08:1b=0.12:s=5,hqdn3d=5:4:6:5", str(tmp / "q_%04d.png"),
                 tempo_limite=1800)
    for f in sorted(tmp.glob("q_*.png")):
        f.replace(pasta / f.name)
    tmp.rmdir()


def renderizar(cena_3d, largura: int, altura: int, duracao: float, pasta: Path) -> Resultado3D:
    """Renderiza a cena em PNGs. Resolução reduzida (LAMPWORKS_3D_ESCALA) para caber em CPU comum."""
    exe = blender()
    if not exe:
        raise ErroMotor3D(disponivel()["motivo"])
    escala = max(0.25, min(1.0, _num("LAMPWORKS_3D_ESCALA", 0.5)))
    fps = int(max(8, min(30, _num("LAMPWORKS_3D_FPS", 24))))
    amostras = int(max(4, min(256, _num("LAMPWORKS_3D_AMOSTRAS", 16))))
    escala = max(escala, 64 / min(largura, altura))  # nunca menor que 64 px, sem mudar a proporção
    lw, lh = int(largura * escala) // 2 * 2, int(altura * escala) // 2 * 2
    quadros = max(2, round(duracao * fps))
    pasta.mkdir(parents=True, exist_ok=True)
    for velho in pasta.glob("q_*.png"):
        velho.unlink()
    spec = pasta / "cena_3d.json"
    spec.write_text(cena_3d.model_dump_json(indent=2), encoding="utf-8")
    inicio = time.monotonic()
    from lampworks.desktop import ambiente_do_sistema

    # ambiente limpo: sem as bibliotecas do app empacotado e sem o Python dele (o Blender tem o próprio)
    ambiente = {k: v for k, v in ambiente_do_sistema().items() if not k.startswith("PYTHON")}
    try:
        proc = subprocess.run([exe, "-b", "--factory-startup", "--python", str(SCRIPT), "--", str(spec),
                               str(pasta), str(lw), str(lh), str(fps), str(quadros), str(amostras)],
                              capture_output=True, text=True, timeout=int(_num("LAMPWORKS_3D_LIMITE_S", 3600)),
                              env=ambiente)
    except subprocess.TimeoutExpired as e:
        raise ErroMotor3D("O Blender demorou demais. Diminua LAMPWORKS_3D_AMOSTRAS ou a duração da cena.") from e
    feitos = sorted(pasta.glob("q_*.png"))
    if proc.returncode != 0 or "LAMPWORKS_3D_OK" not in proc.stdout or len(feitos) < quadros:
        fim = (proc.stderr or proc.stdout)[-600:]
        raise ErroMotor3D(f"O Blender não terminou a cena ({len(feitos)}/{quadros} quadros): {fim}")
    denoise_blender = "LAMPWORKS_3D_DENOISE 1" in proc.stdout
    if not denoise_blender:
        _limpar_ruido(pasta, fps)  # Blender sem OpenImageDenoise: tira o granulado do Cycles com o FFmpeg
    (pasta / "render_3d.json").write_text(json.dumps({"blender": exe, "quadros": len(feitos), "fps": fps,
                                                      "amostras": amostras, "resolucao": [lw, lh],
                                                      "limpeza_ruido": "OpenImageDenoise (Blender)" if denoise_blender
                                                      else "FFmpeg (hqdn3d + atadenoise)"}),
                                          encoding="utf-8")
    return Resultado3D(feitos, round(time.monotonic() - inicio, 2), exe, lw, lh, fps, amostras)
