"""Motor FFmpeg: conversões, cortes, junções e a reserva que sempre funciona.

É o motor que vem dentro do app. Também é a reserva de todos os outros: quando um motor alfa
(FilmCraft, EffectCraft, AniCraft) ou o Blender falta, a produção registra o motivo e usa este.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from lampworks import midia
from lampworks.motores.base import ErroMotor, Motor, Operacao, resolver_caminho

IMAGENS = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff")


def _probe_duracao(arquivo: Path) -> float | None:
    try:
        ffprobe = midia._binario("ffprobe")
        proc = midia.rodar([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of",
                            "default=nw=1:nk=1", str(arquivo)], tempo_limite=60)
        return float(proc.stdout.strip()) if proc.stdout.strip() else None
    except Exception:
        return None


class MotorFfmpeg(Motor):
    nome = "ffmpeg"
    titulo = "FFmpeg"
    descricao = "Conversões, cortes, junções e a reserva que sempre funciona (vem dentro do app)."
    licenca = "LGPL/GPL"
    site = "https://ffmpeg.org"
    OPERACOES = {
        "cena_de_midia": "transforma uma imagem ou vídeo numa cena do tamanho e da duração pedidos",
        "extrair_quadro": "salva um quadro (JPG/PNG) de um vídeo num segundo escolhido",
        "converter": "converte um arquivo de vídeo para H.264/AAC no tamanho pedido",
        "cortar": "corta um trecho de um vídeo",
        "juntar": "junta vários clipes em sequência num vídeo só",
    }
    CAPACIDADES = ["imagem", "video", "conversao", "corte", "juncao", "reserva"]

    def binario(self) -> str | None:
        try:
            return midia._binario("ffmpeg")
        except Exception:
            return None

    def detectar(self) -> dict:
        estado = super().detectar()
        estado["mcp"] = False
        try:
            estado["ffprobe"] = midia._binario("ffprobe")
        except Exception:
            estado["ffprobe"] = None
            if estado["instalado"]:
                estado["faltando"].append("ffprobe não encontrado")
        return estado

    def _executar_uma(self, projeto: Path, op: Operacao) -> dict:
        p = op.params
        if op.op == "cena_de_midia":
            return self._cena_de_midia(projeto, p)
        if op.op == "extrair_quadro":
            return self._extrair_quadro(projeto, p)
        if op.op == "converter":
            return self._converter(projeto, p)
        if op.op == "cortar":
            return self._cortar(projeto, p)
        if op.op == "juntar":
            return self._juntar(projeto, p)
        raise ErroMotor(f"operação desconhecida do FFmpeg: {op.op}")

    def _cena_de_midia(self, projeto: Path, p: dict) -> dict:
        entrada = resolver_caminho(projeto, p.get("entrada", ""))
        if not entrada.is_file():
            raise ErroMotor(f"mídia de entrada não encontrada: {p.get('entrada')}")
        saida = resolver_caminho(projeto, p.get("saida", "render.mp4"))
        saida.parent.mkdir(parents=True, exist_ok=True)
        largura = int(p.get("largura", 1920))
        altura = int(p.get("altura", 1080))
        fps = int(p.get("fps", 30))
        dur = float(p.get("duracao_s", 4.0))
        if not (0.2 <= dur <= 180):
            raise ErroMotor("duracao_s precisa ficar entre 0,2 e 180 segundos")
        if not (64 <= largura <= 7680 and 64 <= altura <= 7680):
            raise ErroMotor("largura/altura fora do intervalo aceito (64 a 7680)")
        zoom = float(p.get("zoom", 0.06) or 0.0)
        eh_imagem = entrada.suffix.lower() in IMAGENS
        comum = ["-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
                 "-movflags", "+faststart"]
        if eh_imagem:
            if zoom > 0:
                total = max(2, round(dur * fps))
                inc = round(zoom / total, 6)
                vf = (f"scale={largura * 2}:{altura * 2}:force_original_aspect_ratio=increase,"
                      f"crop={largura * 2}:{altura * 2},"
                      f"zoompan=z='min(zoom+{inc},{1 + zoom})':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                      f":d=1:s={largura}x{altura}:fps={fps},format=yuv420p")
            else:
                vf = (f"scale={largura}:{altura}:force_original_aspect_ratio=increase,"
                      f"crop={largura}:{altura},fps={fps},format=yuv420p")
            midia.ffmpeg("-y", "-loop", "1", "-t", f"{dur:.3f}", "-i", str(entrada), "-vf", vf, "-t", f"{dur:.3f}",
                         *comum, str(saida), tempo_limite=600)
        else:
            vf = (f"scale={largura}:{altura}:force_original_aspect_ratio=increase,"
                  f"crop={largura}:{altura},fps={fps},format=yuv420p")
            midia.ffmpeg("-y", "-stream_loop", "-1", "-t", f"{dur:.3f}", "-i", str(entrada), "-vf", vf,
                         *comum, str(saida), tempo_limite=600)
        duracao_real = _probe_duracao(saida)
        return {"arquivo": str(saida.relative_to(Path(projeto).resolve())), "duracao_s": duracao_real or dur,
                "largura": largura, "altura": altura, "fps": fps, "entrada": p.get("entrada"),
                "imagem": eh_imagem, "zoom": zoom}

    def _extrair_quadro(self, projeto: Path, p: dict) -> dict:
        entrada = resolver_caminho(projeto, p.get("entrada", ""))
        if not entrada.is_file():
            raise ErroMotor(f"vídeo não encontrado: {p.get('entrada')}")
        saida = resolver_caminho(projeto, p.get("saida", "previa.jpg"))
        saida.parent.mkdir(parents=True, exist_ok=True)
        em_s = max(0.0, float(p.get("em_s", 0.0)))
        args = ["-y", "-ss", f"{em_s:.3f}", "-i", str(entrada), "-frames:v", "1"]
        if p.get("largura"):
            largura = int(p["largura"])
            args += ["-vf", f"scale={largura}:-2"]
        args += ["-q:v", "3", str(saida)]
        midia.ffmpeg(*args, tempo_limite=120)
        if not saida.exists():
            raise ErroMotor("o FFmpeg não conseguiu extrair o quadro pedido")
        return {"arquivo": str(saida.relative_to(Path(projeto).resolve())), "em_s": em_s}

    def _converter(self, projeto: Path, p: dict) -> dict:
        entrada = resolver_caminho(projeto, p.get("entrada", ""))
        saida = resolver_caminho(projeto, p.get("saida", "convertido.mp4"))
        if not entrada.is_file():
            raise ErroMotor(f"arquivo não encontrado: {p.get('entrada')}")
        saida.parent.mkdir(parents=True, exist_ok=True)
        vf = []
        if p.get("largura") and p.get("altura"):
            vf = ["-vf", f"scale={int(p['largura'])}:{int(p['altura'])}:force_original_aspect_ratio=decrease,"
                        "pad=ceil(iw/2)*2:ceil(ih/2)*2"]
        if p.get("fps"):
            vf += ["-r", str(int(p["fps"]))]
        midia.ffmpeg("-y", "-i", str(entrada), *vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                     "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-c:a", "aac", "-b:a", "160k", str(saida),
                     tempo_limite=900)
        return {"arquivo": str(saida.relative_to(Path(projeto).resolve()))}

    def _cortar(self, projeto: Path, p: dict) -> dict:
        entrada = resolver_caminho(projeto, p.get("entrada", ""))
        saida = resolver_caminho(projeto, p.get("saida", "corte.mp4"))
        if not entrada.is_file():
            raise ErroMotor(f"arquivo não encontrado: {p.get('entrada')}")
        saida.parent.mkdir(parents=True, exist_ok=True)
        inicio = max(0.0, float(p.get("inicio_s", 0.0)))
        dur = max(0.1, float(p.get("duracao_s", 1.0)))
        midia.ffmpeg("-y", "-ss", f"{inicio:.3f}", "-i", str(entrada), "-t", f"{dur:.3f}",
                     "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p",
                     "-c:a", "aac", "-b:a", "160k", str(saida), tempo_limite=600)
        return {"arquivo": str(saida.relative_to(Path(projeto).resolve())), "inicio_s": inicio, "duracao_s": dur}

    def _juntar(self, projeto: Path, p: dict) -> dict:
        entradas = p.get("entradas") or []
        if not entradas:
            raise ErroMotor("juntar precisa de 'entradas' (lista de clipes)")
        saida = resolver_caminho(projeto, p.get("saida", "render.mp4"))
        saida.parent.mkdir(parents=True, exist_ok=True)
        args: list[str] = ["-y"]
        filtros = ""
        for i, rel in enumerate(entradas):
            arq = resolver_caminho(projeto, rel)
            if not arq.is_file():
                raise ErroMotor(f"clipe não encontrado: {rel}")
            args += ["-i", str(arq)]
            filtros += f"[{i}:v]"
        filtros += f"concat=n={len(entradas)}:v=1:a=0,format=yuv420p[v]"
        fps = int(p.get("fps", 30))
        args += ["-filter_complex", filtros, "-map", "[v]", "-r", str(fps), "-an", "-c:v", "libx264",
                 "-preset", "veryfast", "-crf", "21", "-movflags", "+faststart", str(saida)]
        midia.ffmpeg(*args, tempo_limite=1800)
        return {"arquivo": str(saida.relative_to(Path(projeto).resolve())), "clipes": len(entradas),
                "duracao_s": _probe_duracao(saida)}

    def previa(self, projeto: Path, t: float = 0.0, **kwargs) -> Path:
        projeto = Path(projeto)
        origem = kwargs.get("origem") or "render.mp4"
        saida = projeto / (kwargs.get("nome") or "previa.jpg")
        self._validar(Operacao("extrair_quadro", {}))
        self.executar(projeto, [{"op": "extrair_quadro", "entrada": origem, "saida": str(saida.relative_to(projeto)),
                                 "em_s": float(t), **({"largura": kwargs["largura"]} if kwargs.get("largura") else {})}])
        return saida

    def renderizar(self, projeto: Path, perfil: str = "padrao", **kwargs) -> Path:
        projeto = Path(projeto)
        saida = kwargs.get("saida")
        alvo = resolver_caminho(projeto, saida) if saida else projeto / "render.mp4"
        if not alvo.exists():
            raise ErroMotor("nenhum render pronto: rode a operação 'cena_de_midia' ou 'juntar' antes")
        return alvo
