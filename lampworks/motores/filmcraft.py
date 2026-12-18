"""Motor FilmCraft: montagem, cor, mixagem e export final (editor não linear em Rust, alfa).

CLI documentado (v0.21.1):
  filmcraft-cli --project p.fcproj --save import a.mp4 b.mp4
  filmcraft-cli --project p.fcproj --save run -        (linhas JSON {"id": comando, "params": {...}})
  filmcraft-cli --project p.fcproj export saida.mp4 [--preset "YouTube 1080p Full HD"]

O MCP cru do FilmCraft não é confinado a pastas; o LampWorks NÃO o entrega ao agente. Tudo passa
por este adaptador, que valida caminhos e só aceita comandos declarados.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from lampworks.motores.base import ErroMotor, Motor, Operacao, resolver_caminho
from lampworks.motores.cli_externo import MotorCli

COMANDO_OK = re.compile(r"^[A-Za-z][A-Za-z0-9_.]*$")
# comandos que abrem/escrevem arquivos fora do projeto ficam de fora; a exportação tem operação própria
COMANDOS_BLOQUEADOS = {"file.open", "file.new", "file.save", "file.saveAs", "file.import", "file.exportMedia"}


class MotorFilmCraft(MotorCli):
    nome = "filmcraft"
    BINARIO = "filmcraft-cli"
    OPERACOES = {
        "importar": "importa mídia (clipes, imagens, áudio) para o projeto .fcproj",
        "executar": "roda comandos do motor (ex.: timeline.place, effects.apply) via `run -` com JSON lines",
        "exportar": "exporta a sequência para um arquivo dentro da pasta do projeto (H.264 por padrão)",
    }
    CAPACIDADES = ["montagem", "cor", "mixagem", "export_final", "mcp_headless"]

    def mcp_args(self) -> list[str]:
        return ["mcp", "--headless"]

    def criar_projeto(self, projeto: Path, **kwargs) -> dict:
        projeto = Path(projeto)
        pasta = self.pasta_motor(projeto)
        nome = str(kwargs.get("arquivo") or "montagem.fcproj")
        alvo = resolver_caminho(projeto, nome)
        alvo.parent.mkdir(parents=True, exist_ok=True)
        if not alvo.exists():
            alvo.write_text("{}\n", encoding="utf-8")  # o CLI completa o projeto no primeiro import/exec --save
        info = {"motor": self.nome, "projeto": nome, "pasta": str(pasta), "params": kwargs}
        (pasta / "motor.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
        return info

    def _projeto_rel(self, projeto: Path, op: Operacao) -> str:
        alvo = resolver_caminho(projeto, str(op.params.get("projeto") or "montagem.fcproj"))
        return str(alvo.relative_to(Path(projeto).resolve()))

    def _executar_uma(self, projeto: Path, op: Operacao) -> dict:
        p = op.params
        if op.op == "importar":
            arquivos = p.get("arquivos") or []
            if not arquivos:
                raise ErroMotor("importar precisa de 'arquivos' (lista de caminhos relativos)")
            rels = []
            for rel in arquivos:
                alvo = resolver_caminho(projeto, rel)
                if not alvo.exists():
                    raise ErroMotor(f"mídia não encontrada: {rel}")
                rels.append(str(alvo.relative_to(Path(projeto).resolve())))
            rel_proj = self._projeto_rel(projeto, op)
            proc = self._rodar(Path(projeto), ["--project", rel_proj, "--save", "import", *rels])
            saida = self._json(proc)
            return {"importados": rels, **saida}
        if op.op == "executar":
            rel_proj = self._projeto_rel(projeto, op)
            comandos = p.get("comandos")
            if comandos is None:
                comandos = [{"id": p.get("comando"), "params": p.get("params") or {}}]
            linhas = []
            for c in comandos:
                if isinstance(c, str):
                    c = {"id": c, "params": {}}
                cid = str(c.get("id") or "")
                if not COMANDO_OK.match(cid) or cid in COMANDOS_BLOQUEADOS or cid.startswith("file."):
                    raise ErroMotor(f"comando não permitido no FilmCraft: {cid!r}")
                params = self._validar_caminhos(projeto, dict(c.get("params") or {}))
                linhas.append(json.dumps({"id": cid, "params": params}, ensure_ascii=False))
            if not linhas:
                raise ErroMotor("executar precisa de pelo menos um comando")
            entrada = "\n".join(linhas) + "\n"
            proc = self._rodar(Path(projeto), ["--project", rel_proj, "--save", "run", "-"], entrada=entrada)
            saida = []
            for linha in (proc.stdout or "").splitlines():
                linha = linha.strip()
                if not linha.startswith("{"):
                    continue
                try:
                    saida.append(json.loads(linha))
                except ValueError:
                    continue
            falhos = [x for x in saida if x.get("ok") is False]
            if falhos:
                raise ErroMotor(f"FilmCraft recusou um comando: {falhos[0].get('error') or falhos[0]}")
            return {"comandos": len(linhas), "resultados": saida}
        if op.op == "exportar":
            rel_proj = self._projeto_rel(projeto, op)
            saida_rel = str(resolver_caminho(projeto, str(p.get("saida") or "final.mp4")).relative_to(Path(projeto).resolve()))
            args = ["--project", rel_proj, "export", saida_rel]
            if p.get("preset"):
                args += ["--preset", str(p["preset"])]
            proc = self._rodar(Path(projeto), args, tempo=3600)
            arquivo = resolver_caminho(projeto, saida_rel)
            if not arquivo.exists():
                raise ErroMotor("o FilmCraft disse que exportou, mas o arquivo não está na pasta do projeto")
            return {"arquivo": saida_rel, "bytes": arquivo.stat().st_size, **self._json(proc)}
        raise ErroMotor(f"operação desconhecida do FilmCraft: {op.op}")

    def renderizar(self, projeto: Path, perfil: str = "padrao", **kwargs) -> Path:
        projeto = Path(projeto)
        presets = {"padrao": None, "youtube": "YouTube 1080p Full HD"}
        preset = kwargs.get("preset") or presets.get(perfil)
        saida = kwargs.get("saida") or "final.mp4"
        res = self.executar(projeto, [{"op": "exportar", "saida": saida, **({"preset": preset} if preset else {})}])
        if not res or not res[0].get("ok"):
            raise ErroMotor((res[0].get("erro") if res else "falha ao exportar") or "falha ao exportar no FilmCraft")
        return resolver_caminho(projeto, saida)

    def previa(self, projeto: Path, t: float = 0.0, **kwargs) -> Path:
        from lampworks.motores.ffmpeg import MotorFfmpeg

        projeto = Path(projeto)
        video = resolver_caminho(projeto, kwargs.get("video") or "final.mp4")
        if not video.exists():
            raise ErroMotor("o FilmCraft ainda não exportou o vídeo; rode renderizar/exportar antes da prévia")
        return MotorFfmpeg().previa(projeto, t, origem=str(video.relative_to(projeto)), nome=kwargs.get("nome") or "previa.jpg")
