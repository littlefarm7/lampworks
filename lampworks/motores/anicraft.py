"""Motor AniCraft: animação 2D vetorial (alfa inicial, Rust).

CLI documentado (v0.3.0):
  anicraft-cli new <saida.anicraft>
  anicraft-cli exec <projeto.anicraft> <comando> '<json>' --save
  anicraft-cli render <projeto.anicraft> --frame 12 --out quadro.png
  anicraft-cli render-seq <projeto.anicraft> --out-dir quadros --scale 0.5

O adaptador roda só comandos declarados, com o diretório de trabalho na pasta do projeto, e
transforma a sequência de PNGs em MP4 pelo FFmpeg (reserva que sempre existe).
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from lampworks.motores.base import ErroMotor, Operacao, resolver_caminho
from lampworks.motores.cli_externo import MotorCli


class MotorAniCraft(MotorCli):
    nome = "anicraft"
    BINARIO = "anicraft-cli"
    OPERACOES = {
        "exec": "roda um comando de engine do AniCraft (ex.: draw.rect, timeline.insert_keyframe) no projeto .anicraft",
        "listar_comandos": "lista os comandos de engine disponíveis (do próprio CLI)",
    }
    CAPACIDADES = ["animacao_2d", "vetorial", "tweens", "simbolos", "importa_svg", "importa_xfl", "mcp"]

    def mcp_args(self) -> list[str]:
        return ["mcp"]

    def _projeto(self, projeto: Path, op: Operacao) -> Path:
        rel = str(op.params.get("projeto") or self._projeto_padrao(projeto))
        alvo = resolver_caminho(projeto, rel)
        if not alvo.exists():
            raise ErroMotor(f"projeto do AniCraft não encontrado: {rel}. Crie antes (criar_projeto).")
        return alvo

    def _projeto_padrao(self, projeto: Path) -> str:
        for base in (Path(projeto), Path(projeto) / "motor"):
            achados = sorted(base.glob("*.anicraft"))
            if achados:
                return str(achados[0].relative_to(Path(projeto).resolve()))
        return "cena.anicraft"

    def criar_projeto(self, projeto: Path, **kwargs) -> dict:
        projeto = Path(projeto)
        self.exigir_instalado()
        rel = str(kwargs.get("arquivo") or "cena.anicraft")
        alvo = resolver_caminho(projeto, rel)
        alvo.parent.mkdir(parents=True, exist_ok=True)
        largura = int(kwargs.get("largura", 1920))
        altura = int(kwargs.get("altura", 1080))
        fps = int(kwargs.get("fps", 30))
        args = ["new", rel, "--width", str(largura), "--height", str(altura), "--fps", str(fps)]
        proc = self._rodar(projeto, args)
        if proc.returncode != 0 or not alvo.exists():
            # versões antigas do CLI podem não aceitar as opções: tenta o básico
            proc = self._rodar(projeto, ["new", rel])
        if not alvo.exists():
            raise ErroMotor(f"o AniCraft não criou o projeto {rel}: {(proc.stderr or proc.stdout)[-400:]}")
        pasta = self.pasta_motor(projeto)
        info = {"motor": self.nome, "projeto": rel, "largura": largura, "altura": altura, "fps": fps,
                "pasta": str(pasta)}
        (pasta / "motor.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
        return info

    def _executar_uma(self, projeto: Path, op: Operacao) -> dict:
        projeto = Path(projeto)
        p = op.params
        if op.op == "listar_comandos":
            proc = self._rodar(projeto, ["commands"], tempo=120)
            return {"comandos": (proc.stdout or "").strip()[:20000]}
        if op.op == "exec":
            comando = str(p.get("comando") or "").strip()
            if not comando or not all(c.isalnum() or c in "._" for c in comando):
                raise ErroMotor(f"nome de comando inválido no AniCraft: {comando!r}")
            proj = self._projeto(projeto, op)
            rel_proj = str(proj.relative_to(projeto.resolve()))
            params = self._validar_caminhos(projeto, dict(p.get("params") or {}))
            args = ["exec", rel_proj, comando, json.dumps(params, ensure_ascii=False)]
            if p.get("salvar", True):
                args.append("--save")
            proc = self._rodar(projeto, args)
            return {"comando": comando, **self._json(proc)}
        raise ErroMotor(f"operação desconhecida do AniCraft: {op.op}")

    def renderizar(self, projeto: Path, perfil: str = "padrao", **kwargs) -> Path:
        from lampworks import midia

        projeto = Path(projeto)
        self.exigir_instalado()
        proj = resolver_caminho(projeto, str(kwargs.get("arquivo_proj") or self._projeto_padrao(projeto)))
        if not proj.exists():
            raise ErroMotor("projeto do AniCraft não encontrado; rode criar_projeto antes")
        rel_proj = str(proj.relative_to(projeto.resolve()))
        quadros_rel = str(kwargs.get("quadros_dir") or "motor/quadros")
        quadros = resolver_caminho(projeto, quadros_rel)
        if quadros.exists():
            shutil.rmtree(quadros)
        quadros.mkdir(parents=True, exist_ok=True)
        args = ["render-seq", rel_proj, "--out-dir", quadros_rel]
        if kwargs.get("escala"):
            args += ["--scale", str(kwargs["escala"])]
        self._rodar(projeto, args, tempo=int(kwargs.get("tempo_s", 1800)))
        saida = resolver_caminho(projeto, str(kwargs.get("saida") or "render.mp4"))
        fps = int(kwargs.get("fps", 30))
        self.sequencia_para_video(quadros, saida, fps)
        return saida

    @staticmethod
    def sequencia_para_video(pasta_quadros: Path, saida: Path, fps: int = 30) -> None:
        """Transforma PNGs soltos (qualquer nome) em MP4 H.264 com o FFmpeg."""
        from lampworks import midia

        imagens = sorted(p for p in Path(pasta_quadros).rglob("*") if p.suffix.lower() in (".png", ".jpg", ".jpeg"))
        if not imagens:
            raise ErroMotor("o AniCraft não gerou quadros em render-seq")
        seq = Path(pasta_quadros) / "_seq"
        if seq.exists():
            shutil.rmtree(seq)
        seq.mkdir()
        for i, img in enumerate(imagens):
            shutil.copyfile(img, seq / f"seq_{i:05d}{img.suffix.lower()}")
        saida.parent.mkdir(parents=True, exist_ok=True)
        midia.ffmpeg("-y", "-framerate", str(fps), "-i", str(seq / "seq_%05d.png"), "-c:v", "libx264",
                     "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                     str(saida), tempo_limite=1200)

    def previa(self, projeto: Path, t: float = 0.0, **kwargs) -> Path:
        projeto = Path(projeto)
        self.exigir_instalado()
        proj = resolver_caminho(projeto, str(kwargs.get("arquivo_proj") or self._projeto_padrao(projeto)))
        if not proj.exists():
            raise ErroMotor("projeto do AniCraft não encontrado; rode criar_projeto antes")
        fps = int(kwargs.get("fps", 30))
        frame = max(0, int(round(float(t) * fps)))
        saida = resolver_caminho(projeto, str(kwargs.get("saida") or "previa.png"))
        args = ["render", str(proj.relative_to(projeto.resolve())), "--frame", str(frame),
                "--out", str(saida.relative_to(projeto.resolve()))]
        self._rodar(projeto, args, tempo=600)
        if not saida.exists():
            raise ErroMotor("o AniCraft não gerou o quadro de prévia")
        return saida
