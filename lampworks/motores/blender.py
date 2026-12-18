"""Motor Blender: reconstrução 3D, câmera, luz e render, por script declarativo (sem código do agente).

O agente manda uma `cena_3d` validada (objetos, câmera, luz, animação — o mesmo formato do
LampWorks desde a 3.0). O adaptador grava o JSON e chama `motor3d.renderizar`, que roda o Blender
headless (`blender -b --factory-startup --python blender_cena.py`). Os quadros PNG viram MP4 pelo
FFmpeg. Sem Blender instalado, o plano B da ficha (arquivo/FFmpeg) entra sozinho.
"""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

from lampworks.motores.base import ErroMotor, Motor, Operacao, resolver_caminho


class MotorBlender(Motor):
    nome = "blender"
    titulo = "Blender"
    descricao = "Reconstrução 3D, câmera, luz, modelos e render headless por cena 3D declarativa (JSON validado)."
    licenca = "GPL (programa externo; o LampWorks só o chama)"
    site = "https://www.blender.org/download/lts/"
    OPERACOES = {
        "cena_3d": "grava e valida a cena 3D declarativa (objetos, câmera, luzes, animação) na pasta do motor",
        "modelo": "confere um modelo 3D (.glb/.gltf/.obj/.fbx/.stl) que esteja dentro da pasta do projeto",
    }
    CAPACIDADES = ["3d", "reconstrucao_3d", "camera", "luz", "modelos", "render_cpu"]

    def binario(self) -> str | None:
        from lampworks.producao import motor3d

        return motor3d.blender()

    def detectar(self) -> dict:
        from lampworks.producao import motor3d

        estado = super().detectar()
        info = motor3d.disponivel()
        exe = info.get("blender")
        estado.update({"cli": exe, "mcp": False, "instalado": bool(info.get("disponivel")),
                       "versao_fixa": "4.2 LTS (recomendado; o do sistema serve)",
                       "motivo": "" if info.get("disponivel") else info.get("motivo", "Blender não encontrado"),
                       "faltando": [] if info.get("disponivel") else [info.get("motivo", "Blender não encontrado")],
                       "aviso": "CPU: Cycles funciona; EEVEE depende da GPU. O pacote do sistema pode vir sem "
                                "OpenImageDenoise (o LampWorks limpa o ruído pelo FFmpeg)."})
        if exe:
            estado["versao"] = self._versao(exe, ["--version"])
        return estado

    def _executar_uma(self, projeto: Path, op: Operacao) -> dict:
        from lampworks.producao import roteiro as mod_roteiro

        projeto = Path(projeto)
        p = op.params
        if op.op == "cena_3d":
            bruta = p.get("cena")
            if not isinstance(bruta, dict):
                raise ErroMotor("cena_3d precisa de 'cena' (objeto JSON com objetos e/ou ambiente)")
            # modelo com caminho relativo: resolve dentro da caixa de areia antes de validar
            cena = json.loads(json.dumps(bruta))
            for obj in cena.get("objetos", []) or []:
                if isinstance(obj, dict) and obj.get("tipo") == "modelo" and obj.get("arquivo"):
                    alvo = resolver_caminho(projeto, obj["arquivo"])
                    if not alvo.is_file():
                        raise ErroMotor(f"modelo 3D não encontrado: {obj['arquivo']}")
                    obj["arquivo"] = str(alvo)
            try:
                valida = mod_roteiro.Cena3D.model_validate(cena)
            except Exception as e:
                raise ErroMotor(f"cena 3D inválida: {e}") from e
            pasta = self.pasta_motor(projeto)
            (pasta / "cena_3d.json").write_text(valida.model_dump_json(indent=2), encoding="utf-8")
            return {"arquivo": "motor/cena_3d.json", "objetos": len(valida.objetos),
                    "ambiente": valida.ambiente, "luzes": len(valida.luzes)}
        if op.op == "modelo":
            alvo = resolver_caminho(projeto, str(p.get("arquivo") or ""))
            if not alvo.is_file():
                raise ErroMotor(f"modelo não encontrado: {p.get('arquivo')}")
            if alvo.suffix.lower() not in (".glb", ".gltf", ".obj", ".fbx", ".stl"):
                raise ErroMotor("formato de modelo não aceito (use .glb, .gltf, .obj, .fbx ou .stl)")
            return {"arquivo": str(alvo.relative_to(projeto.resolve())), "sufixo": alvo.suffix.lower()}
        raise ErroMotor(f"operação desconhecida do Blender: {op.op}")

    def _cena(self, projeto: Path):
        from lampworks.producao import roteiro as mod_roteiro

        arq = self.pasta_motor(projeto) / "cena_3d.json"
        if not arq.exists():
            raise ErroMotor("nenhuma cena 3D definida: rode a operação 'cena_3d' antes")
        return mod_roteiro.Cena3D.model_validate_json(arq.read_text(encoding="utf-8"))

    def renderizar(self, projeto: Path, perfil: str = "padrao", **kwargs) -> Path:
        from lampworks import midia
        from lampworks.producao import motor3d

        projeto = Path(projeto)
        self.exigir_instalado()
        cena = self._cena(projeto)
        largura = int(kwargs.get("largura", 1920))
        altura = int(kwargs.get("altura", 1080))
        duracao = float(kwargs.get("duracao_s", 4.0))
        fps = int(kwargs.get("fps", 30))
        pasta_3d = self.pasta_motor(projeto) / "3d"
        inicio = time.monotonic()
        try:
            resultado = motor3d.renderizar(cena, largura, altura, duracao, pasta_3d)
        except motor3d.ErroMotor3D as e:
            raise ErroMotor(str(e)) from e
        saida = resolver_caminho(projeto, str(kwargs.get("saida") or "render.mp4"))
        saida.parent.mkdir(parents=True, exist_ok=True)
        filtro = f"scale={largura}:{altura}:flags=lanczos,format=yuv420p"
        midia.ffmpeg("-y", "-framerate", str(resultado.fps), "-i", str(pasta_3d / "q_%04d.png"), "-vf", filtro,
                     "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-an",
                     "-movflags", "+faststart", str(saida), tempo_limite=1800)
        info = {"arquivo": str(saida.relative_to(projeto.resolve())), "quadros": len(resultado.quadros),
                "fps": resultado.fps, "amostras": resultado.amostras, "resolucao_3d": [resultado.largura, resultado.altura],
                "segundos_3d": resultado.segundos, "segundos_total": round(time.monotonic() - inicio, 2)}
        (self.pasta_motor(projeto) / "render_3d.json").write_text(json.dumps(info, ensure_ascii=False, indent=2),
                                                                  encoding="utf-8")
        return saida

    def previa(self, projeto: Path, t: float = 0.0, **kwargs) -> Path:
        from PIL import Image

        projeto = Path(projeto)
        pasta_3d = self.pasta_motor(projeto) / "3d"
        quadros = sorted(pasta_3d.glob("q_*.png"))
        if not quadros:
            self.renderizar(projeto, **kwargs)
            quadros = sorted(pasta_3d.glob("q_*.png"))
        if not quadros:
            raise ErroMotor("o Blender não deixou quadros para a prévia")
        duracao = float(kwargs.get("duracao_s", 4.0))
        indice = min(len(quadros) - 1, max(0, int(float(t) / max(0.1, duracao) * len(quadros))))
        saida = resolver_caminho(projeto, str(kwargs.get("saida") or "previa.jpg"))
        with Image.open(quadros[indice]) as img:
            img.convert("RGB").save(saida, quality=90)
        return saida
