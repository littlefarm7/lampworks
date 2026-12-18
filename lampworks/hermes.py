"""Integração com o Hermes Agent (Nous Research).

`lampworks hermes instalar`:
1. registra o servidor MCP em ~/.hermes/config.yaml (chave mcp_servers.lampworks),
   preservando os comentários e guardando um backup do arquivo;
2. copia as skills do LampWorks para ~/.hermes/skills/lampworks/.
Com --perfil NOME, faz isso em ~/.hermes/profiles/NOME/ (um perfil por canal).
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from lampworks.config import pasta_dados

SKILLS = ("cacar-ideias", "produzir-video", "agendar-fila", "relatorio-diario", "criar-molde",
          # agentes especializados do estúdio (3.1)
          "roteirista", "aprender-estilo", "storyboard", "animacao-2d", "artista-3d", "motion-graphics",
          "diretor-de-audio", "editor-de-video", "controle-de-qualidade",
          # inteligência audiovisual universal (4.0)
          "engenharia-reversa", "pesquisa-de-producao", "aquisicao-de-recursos", "desenvolvedor-de-capacidades",
          "analista-de-nicho", "inteligencia-de-tendencias",
          # motor HyperFrames local, sem login
          "hyperframes-local",
          # receitas, estilo próprio, recorte e rotoscopia (4.2)
          "estilo-proprio",
          # 5.0: skills profissionais de produção (embutidas, com licença)
          "hyperframes-pro", "motion-design", "reverse-engineer-video",
          # 5.1: GSAP oficial (GreenSock, MIT) e pacote de motion graphics (charlie947, MIT)
          "gsap-core", "gsap-frameworks", "gsap-performance", "gsap-plugins", "gsap-react", "gsap-scrolltrigger", "gsap-timeline", "gsap-utils",
          "mg-animated-chart", "mg-apple-launch-film", "mg-brand-intake", "mg-launch-video", "mg-loop-cover", "mg-milestone-reveal", "mg-model-showdown", "mg-motion-brief-writer", "mg-motion-effects", "mg-motion-prompt-writer", "mg-newsletter-promo", "mg-reel-export", "mg-reference-to-motion", "mg-title-sequence-3d", "mg-vox-explainer",
          # 6.0: motores reais, direção visual, ativos 3D e QA visual por cena
          "lampworks-direcao-visual", "lampworks-blender", "lampworks-effectcraft", "lampworks-filmcraft",
          "lampworks-ativos", "lampworks-qa-visual")


class ErroHermes(Exception):
    pass


def home_hermes(perfil: str | None = None) -> Path:
    if os.environ.get("HERMES_HOME"):
        base = Path(os.environ["HERMES_HOME"])
    elif sys.platform.startswith("win"):
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "hermes"
    else:
        base = Path.home() / ".hermes"
    if perfil:
        if not perfil.replace("-", "").replace("_", "").isalnum():
            raise ErroHermes("Nome de perfil inválido (use letras, números, - e _).")
        return base / "profiles" / perfil
    return base


def pasta_skills() -> Path:
    """skills/ na raiz do código (desenvolvimento) ou dentro do pacote instalado."""
    for candidato in (Path(__file__).resolve().parent.parent / "skills", Path(__file__).resolve().parent / "_skills"):
        if (candidato / SKILLS[0] / "SKILL.md").exists():
            return candidato
    raise ErroHermes("Não achei a pasta de skills do LampWorks. Reinstale o LampWorks.")


def comando_mcp() -> tuple[str, list[str]]:
    if getattr(sys, "frozen", False):  # app empacotado
        if os.environ.get("APPIMAGE"):
            return os.environ["APPIMAGE"], ["mcp"]
        cli = Path(sys.executable).parent / ("lampworks-cli.exe" if sys.platform.startswith("win") else "lampworks-cli")
        return str(cli), ["mcp"]
    exe = shutil.which("lampworks")
    if exe:
        return exe, ["mcp"]
    return sys.executable, ["-m", "lampworks.cli", "mcp"]


def instalar(perfil: str | None = None, copiar_skills: bool = True) -> dict:
    from ruamel.yaml import YAML

    home = home_hermes(perfil)
    if not home.exists():
        if perfil:
            raise ErroHermes(f"O perfil '{perfil}' não existe. Crie com: hermes profile create {perfil}")
        raise ErroHermes(f"Hermes não encontrado em {home}. Instale o Hermes Agent primeiro.")
    config = home / "config.yaml"
    yaml = YAML()
    yaml.preserve_quotes = True
    dados = {}
    if config.exists():
        shutil.copyfile(config, config.with_name("config.yaml.bak-lampworks"))
        dados = yaml.load(config.read_text(encoding="utf-8")) or {}
    comando, args = comando_mcp()
    servidores = dados.get("mcp_servers") or {}
    servidores["lampworks"] = {
        "command": comando, "args": args,
        "env": {"LAMPWORKS_DADOS": str(pasta_dados())},  # o mesmo banco do app
        "timeout": 600,  # produzir e enviar podem demorar
    }
    dados["mcp_servers"] = servidores
    with config.open("w", encoding="utf-8") as f:
        yaml.dump(dados, f)
    copiadas = []
    if copiar_skills:
        origem = pasta_skills()
        destino = home / "skills" / "lampworks"
        for nome in SKILLS:
            alvo = destino / nome
            if alvo.exists():
                shutil.rmtree(alvo)
            shutil.copytree(origem / nome, alvo)
            copiadas.append(nome)
    return {"config": str(config), "comando": " ".join([comando, *args[:-1]]).strip() or comando,
            "skills": copiadas, "pasta_skills": str(home / "skills" / "lampworks"), "perfil": perfil}


def instalado(perfil: str | None = None) -> bool:
    """O servidor MCP do LampWorks já está registrado no Hermes?"""
    config = home_hermes(perfil) / "config.yaml"
    try:
        from ruamel.yaml import YAML

        dados = YAML(typ="safe").load(config.read_text(encoding="utf-8")) or {}
        return "lampworks" in (dados.get("mcp_servers") or {})
    except Exception:
        return False
