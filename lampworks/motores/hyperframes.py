"""Motor HyperFrames: legendas, tipografia e motion graphics em HTML + GSAP, 100% local.

Na 6.0 o HyperFrames vira um motor entre outros (o mesmo que monta os vídeos da 5.x). O adaptador
cria o projeto dentro da pasta do motor (`motor/hf/`), valida que o HTML não busca nada na
internet (`checar_html`), copia mídia só de dentro do projeto e renderiza pelo compositor local.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from lampworks.motores.base import ErroMotor, Motor, Operacao, resolver_caminho

ARQUIVO_OK = re.compile(r"^(index\.html|compositions/[a-z0-9_-]+\.html|assets/[a-z0-9_./-]+)$")
MIDIA_OK = (".wav", ".mp3", ".m4a", ".png", ".jpg", ".jpeg", ".webp", ".svg", ".mp4", ".webm", ".ttf", ".otf",
            ".woff2")
NOME_OK = re.compile(r"^[a-z0-9_.-]{1,80}$")


class MotorHyperFrames(Motor):
    nome = "hyperframes"
    titulo = "HyperFrames"
    descricao = "Legendas e tipografia em HTML animado + GSAP, render local no Chrome sem tela (sem conta)."
    licenca = "Apache-2.0 / licença gratuita GSAP"
    site = "https://github.com/HeyGen-Oss/hyperframes"
    OPERACOES = {
        "escrever_arquivo": "escreve index.html, compositions/<nome>.html ou assets/... (recusa busca na internet)",
        "copiar_midia": "copia uma mídia de dentro do projeto para assets/ do HyperFrames",
        "verificar": "roda o `hyperframes check` (layout, contraste, trechos parados)",
        "renderizar": "renderiza o projeto em MP4 local",
    }
    CAPACIDADES = ["html_animado", "tipografia", "legendas", "motion_graphics", "gsap", "local_sem_conta"]

    def detectar(self) -> dict:
        from lampworks import hyperframes

        estado = super().detectar()
        try:
            st = hyperframes.status()
        except Exception as e:
            st = {"pronto": False, "faltando": [f"HyperFrames indisponível ({type(e).__name__})"]}
        estado.update({
            "instalado": bool(st.get("pronto")),
            "cli": st.get("chrome"),
            "versao": hyperframes.VERSAO_HYPERFRAMES if st.get("hyperframes") else None,
            "mcp": False,
            "faltando": st.get("faltando", []),
            "motivo": "" if st.get("pronto") else "; ".join(st.get("faltando", []))[:300],
            "node": st.get("node"), "chrome": st.get("chrome"),
            "modo": st.get("modo", "local"),
        })
        return estado

    def binario(self) -> str | None:
        from lampworks import hyperframes

        try:
            st = hyperframes.status()
        except Exception:
            return None
        return str(hyperframes._cli()) if st.get("pronto") else None

    def pasta_hf(self, projeto: Path) -> Path:
        return self.pasta_motor(Path(projeto)) / "hf"

    def criar_projeto(self, projeto: Path, **kwargs) -> dict:
        from lampworks import hyperframes

        projeto = Path(projeto)
        base = self.pasta_motor(projeto)
        hf = self.pasta_hf(projeto)
        hf.mkdir(parents=True, exist_ok=True)
        (hf / "compositions").mkdir(exist_ok=True)
        try:
            hyperframes._copiar_vendor(hf)
            fontes = hyperframes._copiar_fontes(hf)
        except Exception:
            fontes = []
        largura = int(kwargs.get("largura", 1920))
        altura = int(kwargs.get("altura", 1080))
        (hf / "hyperframes.json").write_text(json.dumps({"name": "lampworks-cena", "width": largura, "height": altura},
                                                        indent=1), encoding="utf-8")
        info = {"motor": self.nome, "pasta": str(base), "hf": str(hf), "largura": largura, "altura": altura,
                "fontes_locais": fontes}
        (base / "motor.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
        return info

    def _executar_uma(self, projeto: Path, op: Operacao) -> dict:
        from lampworks import hyperframes

        projeto = Path(projeto)
        p = op.params
        hf = self.pasta_hf(projeto)
        if op.op == "escrever_arquivo":
            caminho = str(p.get("arquivo") or "").strip()
            if not ARQUIVO_OK.match(caminho) or ".." in caminho:
                raise ErroMotor("caminho permitido no HyperFrames: index.html, compositions/<nome>.html ou assets/...")
            conteudo = str(p.get("conteudo") or "")
            if caminho.endswith((".html", ".css", ".js", ".svg", ".json")):
                try:
                    conteudo = hyperframes.checar_html(conteudo)
                except hyperframes.ErroHyperFrames as e:
                    raise ErroMotor(str(e)) from e
            alvo = resolver_caminho(hf, caminho)
            alvo.parent.mkdir(parents=True, exist_ok=True)
            alvo.write_text(conteudo, encoding="utf-8")
            return {"arquivo": caminho, "bytes": len(conteudo.encode())}
        if op.op == "copiar_midia":
            origem = resolver_caminho(projeto, str(p.get("origem") or ""))
            nome = str(p.get("nome") or origem.name)
            if not origem.is_file():
                raise ErroMotor(f"mídia não encontrada: {p.get('origem')}")
            if not NOME_OK.match(nome) or origem.suffix.lower() not in MIDIA_OK:
                raise ErroMotor("nome ou tipo de mídia não aceito")
            destino = resolver_caminho(hf, f"assets/{nome}")
            destino.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(origem, destino)
            return {"arquivo": f"assets/{nome}"}
        if op.op == "verificar":
            from lampworks.producao import hf_compositor

            if not (hf / "index.html").exists():
                raise ErroMotor("o projeto HyperFrames ainda não tem index.html")
            res = hf_compositor.verificar(hf)
            return {"ok": bool(res.get("ok")), "resultado": res.get("resultado"), "saida": res.get("saida", "")[-500:]}
        if op.op == "renderizar":
            self.exigir_instalado()
            from lampworks.producao import hf_compositor

            if not (hf / "index.html").exists():
                raise ErroMotor("o projeto HyperFrames ainda não tem index.html")
            saida = resolver_caminho(projeto, str(p.get("saida") or "render.mp4"))
            fps = int(p.get("fps", 30))
            qualidade = str(p.get("qualidade") or "standard")
            try:
                hf_compositor.renderizar(hf, saida, fps, qualidade)
            except Exception as e:
                raise ErroMotor(str(e)) from e
            return {"arquivo": str(saida.relative_to(projeto.resolve())), "fps": fps, "qualidade": qualidade}
        raise ErroMotor(f"operação desconhecida do HyperFrames: {op.op}")

    def renderizar(self, projeto: Path, perfil: str = "padrao", **kwargs) -> Path:
        projeto = Path(projeto)
        saida = str(kwargs.get("saida") or "render.mp4")
        res = self.executar(projeto, [{"op": "renderizar", "saida": saida, "fps": kwargs.get("fps", 30),
                                       "qualidade": kwargs.get("qualidade", "standard")}])
        if not res or not res[0].get("ok"):
            raise ErroMotor((res[0].get("erro") if res else "") or "falha no render do HyperFrames")
        return resolver_caminho(projeto, saida)

    def previa(self, projeto: Path, t: float = 0.0, **kwargs) -> Path:
        from lampworks.motores.ffmpeg import MotorFfmpeg

        projeto = Path(projeto)
        video = resolver_caminho(projeto, kwargs.get("video") or "render.mp4")
        if not video.exists():
            raise ErroMotor("renda o projeto HyperFrames antes de pedir a prévia")
        return MotorFfmpeg().previa(projeto, t, origem=str(video.relative_to(projeto)), nome=kwargs.get("nome") or "previa.jpg")
