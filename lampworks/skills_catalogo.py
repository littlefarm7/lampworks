"""Skills de produção: as que vêm dentro do app e as do catálogo (baixadas por projeto, versão fixa).

- Embutidas: já estão em skills/ e vão para o Hermes quando ele é ligado (hermes instalar) e a cada produção.
- Baixáveis: listadas em skills/catalogo.json com repositório, commit fixo, licença e o SHA-256 de cada arquivo.
  `preparar(tipo, com_referencia)` baixa só as que o projeto pede, confere cada arquivo pelo SHA-256 (o conteúdo
  é exatamente o que foi revisado) e instala no Hermes. Nenhuma pede conta, chave ou pagamento.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from lampworks.config import pasta_dados

EMBUTIDAS = {
    "hyperframes-pro": {"origem": "LampWorks + referências oficiais do HyperFrames (HeyGen)", "licenca": "Apache-2.0",
                        "para_que": "motion design profissional no HyperFrames local: curvas, cortes, títulos, legendas, "
                                    "som e revisão de filme (números medidos em filmes profissionais)"},
    "motion-design": {"origem": "LottieFiles/motion-design-skill", "licenca": "MIT",
                      "para_que": "princípios de animação (tempo, curvas, coreografia, princípios da Disney)"},
    "reverse-engineer-video": {"origem": "LampWorks, método do REV (Bajanpunkw) e do simcraft", "licenca": "MIT",
                               "para_que": "estrutura de edição medida na referência; copia a linguagem, nunca o "
                                           "conteúdo; crítico cego"},
    **{g: {"origem": "greensock/gsap-skills (oficial do GSAP)", "licenca": "MIT",
           "para_que": "GSAP certo (o motor de animação do HyperFrames): " + g.removeprefix("gsap-")}
       for g in ['gsap-core', 'gsap-frameworks', 'gsap-performance', 'gsap-plugins', 'gsap-react', 'gsap-scrolltrigger', 'gsap-timeline', 'gsap-utils']},
    **{m: {"origem": "charlie947/motion-graphics-skills", "licenca": "MIT",
           "para_que": "motion graphics de lançamento: " + m.removeprefix("mg-")} for m in ['mg-animated-chart', 'mg-apple-launch-film', 'mg-brand-intake', 'mg-launch-video', 'mg-loop-cover', 'mg-milestone-reveal', 'mg-model-showdown', 'mg-motion-brief-writer', 'mg-motion-effects', 'mg-motion-prompt-writer', 'mg-newsletter-promo', 'mg-reel-export', 'mg-reference-to-motion', 'mg-title-sequence-3d', 'mg-vox-explainer']},
    "editor-de-video": {"origem": "LampWorks", "licenca": "do LampWorks",
                        "para_que": "editor-chefe: roteiro de edição completo de todo vídeo"},
    "controle-de-qualidade": {"origem": "LampWorks", "licenca": "do LampWorks",
                              "para_que": "diretor de qualidade: olha o vídeo pronto e reprova o que não está no nível"},
    "roteirista": {"origem": "LampWorks", "licenca": "do LampWorks", "para_que": "roteiro original com estrutura"},
    "produzir-video": {"origem": "LampWorks", "licenca": "do LampWorks", "para_que": "fluxo completo da produção"},
    "lampworks-direcao-visual": {"origem": "LampWorks", "licenca": "do LampWorks",
                                 "para_que": "ficha de direção visual por cena: linguagem, motor, plano B (6.0)"},
    "lampworks-blender": {"origem": "LampWorks", "licenca": "do LampWorks",
                          "para_que": "reconstrução 3D no Blender por cena_3d declarativa (6.0)"},
    "lampworks-effectcraft": {"origem": "LampWorks", "licenca": "do LampWorks",
                              "para_que": "composição, VFX e motion graphics no EffectCraft por operações (6.0)"},
    "lampworks-filmcraft": {"origem": "LampWorks", "licenca": "do LampWorks",
                            "para_que": "montagem e export final no FilmCraft, com reserva em FFmpeg (6.0)"},
    "lampworks-ativos": {"origem": "LampWorks", "licenca": "do LampWorks",
                         "para_que": "ativos 3D (Poly Haven/NASA) e arquivo real com licença e crédito (6.0)"},
    "lampworks-qa-visual": {"origem": "LampWorks", "licenca": "do LampWorks",
                            "para_que": "QA visual por cena na folha de quadros; reprovada → reconstruir (6.0)"},
}
SEMPRE = ("hyperframes-pro", "motion-design", "editor-de-video", "controle-de-qualidade", "roteirista",
          "produzir-video", "gsap-core", "gsap-timeline", "gsap-performance", "mg-motion-effects",
          "mg-reference-to-motion", "mg-motion-brief-writer",
          "lampworks-direcao-visual", "lampworks-blender", "lampworks-effectcraft", "lampworks-filmcraft",
          "lampworks-ativos", "lampworks-qa-visual")
TIPOS = {"short": ["motion"], "longo": ["motion"], "explicativo": ["explicativo", "motion"], "dados": ["dados"],
         "personagem": ["motion"], "voz_propria": ["voz_propria"], "falado": ["falado"], "3d": ["3d"],
         "efeitos": ["efeitos"], "motion": ["motion"]}


def _catalogo() -> dict:
    from lampworks import hermes

    arq = hermes.pasta_skills() / "catalogo.json"
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {"baixaveis": []}


def pasta_baixadas() -> Path:
    p = pasta_dados() / "skills_baixadas"
    p.mkdir(parents=True, exist_ok=True)
    return p


def listar() -> dict:
    cat = _catalogo()
    baixadas = {p.name for p in pasta_baixadas().iterdir() if (p / ".completa").exists()}
    return {
        "embutidas": [{"nome": k, **v} for k, v in EMBUTIDAS.items()],
        "catalogo": [{"nome": b["nome"], "origem": f"github.com/{b['repo']} @ {b['commit'][:10]}",
                      "licenca": b["licenca"], "para_que": b["para_que"], "tipos": b["tipos"],
                      "arquivos": len(b["arquivos"]), "baixada": b["nome"] in baixadas} for b in cat["baixaveis"]],
        "regra": "Baixadas só do commit fixo, conferidas arquivo por arquivo (SHA-256). Nada pede conta ou pagamento.",
    }


def baixar(nome: str) -> dict:
    """Baixa uma skill do catálogo (commit fixo) e confere cada arquivo pelo SHA-256."""
    import httpx

    item = next((b for b in _catalogo()["baixaveis"] if b["nome"] == nome), None)
    if item is None:
        raise ValueError(f"Skill '{nome}' não está no catálogo.")
    destino = pasta_baixadas() / nome
    if (destino / ".completa").exists():
        return {"nome": nome, "pasta": str(destino), "ja_estava": True}
    temp = destino.with_name(nome + ".baixando")
    shutil.rmtree(temp, ignore_errors=True)
    temp.mkdir(parents=True)
    with httpx.Client(timeout=20, follow_redirects=True, headers={"User-Agent": "LampWorks"}) as cli:
        for a in item["arquivos"]:
            url = f"https://raw.githubusercontent.com/{item['repo']}/{item['commit']}/{a['caminho']}"
            r = cli.get(url)
            r.raise_for_status()
            if hashlib.sha256(r.content).hexdigest() != a["sha256"]:
                shutil.rmtree(temp, ignore_errors=True)
                raise ValueError(f"Arquivo {a['caminho']} veio diferente do revisado: download recusado.")
            alvo = temp / a["destino"]
            alvo.parent.mkdir(parents=True, exist_ok=True)
            alvo.write_bytes(r.content)
    (temp / "ORIGEM.md").write_text(f"Origem: https://github.com/{item['repo']} (commit {item['commit']})\n"
                                    f"Licença: {item['licenca']}\nPara quê: {item['para_que']}\n", encoding="utf-8")
    (temp / ".completa").write_text("ok", encoding="utf-8")
    shutil.rmtree(destino, ignore_errors=True)
    temp.rename(destino)
    return {"nome": nome, "pasta": str(destino), "arquivos": len(item["arquivos"]), "licenca": item["licenca"]}


def _instalar_no_hermes(origem: Path, nome: str) -> str | None:
    from lampworks import hermes

    home = hermes.home_hermes()
    if not home.exists():
        return None
    alvo = home / "skills" / "lampworks" / nome
    if alvo.exists():
        shutil.rmtree(alvo)
    shutil.copytree(origem, alvo, ignore=shutil.ignore_patterns(".completa"))
    return str(alvo)


def preparar(tipo_projeto: str = "short", com_referencia: bool = False, baixar_faltantes: bool = True) -> dict:
    """Deixa prontas as skills do projeto: embutidas sempre; do catálogo, as que o tipo pede."""
    from lampworks import hermes

    tags = set(TIPOS.get(tipo_projeto, ["motion"]))
    if com_referencia:
        tags.add("referencia")
    embutidas = list(SEMPRE) + (["reverse-engineer-video"] if com_referencia else [])
    extras = {"explicativo": ["mg-vox-explainer", "mg-animated-chart"], "dados": ["mg-animated-chart",
              "mg-milestone-reveal"], "motion": ["mg-launch-video", "mg-title-sequence-3d"]}
    for tag in tags:
        embutidas += [x for x in extras.get(tag, []) if x not in embutidas]
    instaladas, baixadas, falhas = [], [], []
    for nome in embutidas:
        destino = _instalar_no_hermes(hermes.pasta_skills() / nome, nome)
        instaladas.append({"nome": nome, "no_hermes": destino, "pasta": str(hermes.pasta_skills() / nome)})
    for b in _catalogo()["baixaveis"]:
        if not tags & set(b["tipos"]):
            continue
        if not baixar_faltantes:
            baixadas.append({"nome": b["nome"], "pulada": True})
            continue
        try:
            r = baixar(b["nome"])
            r["no_hermes"] = _instalar_no_hermes(Path(r["pasta"]), b["nome"])
            baixadas.append(r)
        except Exception as e:  # sem internet ou arquivo mudado: o projeto segue com as embutidas
            falhas.append({"nome": b["nome"], "erro": str(e)[:200]})
    return {"tipo": tipo_projeto, "embutidas": instaladas, "do_catalogo": baixadas, "falhas": falhas,
            "leia_primeiro": ["lampworks-direcao-visual", "lampworks-qa-visual", "hyperframes-pro",
                              "editor-de-video", "controle-de-qualidade"]
            + (["reverse-engineer-video"] if com_referencia else [])}
