"""Motor 2D: transforma a arte da cena (camadas SVG) em animação.

Cada camada é um SVG do quadro inteiro, escrito pelo agente (Hermes). O motor:
1. rasteriza cada camada uma vez (resvg, com as fontes livres do app);
2. calcula, quadro a quadro, câmera (zoom/pan), paralaxe pela profundidade,
   entrada (surgir, deslizar, subir, crescer, desenhar) e movimento (flutuar, girar...);
3. compõe as camadas e manda os quadros direto para o FFmpeg.
Tudo local e sem serviço pago.
"""

from __future__ import annotations

import io
import math
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

from lampworks import fontes, midia

FPS = 30
SOBRA = 1.06  # cada camada é desenhada um pouco maior que o quadro, para a câmera não mostrar borda
DUR_ENTRADA = 0.7
DUR_DESENHO = 1.4


class ErroMotor2D(Exception):
    pass


@dataclass
class CamadaPronta:
    img: Image.Image  # RGBA, já no tamanho do quadro * SOBRA
    centro: tuple[float, float]  # centro do conteúdo (para girar/crescer)
    caixa: tuple[int, int, int, int] | None
    profundidade: float
    entrada: str
    movimento: str
    atraso: float
    nome: str = ""


@dataclass
class Resultado2D:
    arquivo: Path
    quadro_chave: Path
    quadros: int
    segundos: float
    camadas: list[dict] = field(default_factory=list)
    camera: str = "fixa"


def rasterizar(svg: str, largura: int, altura: int) -> Image.Image:
    """SVG -> imagem RGBA do tamanho pedido (o desenho é ajustado ao quadro)."""
    import resvg_py

    try:
        png = resvg_py.svg_to_bytes(svg_string=svg, width=largura, height=altura,
                                    font_dirs=[str(fontes.PASTA)], skip_system_fonts=False)
    except Exception as e:  # SVG inválido
        raise ErroMotor2D(f"SVG inválido: {e}") from e
    img = Image.open(io.BytesIO(bytes(png))).convert("RGBA")
    if img.size != (largura, altura):  # viewBox com outra proporção: centraliza
        base = Image.new("RGBA", (largura, altura), (0, 0, 0, 0))
        img.thumbnail((largura, altura))
        base.alpha_composite(img, ((largura - img.width) // 2, (altura - img.height) // 2))
        img = base
    return img


def preparar(camadas, largura: int, altura: int) -> list[CamadaPronta]:
    lw, lh = round(largura * SOBRA), round(altura * SOBRA)
    prontas = []
    for c in sorted(camadas, key=lambda c: c.profundidade):
        img = rasterizar(c.svg, lw, lh)
        caixa = img.getchannel("A").getbbox()
        if caixa:
            centro = ((caixa[0] + caixa[2]) / 2, (caixa[1] + caixa[3]) / 2)
        else:
            centro = (lw / 2, lh / 2)
        prontas.append(CamadaPronta(img, centro, caixa, c.profundidade, c.entrada, c.movimento, c.atraso_s, c.nome))
    return prontas


def _suave(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def _camera(camera: str, p: float, largura: int, altura: int) -> tuple[float, float, float]:
    """(zoom, dx, dy) da câmera no progresso p (0..1) da cena."""
    q = p * p * (3 - 2 * p)  # começa e termina devagar
    amp_x, amp_y = largura * 0.025, altura * 0.025
    return {
        "fixa": (1.0, 0.0, 0.0),
        "zoom_in": (1.0 + 0.09 * q, 0.0, 0.0),
        "zoom_out": (1.09 - 0.09 * q, 0.0, 0.0),
        "pan_esquerda": (1.03, amp_x * (1 - 2 * q), 0.0),
        "pan_direita": (1.03, -amp_x * (1 - 2 * q), 0.0),
        "subir": (1.03, 0.0, amp_y * (1 - 2 * q)),
        "descer": (1.03, 0.0, -amp_y * (1 - 2 * q)),
    }.get(camera, (1.0, 0.0, 0.0))


def _matriz_inversa(cx_dest: float, cy_dest: float, escala: float, angulo: float,
                    piv: tuple[float, float]) -> tuple:
    """Coeficientes do Image.transform(AFFINE): ponto do quadro -> ponto da camada."""
    a = math.radians(angulo)
    cos, sen = math.cos(a), math.sin(a)
    # frente: camada -> quadro = T(destino) · R · S · T(-pivô)
    f = np.array([[escala * cos, -escala * sen, 0.0], [escala * sen, escala * cos, 0.0], [0, 0, 1.0]])
    f = np.array([[1, 0, cx_dest], [0, 1, cy_dest], [0, 0, 1.0]]) @ f @ np.array([[1, 0, -piv[0]], [0, 1, -piv[1]], [0, 0, 1.0]])
    inv = np.linalg.inv(f)
    return tuple(inv[0]) + tuple(inv[1])


def compor_quadro(prontas: list[CamadaPronta], t: float, duracao: float, camera: str,
                  largura: int, altura: int, fundo: Image.Image | None = None) -> Image.Image:
    p = 0.0 if duracao <= 0 else min(1.0, t / duracao)
    zoom, cdx, cdy = _camera(camera, p, largura, altura)
    quadro = (fundo.convert("RGBA").resize((largura, altura)) if fundo is not None
              else Image.new("RGBA", (largura, altura), (0, 0, 0, 255)))
    for c in prontas:
        local = t - c.atraso
        if local < 0 and c.entrada != "nenhuma":
            continue
        k = 0.35 + 0.65 * c.profundidade  # paralaxe: a frente mexe mais
        escala = (1 + (zoom - 1) * k) / SOBRA
        escala_base = escala  # posição do desenho não muda quando ele cresce ou pulsa
        dx, dy = cdx * k, cdy * k
        angulo, alfa = 0.0, 1.0
        lw, lh = c.img.size
        piv = (lw / 2, lh / 2)
        destino = [largura / 2, altura / 2]
        e = _suave(local / DUR_ENTRADA) if c.entrada != "nenhuma" else 1.0
        if c.entrada == "surgir":
            alfa = e
        elif c.entrada == "deslizar_esquerda":
            dx -= (1 - e) * largura * 0.6
            alfa = min(1.0, e * 1.5)
        elif c.entrada == "deslizar_direita":
            dx += (1 - e) * largura * 0.6
            alfa = min(1.0, e * 1.5)
        elif c.entrada == "subir":
            dy += (1 - e) * altura * 0.35
            alfa = e
        elif c.entrada == "descer":
            dy -= (1 - e) * altura * 0.35
            alfa = e
        elif c.entrada == "crescer":
            escala *= 0.55 + 0.45 * e
            alfa = e
        # movimento contínuo
        if c.movimento == "flutuar":
            dy += math.sin(2 * math.pi * t / 3.2 + c.profundidade * 3) * altura * 0.012
        elif c.movimento == "girar":
            angulo = (t / 6.0) * 360
        elif c.movimento == "pulsar":
            escala *= 1 + 0.035 * math.sin(2 * math.pi * t / 1.3)
        elif c.movimento == "balancar":
            angulo = 5 * math.sin(2 * math.pi * t / 2.4)
        elif c.movimento == "atravessar":
            dx += largura * (-0.12 + 0.24 * p)
        if c.movimento in ("girar", "balancar", "pulsar") or c.entrada == "crescer":
            piv = c.centro  # gira/cresce em volta do próprio desenho
            destino = [largura / 2 + (c.centro[0] - lw / 2) * escala_base,
                       altura / 2 + (c.centro[1] - lh / 2) * escala_base]
        destino[0] += dx
        destino[1] += dy
        camada = c.img.transform((largura, altura), Image.AFFINE,
                                 _matriz_inversa(destino[0], destino[1], escala, angulo, piv),
                                 resample=Image.BILINEAR)
        if c.entrada == "desenhar" and local < DUR_DESENHO:
            caixa = camada.getchannel("A").getbbox()
            if caixa:
                limite = caixa[0] + (caixa[2] - caixa[0]) * _suave(local / DUR_DESENHO)
                camada.paste((0, 0, 0, 0), (int(limite), 0, largura, altura))
        if alfa < 0.999:
            a = camada.getchannel("A").point(lambda v, f=max(0.0, alfa): int(v * f))
            camada.putalpha(a)
        quadro.alpha_composite(camada)
    return quadro.convert("RGB")


def renderizar(arte, largura: int, altura: int, duracao: float, destino: Path,
               fundo_quadros: list[Path] | None = None, fps: int = FPS) -> Resultado2D:
    """Renderiza a cena inteira em MP4 (sem áudio) e salva um quadro-chave em JPG."""
    inicio = time.monotonic()
    prontas = preparar(arte.camadas, largura, altura)
    n = max(1, round(duracao * fps))
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_suffix(".tmp.mp4")
    cmd = [midia._binario("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo",
           "-pix_fmt", "rgb24", "-s", f"{largura}x{altura}", "-r", str(fps), "-i", "-",
           *midia.codec_h264(rapido=True), "-pix_fmt", "yuv420p", "-an", str(parcial)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    chave_t = duracao * 0.6
    quadro_chave = destino.with_name(destino.stem + "_chave.jpg")
    try:
        for i in range(n):
            t = i / fps
            fundo = None
            if fundo_quadros:
                fundo = Image.open(fundo_quadros[min(len(fundo_quadros) - 1, int(i * len(fundo_quadros) / n))])
            img = compor_quadro(prontas, t, duracao, arte.camera, largura, altura, fundo)
            if abs(t - chave_t) < 0.5 / fps or (i == n - 1 and not quadro_chave.exists()):
                img.save(quadro_chave, quality=90)
            proc.stdin.write(img.tobytes())
        proc.stdin.close()
        erro = proc.stderr.read().decode(errors="replace")
        if proc.wait(timeout=600) != 0:
            raise ErroMotor2D(f"FFmpeg falhou ao montar a animação: {erro[-400:]}")
    except BrokenPipeError as e:
        proc.kill()
        raise ErroMotor2D("FFmpeg fechou antes do fim da animação.") from e
    parcial.replace(destino)
    return Resultado2D(destino, quadro_chave, n, round(time.monotonic() - inicio, 2),
                       [{"nome": c.nome, "profundidade": c.profundidade, "entrada": c.entrada,
                         "movimento": c.movimento, "atraso_s": c.atraso, "vazia": c.caixa is None}
                        for c in prontas], arte.camera)
