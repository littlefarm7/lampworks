"""Motor EffectCraft: composição, VFX e motion graphics (alfa, Rust).

CLI documentado (v0.26.0):
  effectcraft-cli exec comp.new --params '{"name":"Main","width":1920,"height":1080}' --empty --save-as cena.ecproj --json
  effectcraft-cli exec <comando> '<json>' cena.ecproj --save --json
  effectcraft-cli set Main '#1' transform/position '[100,360]' --time 0 cena.ecproj --save
  effectcraft-cli render --comp Main --out cena.mp4 cena.ecproj
  effectcraft-cli render-frame --comp Main --time 1.0 --out previa.png cena.ecproj

O adaptador valida caminhos (caixa de areia), não executa código do agente e passa só comandos
declarados (lista `OPERACOES_COMANDOS`), com parâmetros em JSON.
"""

from __future__ import annotations

import json
from pathlib import Path

from lampworks.motores.base import ErroMotor, Operacao, resolver_caminho
from lampworks.motores.cli_externo import MotorCli

# comandos de composição que o agente pode pedir numa cena (nomes do EffectCraft)
COMANDOS_CONHECIDOS = {
    "comp.new", "layer.newSolid", "layer.newText", "layer.newShape", "layer.newNull", "layer.newComp",
    "layer.newImage", "layer.newVideo", "layer.newFootage", "layer.rename", "layer.delete", "layer.duplicate",
    "layer.parent", "layer.precompose", "layer.transform", "layer.mask", "layer.style",
    "timeline.insert_keyframe", "timeline.delete_keyframe", "timeline.setKeyframe",
    "effects.apply", "effects.remove", "effects.setParam", "effects.enable", "effects.disable",
    "track.motion", "track.camera", "track.mask", "track.warpStabilizer", "track.point", "track.planar",
    "keyframe.set", "property.set", "camera.create", "camera.createFromSolve", "light.create",
    "shape.rect", "shape.ellipse", "shape.path", "shape.polygon", "shape.star",
    "text.new", "text.edit", "file.import", "file.exportLottie", "file.save", "comp.settings",
    "sequence.new", "render.queue.add", "project.new",
}


class MotorEffectCraft(MotorCli):
    nome = "effectcraft"
    BINARIO = "effectcraft-cli"
    OPERACOES = {
        "exec": "roda um comando de engine do EffectCraft (ex.: layer.newText, effects.apply, timeline.insert_keyframe)",
        "set": "define uma propriedade de camada por caminho (ex.: transform/position, transform/opacity)",
        "listar_comandos": "lista os comandos de engine disponíveis (do próprio CLI)",
    }
    CAPACIDADES = ["composicao", "vfx", "motion_graphics", "tipografia", "particulas", "3d_camera", "lottie",
                   "mcp"]

    def mcp_args(self) -> list[str]:
        return ["mcp"]

    def _arquivo_proj(self, projeto: Path, op: Operacao) -> Path:
        rel = str(op.params.get("projeto") or self._projeto_padrao(projeto))
        alvo = resolver_caminho(projeto, rel)
        if not alvo.exists():
            raise ErroMotor(f"projeto do EffectCraft não encontrado: {rel}. Crie antes (criar_projeto).")
        return alvo

    def _projeto_padrao(self, projeto: Path) -> str:
        for base in (Path(projeto), Path(projeto) / "motor"):
            achados = sorted(base.glob("*.ecproj"))
            if achados:
                return str(achados[0].relative_to(Path(projeto).resolve()))
        return "cena.ecproj"

    def criar_projeto(self, projeto: Path, **kwargs) -> dict:
        projeto = Path(projeto)
        self.exigir_instalado()
        rel = str(kwargs.get("arquivo") or "cena.ecproj")
        alvo = resolver_caminho(projeto, rel)
        alvo.parent.mkdir(parents=True, exist_ok=True)
        comp = str(kwargs.get("comp") or "Main")
        largura = int(kwargs.get("largura", 1920))
        altura = int(kwargs.get("altura", 1080))
        params = json.dumps({"name": comp, "width": largura, "height": altura}, ensure_ascii=False)
        proc = self._rodar(projeto, ["exec", "comp.new", "--params", params, "--empty", "--save-as", rel, "--json"])
        if not alvo.exists():
            raise ErroMotor(f"o EffectCraft não criou o projeto {rel}: {(proc.stderr or proc.stdout)[-400:]}")
        pasta = self.pasta_motor(projeto)
        info = {"motor": self.nome, "projeto": rel, "comp": comp, "largura": largura, "altura": altura,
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
            if comando not in COMANDOS_CONHECIDOS:
                raise ErroMotor(f"comando não permitido no EffectCraft: {comando!r}. Use um dos conhecidos "
                                f"(ex.: effects.apply, layer.newText, timeline.insert_keyframe) ou listar_comandos "
                                "para ver o que existe nesta versão.")
            proj = self._arquivo_proj(projeto, op)
            rel_proj = str(proj.relative_to(projeto.resolve()))
            params = self._validar_caminhos(projeto, dict(p.get("params") or {}))
            args = ["exec", comando, json.dumps(params, ensure_ascii=False), rel_proj, "--json"]
            if p.get("salvar", True):
                args.insert(-1, "--save")
            proc = self._rodar(projeto, args, tempo=int(p.get("tempo_s", 900)))
            return {"comando": comando, **self._json(proc)}
        if op.op == "set":
            proj = self._arquivo_proj(projeto, op)
            rel_proj = str(proj.relative_to(projeto.resolve()))
            comp = str(p.get("comp") or "Main")
            camada = str(p.get("camada") or "#1")
            caminho = str(p.get("caminho") or "").strip("/")
            valor = p.get("valor")
            if not caminho:
                raise ErroMotor("set precisa de 'caminho' (ex.: transform/position)")
            texto_valor = valor if isinstance(valor, str) else json.dumps(valor, ensure_ascii=False)
            args = ["set", comp, camada, caminho, texto_valor]
            if p.get("tempo") is not None:
                args += ["--time", str(float(p["tempo"]))]
            args += [rel_proj, "--json"]
            if p.get("salvar", True):
                args.insert(-1, "--save")
            proc = self._rodar(projeto, args)
            return {"comp": comp, "camada": camada, "caminho": caminho, **self._json(proc)}
        raise ErroMotor(f"operação desconhecida do EffectCraft: {op.op}")

    def renderizar(self, projeto: Path, perfil: str = "padrao", **kwargs) -> Path:
        projeto = Path(projeto)
        self.exigir_instalado()
        comp = str(kwargs.get("comp") or "Main")
        saida_rel = str(kwargs.get("saida") or "render.mp4")
        saida = resolver_caminho(projeto, saida_rel)
        saida.parent.mkdir(parents=True, exist_ok=True)
        proj = resolver_caminho(projeto, str(kwargs.get("arquivo_proj") or self._projeto_padrao(projeto)))
        if not proj.exists():
            raise ErroMotor("projeto do EffectCraft não encontrado; rode criar_projeto antes")
        args = ["render", "--comp", comp, "--out", str(saida.relative_to(projeto.resolve())),
                str(proj.relative_to(projeto.resolve()))]
        if kwargs.get("qualidade"):
            args += ["--quality", str(kwargs["qualidade"])]
        self._rodar(projeto, args, tempo=int(kwargs.get("tempo_s", 3600)))
        if not saida.exists():
            raise ErroMotor("o EffectCraft não gerou o arquivo de render")
        return saida

    def previa(self, projeto: Path, t: float = 0.0, **kwargs) -> Path:
        projeto = Path(projeto)
        self.exigir_instalado()
        comp = str(kwargs.get("comp") or "Main")
        saida = resolver_caminho(projeto, str(kwargs.get("saida") or "previa.png"))
        proj = resolver_caminho(projeto, str(kwargs.get("arquivo_proj") or self._projeto_padrao(projeto)))
        if not proj.exists():
            raise ErroMotor("projeto do EffectCraft não encontrado; rode criar_projeto antes")
        args = ["render-frame", "--comp", comp, "--time", f"{float(t):.3f}",
                "--out", str(saida.relative_to(projeto.resolve())), str(proj.relative_to(projeto.resolve()))]
        self._rodar(projeto, args, tempo=int(kwargs.get("tempo_s", 600)))
        if not saida.exists():
            raise ErroMotor("o EffectCraft não gerou o quadro de prévia")
        return saida
