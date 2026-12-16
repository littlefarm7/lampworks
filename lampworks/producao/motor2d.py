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
FPS_PRIMITIVAS = 15


class ErroMotor2D(Exception):
    pass


@dataclass
class CamadaPronta:
    img: Image.Image | None  # RGBA, já no tamanho do quadro * SOBRA (None = primitiva desenhada a cada quadro)
    centro: tuple[float, float]  # centro do conteúdo (para girar/crescer)
    caixa: tuple[int, int, int, int] | None
    profundidade: float
    entrada: str
    movimento: str
    atraso: float
    nome: str = ""
    tipo: str = "svg"
    modelo: object = None
    tamanho: tuple[int, int] = (0, 0)
    na_tela: bool = False
    _cache: dict = field(default_factory=dict)

    def regiao_em(self, t: float, duracao: float) -> tuple[int, int, int, int] | None:
        """Retângulo da camada que tem desenho (None = camada vazia)."""
        if self.img is not None:
            return self.caixa
        if self.tipo in ("capacidade", "video"):
            img = self.imagem(t, duracao)
            return img.getchannel("A").getbbox()
        from lampworks.producao import primitivas

        lw, lh = self.tamanho
        r = primitivas.regiao(self.tipo, self.modelo, lw, lh)
        return r if r[2] > r[0] and r[3] > r[1] else None

    def imagem(self, t: float, duracao: float) -> Image.Image:
        """A imagem da camada no instante t (primitivas são redesenhadas: personagem anda, gráfico cresce...)."""
        if self.img is not None:
            return self.img
        if self.tipo == "capacidade":
            return self._quadro_capacidade(t, duracao)
        if self.tipo == "video":
            return self._quadro_video(t)
        from lampworks.producao import primitivas

        chave = round(max(0.0, t) * FPS_PRIMITIVAS)  # animação "em dois" (15 qps), como no desenho animado
        if chave not in self._cache:
            if len(self._cache) > 2:
                self._cache.clear()
            lw, lh = self.tamanho
            x0, y0, x1, y1 = primitivas.regiao(self.tipo, self.modelo, lw, lh)
            tela = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
            if x1 - x0 > 1 and y1 - y0 > 1:
                svg = primitivas.svg_quadro(self.tipo, self.modelo, max(0.0, t), duracao, lw, lh)
                svg = svg.replace(f'viewBox="0 0 {lw} {lh}" width="{lw}" height="{lh}"',
                                  f'viewBox="{x0} {y0} {x1 - x0} {y1 - y0}" width="{x1 - x0}" height="{y1 - y0}"', 1)
                tela.paste(rasterizar(svg, x1 - x0, y1 - y0), (x0, y0))
            self._cache[chave] = tela
        return self._cache[chave]


    def _quadro_capacidade(self, t: float, duracao: float) -> Image.Image:
        """Capacidade aprendida (plugin aprovado): quadro desenhado num processo separado."""
        chave = ("cap", round(max(0.0, t), 3))
        if chave not in self._cache:
            proc = self._cache.get("processo")
            if proc is None:
                from lampworks import capacidades

                lw, lh = self.tamanho
                proc = capacidades.Processo(self.modelo["capacidade"], self.modelo.get("parametros", {}), lw, lh,
                                            duracao)
                self._cache.clear()
                self._cache["processo"] = proc
            for k in [k for k in self._cache if k != "processo"]:
                del self._cache[k]
            self._cache[chave] = proc.quadro(max(0.0, t))
        return self._cache[chave]

    def _quadro_video(self, t: float) -> Image.Image:
        lw, lh = self.tamanho
        leitor = self._cache.get("leitor")
        if leitor is None:
            arq = Path(self.modelo["arquivo"]).expanduser()
            if not arq.is_file():
                raise ErroMotor2D(f"Vídeo da camada não encontrado: {arq}")
            info = midia.sondar(arq)
            larg, alt, x, y = _encaixe(self.modelo, lw, lh, int(info.get("largura") or 16), int(info.get("altura") or 9))
            leitor = LeitorVideo(arq, larg, alt, float(self.modelo.get("inicio_s", 0)))
            self._cache.update({"leitor": leitor, "pos": (x, y)})
        q = leitor.quadro(max(0.0, t))
        tela = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
        if q is not None:
            x, y = self._cache["pos"]
            tela.alpha_composite(q, (max(0, x), max(0, y)), (max(0, -x), max(0, -y)))
        return tela

    def fechar(self) -> None:
        proc = self._cache.pop("processo", None)
        if proc is not None:
            proc.fechar()
        leitor = self._cache.pop("leitor", None)
        if leitor is not None:
            leitor.fechar()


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


def _encaixe(dados: dict, lw: int, lh: int, w: int, h: int) -> tuple[int, int, int, int]:
    """Tamanho e posição de uma imagem/vídeo: x, y = centro (0..1), largura = fração da largura do quadro."""
    larg = max(2, int(lw * float(dados.get("largura", 1.0))))
    alt = max(2, int(larg * h / max(w, 1)))
    cx, cy = float(dados.get("x", 0.5)) * lw, float(dados.get("y", 0.5)) * lh
    return larg, alt, int(cx - larg / 2), int(cy - alt / 2)


def _imagem_posicionada(dados: dict, lw: int, lh: int) -> Image.Image:
    arq = Path(dados["arquivo"]).expanduser()
    if not arq.is_file():
        raise ErroMotor2D(f"Imagem da camada não encontrada: {arq}")
    fonte = Image.open(arq).convert("RGBA")
    larg, alt, x, y = _encaixe(dados, lw, lh, fonte.width, fonte.height)
    tela = Image.new("RGBA", (lw, lh), (0, 0, 0, 0))
    tela.alpha_composite(fonte.resize((larg, alt), Image.LANCZOS), (max(0, x), max(0, y)),
                         (max(0, -x), max(0, -y)))
    return tela


class LeitorVideo:
    """Quadros RGBA de um vídeo (com transparência, se tiver), lidos em sequência pelo FFmpeg; busca se pular."""

    def __init__(self, arquivo: Path, largura: int, altura: int, inicio: float = 0.0):
        self.arquivo, self.w, self.h, self.inicio = Path(arquivo), largura, altura, inicio
        self.fps = float(midia.sondar(self.arquivo).get("fps") or 30)
        self.proc, self.pos, self.ultimo = None, -1, None

    def _abrir(self, indice: int):
        self.fechar()
        ini = self.inicio + indice / self.fps
        cmd = [midia._binario("ffmpeg"), "-hide_banner", "-loglevel", "error", "-c:v", "libvpx-vp9", "-ss", f"{ini:.3f}",
               "-i", str(self.arquivo), "-vf", f"scale={self.w}:{self.h}", "-f", "rawvideo", "-pix_fmt", "rgba", "-"]
        if self.arquivo.suffix.lower() != ".webm":
            cmd.remove("-c:v")
            cmd.remove("libvpx-vp9")
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.pos = indice - 1

    def quadro(self, t: float) -> Image.Image | None:
        indice = max(0, int(t * self.fps))
        if self.proc is None or indice < self.pos or indice > self.pos + 30:
            self._abrir(indice)
        tam = self.w * self.h * 4
        while self.pos < indice:
            bruto = self.proc.stdout.read(tam)
            if len(bruto) < tam:  # acabou o vídeo: segura o último quadro
                return self.ultimo
            self.pos += 1
            self.ultimo = Image.frombuffer("RGBA", (self.w, self.h), bruto, "raw", "RGBA", 0, 1)
        return self.ultimo

    def fechar(self):
        if self.proc is not None:
            self.proc.kill()
            self.proc.wait()
            self.proc = None


def preparar(camadas, largura: int, altura: int) -> list[CamadaPronta]:
    lw, lh = round(largura * SOBRA), round(altura * SOBRA)
    prontas = []
    from lampworks.producao import primitivas

    for c in sorted(camadas, key=lambda c: c.profundidade):
        if c.tipo == "imagem":
            img = _imagem_posicionada(c.dados, lw, lh)
            caixa = img.getchannel("A").getbbox()
            centro = ((caixa[0] + caixa[2]) / 2, (caixa[1] + caixa[3]) / 2) if caixa else (lw / 2, lh / 2)
            prontas.append(CamadaPronta(img, centro, caixa, c.profundidade, c.entrada, c.movimento, c.atraso_s, c.nome,
                                        na_tela=getattr(c, "na_tela", False)))
            continue
        if c.tipo == "video":
            prontas.append(CamadaPronta(None, (lw / 2, lh / 2), (0, 0, lw, lh), c.profundidade, c.entrada, c.movimento,
                                        c.atraso_s, c.nome, "video", dict(c.dados), (lw, lh),
                                        na_tela=getattr(c, "na_tela", False)))
            continue
        if c.tipo == "capacidade":
            prontas.append(CamadaPronta(None, (lw / 2, lh / 2), (0, 0, lw, lh), c.profundidade, c.entrada, c.movimento,
                                        c.atraso_s, c.nome, "capacidade", dict(c.dados), (lw, lh),
                                        na_tela=getattr(c, "na_tela", False)))
            continue
        if c.tipo != "svg":
            prontas.append(CamadaPronta(None, (lw / 2, lh / 2), (0, 0, lw, lh), c.profundidade, c.entrada, c.movimento,
                                        c.atraso_s, c.nome, c.tipo, primitivas.validar(c.tipo, c.dados), (lw, lh),
                                        na_tela=getattr(c, "na_tela", False)))
            continue
        img = rasterizar(c.svg, lw, lh)
        caixa = img.getchannel("A").getbbox()
        if caixa:
            centro = ((caixa[0] + caixa[2]) / 2, (caixa[1] + caixa[3]) / 2)
        else:
            centro = (lw / 2, lh / 2)
        prontas.append(CamadaPronta(img, centro, caixa, c.profundidade, c.entrada, c.movimento, c.atraso_s, c.nome,
                                    na_tela=getattr(c, "na_tela", False)))
    return prontas


def _suave(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def curva(q: float, nome: str = "suave") -> float:
    """Progresso 0..1 com aceleração: suave (começa e termina devagar), linear, entrada (acelera), saida (freia)."""
    q = max(0.0, min(1.0, q))
    if nome == "linear":
        return q
    if nome == "entrada":
        return q * q * q
    if nome == "saida":
        return 1 - (1 - q) ** 3
    return q * q * (3 - 2 * q)


def _camera(camera: str, p: float, largura: int, altura: int, nome_curva: str = "suave") -> tuple[float, float, float]:
    """(zoom, dx, dy) da câmera no progresso p (0..1) da cena."""
    q = curva(p, nome_curva)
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


ZOOM_PLANO = {"geral": 1.0, "medio": 1.45, "close": 2.1, "detalhe": 3.0}


def plano_em(planos, t: float, duracao: float):
    """(plano, progresso dentro do plano, índice) no instante t."""
    if not planos:
        return None, 0.0, -1
    total = sum(pl.peso for pl in planos)
    ini = 0.0
    for i, pl in enumerate(planos):
        fim = ini + duracao * pl.peso / total
        if t < fim or i == len(planos) - 1:
            return pl, (t - ini) / max(0.001, fim - ini), i
        ini = fim
    return planos[-1], 1.0, len(planos) - 1


def _transformacao_plano(pl, q: float, largura: int, altura: int,
                         nome_curva: str = "suave") -> tuple[float, float, float, float]:
    """(zoom, foco_x, foco_y, inclinação) do plano no progresso q."""
    z = ZOOM_PLANO[pl.enquadramento]
    qq = curva(q, nome_curva)
    fx, fy = pl.foco[0] * largura, pl.foco[1] * altura
    if pl.movimento == "aproximar":
        z *= 1 + 0.18 * qq
    elif pl.movimento == "afastar":
        z *= 1.18 - 0.18 * qq
    elif pl.movimento in ("pan_esquerda", "pan_direita"):
        fx += (1 if pl.movimento == "pan_direita" else -1) * largura * 0.12 / z * (qq - 0.5) * 2
    elif pl.movimento in ("subir", "descer"):
        fy += (1 if pl.movimento == "descer" else -1) * altura * 0.12 / z * (qq - 0.5) * 2
    z *= 1 + abs(math.sin(math.radians(pl.inclinacao))) * 1.1  # câmera inclinada: zoom extra para não mostrar borda
    # o enquadramento nunca mostra fora do desenho
    fx = min(max(fx, largura / (2 * z)), largura - largura / (2 * z))
    fy = min(max(fy, altura / (2 * z)), altura - altura / (2 * z))
    return z, fx, fy, pl.inclinacao


def compor_quadro(prontas: list[CamadaPronta], t: float, duracao: float, camera: str,
                  largura: int, altura: int, fundo: Image.Image | None = None, planos=None,
                  nome_curva: str = "suave") -> Image.Image:
    p = 0.0 if duracao <= 0 else min(1.0, t / duracao)
    zoom, cdx, cdy = _camera(camera, p, largura, altura, nome_curva)
    pl, q, _ = plano_em(planos, t, duracao)
    if pl is not None:  # o plano manda na câmera
        zoom, cdx, cdy = 1.0, 0.0, 0.0
        z_pl, f_x, f_y, inclina = _transformacao_plano(pl, q, largura, altura, nome_curva)
    quadro = (fundo.convert("RGBA").resize((largura, altura)) if fundo is not None
              else Image.new("RGBA", (largura, altura), (0, 0, 0, 255)))
    for c in prontas:
        local = t - c.atraso
        if local < 0 and c.entrada != "nenhuma":
            continue
        k = 0.35 + 0.65 * c.profundidade  # paralaxe: a frente mexe mais
        escala = (1 + (zoom - 1) * k) / SOBRA
        dx, dy = cdx * k, cdy * k
        if c.na_tela:  # título/crédito: fica parado na tela, fora da câmera e dos planos
            escala, dx, dy = 1 / SOBRA, 0.0, 0.0
        escala_base = escala  # posição do desenho não muda quando ele cresce ou pulsa
        angulo, alfa = 0.0, 1.0
        fonte = c.imagem(local, duracao - c.atraso)
        lw, lh = fonte.size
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
        if pl is not None and not c.na_tela:  # leva o foco do plano ao centro, com leve paralaxe entre camadas
            par = 0.9 + 0.1 * c.profundidade
            destino = [largura / 2 + (destino[0] - f_x) * z_pl * par, altura / 2 + (destino[1] - f_y) * z_pl * par]
            escala *= z_pl
            angulo += inclina
        inv = _matriz_inversa(destino[0], destino[1], escala, angulo, piv)
        # só a área onde a camada tem desenho é transformada (bem mais rápido que o quadro inteiro)
        regiao = c.regiao_em(local, duracao - c.atraso)
        if regiao is None:
            continue
        fx = np.linalg.inv(np.array([[inv[0], inv[1], inv[2]], [inv[3], inv[4], inv[5]], [0, 0, 1.0]]))
        cantos = [fx @ np.array([px, py, 1.0]) for px in (regiao[0], regiao[2]) for py in (regiao[1], regiao[3])]
        ox = max(0, int(math.floor(min(v[0] for v in cantos))) - 1)
        oy = max(0, int(math.floor(min(v[1] for v in cantos))) - 1)
        ex = min(largura, int(math.ceil(max(v[0] for v in cantos))) + 1)
        ey = min(altura, int(math.ceil(max(v[1] for v in cantos))) + 1)
        if ex - ox < 1 or ey - oy < 1:
            continue
        a_, b_, c_, d_, e_, f_ = inv
        camada = fonte.transform((ex - ox, ey - oy), Image.AFFINE,
                                 (a_, b_, c_ + a_ * ox + b_ * oy, d_, e_, f_ + d_ * ox + e_ * oy),
                                 resample=Image.BILINEAR)
        if c.entrada == "desenhar" and local < DUR_DESENHO:
            caixa = camada.getchannel("A").getbbox()
            if caixa:
                limite = caixa[0] + (caixa[2] - caixa[0]) * _suave(local / DUR_DESENHO)
                camada.paste((0, 0, 0, 0), (int(limite), 0, camada.width, camada.height))
        if alfa < 0.999:
            a = camada.getchannel("A").point(lambda v, f=max(0.0, alfa): int(v * f))
            camada.putalpha(a)
        quadro.alpha_composite(camada, dest=(ox, oy))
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
            img = compor_quadro(prontas, t, duracao, arte.camera, largura, altura, fundo, arte.planos,
                                getattr(arte, "curva", "suave"))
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
    finally:
        for c in prontas:
            c.fechar()
    parcial.replace(destino)
    return Resultado2D(destino, quadro_chave, n, round(time.monotonic() - inicio, 2),
                       [{"nome": c.nome, "profundidade": c.profundidade, "entrada": c.entrada,
                         "movimento": c.movimento, "atraso_s": c.atraso, "vazia": c.caixa is None}
                        for c in prontas], arte.camera)


def renderizar_em_processo(arte_json: str, largura: int, altura: int, duracao: float, destino: str,
                           fundo_quadros: list[str] | None = None, fps: int = FPS) -> dict:
    """Mesma coisa que renderizar(), mas recebendo dados simples: roda em outro processo (usa todos os núcleos)."""
    from lampworks.producao.roteiro import Arte

    r = renderizar(Arte.model_validate_json(arte_json), largura, altura, duracao, Path(destino),
                   [Path(q) for q in fundo_quadros] if fundo_quadros else None, fps=fps)
    return {"quadros": r.quadros, "segundos": r.segundos, "camera": r.camera, "camadas": r.camadas}
