"""Skills aprendidas, aquisição de recursos e propostas de Molde (4.0).

- Skill aprendida: um SKILL.md (formato do Hermes) gerado a partir do que o agente estudou, ligado a
  capacidades. Só vira "testada" quando o teste real passa (capacidades renderizam e a cena de exemplo monta).
- Recurso: asset baixado (imagem, modelo 3D, textura, fonte, som, música) com origem, autor, licença,
  atribuição e hash. Licença desconhecida ou que proíbe uso comercial/derivados é recusada ou marcada.
- Ferramenta: pacote Python instalado numa pasta isolada do app, com licença lida do PyPI, só com aprovação.
- Proposta de Molde: mudança sugerida num Molde aprovado; nada muda até a pessoa aprovar.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import httpx
from pydantic import BaseModel, Field
from sqlmodel import select

from lampworks import capacidades, conhecimento
from lampworks.config import pasta_dados
from lampworks.db import PropostaMolde, Recurso, agora, sessao

NOME = re.compile(r"^[a-z][a-z0-9-]{2,50}$")


# ---------- skills ----------

class Skill(BaseModel):
    nome: str = Field(description="kebab-case, ex.: animacao-terminal-ascii")
    objetivo: str = Field(min_length=10, max_length=400)
    descricao: str = Field(min_length=10, max_length=600)
    ferramentas: list[str] = Field(default_factory=list, description="ferramentas MCP/motores usados")
    dependencias: list[str] = Field(default_factory=list)
    capacidades: list[str] = Field(default_factory=list, description="slugs das capacidades que a skill usa")
    instrucoes: str = Field(min_length=40, max_length=12_000, description="procedimento passo a passo (markdown)")
    parametros: str = Field("", max_length=4000)
    exemplos: list[dict] = Field(default_factory=list, description="cenas de exemplo (formato de cena do roteiro)")
    limitacoes: str = Field("", max_length=2000)
    tags: list[str] = Field(default_factory=list)


def pasta_skills_aprendidas() -> Path:
    p = pasta_dados() / "skills"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _md(sk: Skill, versao: int, status: str) -> str:
    tags = ", ".join(["lampworks", "aprendida", *sk.tags])
    ex = "\n".join(f"```json\n{json.dumps(e, ensure_ascii=False, indent=1)[:3000]}\n```" for e in sk.exemplos[:2])
    return (f"---\nname: {sk.nome}\ndescription: {sk.descricao}\nversion: 4.0.{versao}\nmetadata:\n  hermes:\n"
            f"    tags: [{tags}]\n    category: lampworks\n---\n\n# {sk.nome}\n\n**Objetivo:** {sk.objetivo}\n\n"
            f"**Status:** {status} (versão {versao})\n\n"
            f"**Ferramentas:** {', '.join(sk.ferramentas) or '—'}\n\n**Capacidades:** {', '.join(sk.capacidades) or '—'}\n\n"
            f"**Dependências:** {', '.join(sk.dependencias) or 'nenhuma além do LampWorks'}\n\n"
            f"## Procedimento\n{sk.instrucoes}\n\n## Parâmetros\n{sk.parametros or '—'}\n\n## Exemplos\n{ex or '—'}\n\n"
            f"## Limitações\n{sk.limitacoes or '—'}\n\n## Teste\nUse `testar_skill` (LampWorks) antes de confiar nesta skill.\n")


def criar_skill(dados: dict, origem: str = "") -> dict:
    sk = Skill.model_validate(dados)
    if not NOME.match(sk.nome):
        raise ValueError("nome inválido: use letras minúsculas, números e hífen (ex.: animacao-terminal-ascii).")
    faltam = [c for c in sk.capacidades if capacidades.obter(c) is None]
    if faltam:
        raise ValueError(f"Capacidades que não existem: {', '.join(faltam)}. Crie com propor_capacidade antes.")
    try:
        versao = _skill(sk.nome)["versao"] + 1
    except ValueError:
        versao = 1
    pasta = pasta_skills_aprendidas() / sk.nome
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "SKILL.md").write_text(_md(sk, versao, "rascunho"), encoding="utf-8")
    reg = conhecimento.registrar({"tipo": "skill", "titulo": sk.nome, "conteudo": sk.descricao + "\n" + sk.instrucoes,
                                  "dados": {**sk.model_dump(), "status": "rascunho", "caminho": str(pasta / "SKILL.md"),
                                            "testes": [], "usos": 0},
                                  "natureza": "hipotese", "tags": sk.tags, "origem": origem})
    return {"nome": sk.nome, "status": "rascunho", "versao": reg["versao"], "arquivo": str(pasta / "SKILL.md"),
            "depois": "Rode testar_skill: só uma skill testada é instalada no Hermes como confiável."}


def _skill(nome: str) -> dict:
    from lampworks.db import Conhecimento

    with sessao() as s:
        c = s.exec(select(Conhecimento).where(Conhecimento.tipo == "skill", Conhecimento.titulo == nome)).first()
    if c is None:
        raise ValueError("Skill não encontrada.")
    return conhecimento.obter(c.id)


def testar_skill(nome: str) -> dict:
    """Teste real: cada capacidade plugin renderiza uma demo; cada nativa precisa estar validada; o exemplo
    (se houver) passa pela validação do roteiro e monta um quadro de storyboard."""
    item = _skill(nome)
    d = item["dados"]
    resultados, ok = [], True
    for slug in d.get("capacidades", []):
        c = capacidades.obter(slug)
        if c is None:
            resultados.append({"capacidade": slug, "ok": False, "detalhe": "não existe"})
            ok = False
            continue
        if c.tipo == "plugin":
            try:
                t = capacidades.testar(slug)
                resultados.append({"capacidade": slug, "ok": t["ok"], "demo": t.get("demo"), "erro": t.get("erro")})
                ok = ok and t["ok"]
            except (PermissionError, ValueError) as e:
                resultados.append({"capacidade": slug, "ok": False, "detalhe": str(e)})
                ok = False
        else:
            resultados.append({"capacidade": slug, "ok": c.status == "validada", "detalhe": f"nativa {c.status}"})
    if d.get("exemplos"):
        from lampworks.producao import motor2d, roteiro

        try:
            cena = roteiro.CenaRoteiro.model_validate(d["exemplos"][0])
            if cena.arte and cena.arte.camadas:
                prontas = motor2d.preparar(cena.arte.camadas, 480, 270)
                try:
                    img = motor2d.compor_quadro(prontas, 1.0, 3.0, cena.arte.camera, 480, 270, None, cena.arte.planos)
                finally:
                    for p in prontas:
                        p.fechar()
                arq = Path(d["caminho"]).parent / "exemplo.jpg"
                img.save(arq, quality=88)
                resultados.append({"exemplo": True, "ok": True, "quadro": str(arq)})
        except Exception as e:  # exemplo quebrado reprova a skill
            resultados.append({"exemplo": True, "ok": False, "detalhe": f"{type(e).__name__}: {e}"[:400]})
            ok = False
    status = "testada" if ok and resultados else "reprovada"
    testes = d.get("testes", []) + [{"quando": agora().isoformat(), "ok": ok, "resultados": resultados}]
    sk = Skill.model_validate({k: v for k, v in d.items() if k in Skill.model_fields})
    Path(d["caminho"]).write_text(_md(sk, item["versao"], status), encoding="utf-8")
    conhecimento.registrar({"tipo": "skill", "titulo": nome, "conteudo": item["conteudo"],
                            "dados": {**d, "status": status, "testes": testes[-10:]},
                            "natureza": "medido" if ok else "hipotese", "tags": item["tags"], "origem": item["origem"]})
    instalada = instalar_no_hermes(nome) if ok else None
    return {"nome": nome, "status": status, "resultados": resultados, "instalada_no_hermes": instalada}


def instalar_no_hermes(nome: str) -> str | None:
    from lampworks import hermes

    try:
        home = hermes.home_hermes()
    except hermes.ErroHermes:
        return None
    if not home.exists():
        return None
    destino = home / "skills" / "lampworks" / nome
    if destino.exists():
        shutil.rmtree(destino)
    shutil.copytree(pasta_skills_aprendidas() / nome, destino)
    return str(destino)


def contar_uso_skill(nome: str) -> None:
    try:
        item = _skill(nome)
    except ValueError:
        return
    d = item["dados"]
    d["usos"] = int(d.get("usos", 0)) + 1
    conhecimento.registrar({"tipo": "skill", "titulo": nome, "conteudo": item["conteudo"], "dados": d,
                            "natureza": item["natureza"], "tags": item["tags"], "origem": item["origem"]})


def registrar_usos(rot) -> list[str]:
    """Conta uso das skills testadas cujas capacidades aprendidas (plugins) aparecem no roteiro."""
    usadas = {cam.dados.get("capacidade") for c in rot.cenas if c.arte for cam in c.arte.camadas
              if cam.tipo == "capacidade"}
    if not usadas:
        return []
    contadas = []
    for sk in listar_skills():
        if sk["status"] == "testada" and usadas & set(sk["capacidades"]):
            contar_uso_skill(sk["nome"])
            contadas.append(sk["nome"])
    return contadas


def listar_skills() -> list[dict]:
    saida = []
    for i in conhecimento.buscar("", tipo="skill", limite=200):
        d = conhecimento.obter(i["id"])["dados"]
        saida.append({"nome": i["titulo"], "status": d.get("status"), "versao": i["versao"],
                      "capacidades": d.get("capacidades", []), "usos": d.get("usos", 0), "arquivo": d.get("caminho")})
    return saida


# ---------- recursos (assets) ----------

LICENCAS_OK = {"cc0": "CC0 (domínio público)", "public domain": "Domínio público", "pd": "Domínio público",
               "cc-by": "CC BY", "cc by": "CC BY", "cc-by-sa": "CC BY-SA", "cc by-sa": "CC BY-SA",
               "ofl": "SIL Open Font License", "mit": "MIT", "apache": "Apache 2.0", "bsd": "BSD",
               "pixabay": "Licença Pixabay", "pexels": "Licença Pexels", "unsplash": "Licença Unsplash"}
EXTENSOES = {".png", ".jpg", ".jpeg", ".webp", ".svg", ".glb", ".gltf", ".obj", ".fbx", ".stl", ".blend", ".hdr",
             ".exr", ".ttf", ".otf", ".wav", ".mp3", ".ogg", ".flac", ".mp4", ".webm", ".zip"}
LIMITE_BYTES = 300 * 1024 * 1024


class PedidoRecurso(BaseModel):
    nome: str = Field(min_length=2, max_length=120)
    url: str = Field(min_length=8, max_length=800, description="link direto do arquivo")
    pagina: str = Field(min_length=8, max_length=800, description="página que mostra a licença")
    autor: str = Field("", max_length=200)
    licenca: str = Field(min_length=2, max_length=120)
    atribuicao: str = Field("", max_length=600, description="texto de crédito exigido pela licença")
    tipo: str = Field("asset", pattern="^(imagem|modelo_3d|textura|fonte|som|musica|video|asset)$")


def _classificar_licenca(lic: str) -> tuple[str | None, str]:
    l = lic.lower()
    palavras = re.findall(r"[a-z]+", l)
    if (any(p in ("nc", "nd", "noncommercial", "editorial") for p in palavras)
            or any(f in l for f in ("non-commercial", "non commercial", "no derivatives", "noderivatives"))):
        return None, "licença com restrição (não comercial, sem derivados ou editorial): não serve para canal monetizado"
    for k, nome in sorted(LICENCAS_OK.items(), key=lambda kv: -len(kv[0])):
        if k in l:
            exige = "exige crédito" if ("by" in palavras and "cc" in palavras) else ""
            return nome, exige
    return None, "licença desconhecida: confirme a licença antes de usar"


def agente_http() -> str:
    """User-Agent dos downloads. Alguns acervos (ex.: Wikimedia Commons) exigem um contato: a pessoa pode pôr
    o e-mail ou site dela em LAMPWORKS_CONTATO (arquivo .env). Sem isso, vai só o nome do app."""
    from lampworks import __version__
    from lampworks.config import ler_chave

    contato = (ler_chave("LAMPWORKS_CONTATO") or "").strip()
    return f"LampWorks/{__version__} (estudio de video local{'; ' + contato if contato else ''})"


def adquirir_recurso(dados: dict, estudo_id: int | None = None) -> dict:
    p = PedidoRecurso.model_validate(dados)
    if not p.url.startswith("https://"):
        raise ValueError("Use um link https.")
    nome_lic, nota = _classificar_licenca(p.licenca)
    if nome_lic is None:
        with sessao() as s:
            r = Recurso(nome=p.nome, url_origem=p.url, pagina_origem=p.pagina, autor=p.autor, licenca=p.licenca,
                        atribuicao=p.atribuicao, restricoes=nota, status="recusado")
            s.add(r)
            s.commit()
            s.refresh(r)
        return {"id": r.id, "status": "recusado", "motivo": nota}
    if "crédito" in nota and not p.atribuicao:
        raise ValueError("Essa licença exige crédito: preencha 'atribuicao' com o texto de crédito.")
    ext = Path(p.url.split("?")[0]).suffix.lower()
    if ext not in EXTENSOES:
        raise ValueError(f"Tipo de arquivo não aceito ({ext or 'sem extensão'}).")
    pasta = pasta_dados() / "recursos" / p.tipo
    pasta.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    tmp = pasta / f".baixando{ext}"
    total = 0
    if "wikimedia.org" in p.url and ";" not in agente_http():
        raise ValueError("O Wikimedia Commons recusa downloads sem contato. Coloque seu e-mail ou site em "
                         "LAMPWORKS_CONTATO (tela Ajustes ou arquivo .env) e tente de novo.")
    with httpx.stream("GET", p.url, follow_redirects=True, timeout=120,
                      headers={"User-Agent": agente_http()}) as r:
        r.raise_for_status()
        with tmp.open("wb") as f:
            for parte in r.iter_bytes(1 << 16):
                total += len(parte)
                if total > LIMITE_BYTES:
                    tmp.unlink(missing_ok=True)
                    raise ValueError("Arquivo grande demais (mais de 300 MB).")
                h.update(parte)
                f.write(parte)
    digest = h.hexdigest()
    destino = pasta / f"{re.sub(r'[^a-z0-9]+', '-', p.nome.lower()).strip('-')}-{digest[:8]}{ext}"
    tmp.replace(destino)
    with sessao() as s:
        r = Recurso(tipo=p.tipo, nome=p.nome, arquivo=str(destino), url_origem=p.url, pagina_origem=p.pagina,
                    autor=p.autor, licenca=nome_lic, atribuicao=p.atribuicao, restricoes=nota, sha256=digest)
        s.add(r)
        s.commit()
        s.refresh(r)
    if estudo_id:
        from lampworks import estudos

        estudos.ligar(estudo_id, recursos=[r.id])
    return {"id": r.id, "status": "ok", "arquivo": str(destino), "licenca": nome_lic, "sha256": digest,
            "bytes": total, "atribuicao": p.atribuicao}


def listar_recursos() -> list[dict]:
    with sessao() as s:
        return [{"id": r.id, "tipo": r.tipo, "nome": r.nome, "arquivo": r.arquivo, "licenca": r.licenca,
                 "autor": r.autor, "atribuicao": r.atribuicao, "pagina": r.pagina_origem, "status": r.status,
                 "restricoes": r.restricoes, "versao": r.versao}
                for r in s.exec(select(Recurso).order_by(Recurso.id.desc()))]


def creditos(ids: list[int]) -> str:
    """Texto de créditos para a descrição do vídeo."""
    with sessao() as s:
        linhas = []
        for i in ids:
            r = s.get(Recurso, i)
            if r and r.status == "ok" and r.tipo != "ferramenta":
                linhas.append(r.atribuicao or f"{r.nome} — {r.autor or 'autor não informado'} ({r.licenca})")
        return "\n".join(linhas)


# ---------- ferramentas (pacotes Python em pasta isolada) ----------

def pesquisar_pacote(nome: str) -> dict:
    """Licença, versão, resumo e dependências direto do PyPI (para decidir antes de instalar)."""
    if not re.match(r"^[A-Za-z0-9._-]{1,80}$", nome):
        raise ValueError("Nome de pacote inválido.")
    r = httpx.get(f"https://pypi.org/pypi/{nome}/json", timeout=30)
    if r.status_code == 404:
        raise ValueError("Pacote não existe no PyPI.")
    r.raise_for_status()
    info = r.json()["info"]
    classif = [c for c in info.get("classifiers") or [] if c.startswith("License")]
    return {"nome": info["name"], "versao": info["version"], "resumo": info.get("summary"),
            "licenca": info.get("license_expression") or info.get("license") or (classif[0] if classif else ""),
            "classificadores_de_licenca": classif, "requer_python": info.get("requires_python"),
            "dependencias": (info.get("requires_dist") or [])[:30], "pagina": info.get("project_url") or
            info.get("package_url")}


def instalar_ferramenta(nome: str, versao: str = "", estudo_id: int | None = None) -> dict:
    """Instala um pacote em <dados>/ferramentas/site (fora do app). Só chame depois da aprovação da pessoa."""
    pacote = pesquisar_pacote(nome)
    alvo = pasta_dados() / "ferramentas" / "site"
    alvo.mkdir(parents=True, exist_ok=True)
    if getattr(sys, "frozen", False):
        python = shutil.which("python3") or shutil.which("python")
        if not python:
            raise ValueError("O app instalado não traz o pip. Instale o Python no computador para adquirir ferramentas.")
    else:
        python = sys.executable
    spec = f"{nome}=={versao}" if versao else nome
    cmd = [python, "-m", "pip", "install", "--disable-pip-version-check", "--no-input", "--target", str(alvo), spec]
    uv = shutil.which("uv")
    if uv and not getattr(sys, "frozen", False):
        cmd = [uv, "pip", "install", "--python", python, "--target", str(alvo), spec]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
    if proc.returncode != 0:
        raise ValueError(f"A instalação falhou: {(proc.stderr or proc.stdout)[-600:]}")
    with sessao() as s:
        r = Recurso(tipo="ferramenta", nome=pacote["nome"], arquivo=str(alvo), url_origem=pacote["pagina"] or "",
                    pagina_origem=f"https://pypi.org/project/{pacote['nome']}/", licenca=pacote["licenca"] or "",
                    versao=versao or pacote["versao"])
        s.add(r)
        s.commit()
        s.refresh(r)
    conhecimento.registrar({"tipo": "ferramenta", "titulo": pacote["nome"], "conteudo": pacote["resumo"] or "",
                            "dados": pacote, "fontes": [{"url": f"https://pypi.org/project/{pacote['nome']}/",
                                                         "titulo": "PyPI", "confiabilidade": "alta"}],
                            "origem": f"estudo {estudo_id}" if estudo_id else "agente"})
    if estudo_id:
        from lampworks import estudos

        estudos.ligar(estudo_id, recursos=[r.id])
    return {"id": r.id, "pacote": pacote["nome"], "versao": r.versao, "licenca": r.licenca, "pasta": str(alvo)}


# ---------- propostas de mudança em Moldes ----------

def propor_molde(molde_id: int, campos: dict, motivo: str, evidencias: list[str] | None = None) -> dict:
    from lampworks import moldes

    if moldes.obter(molde_id) is None:
        raise ValueError("Molde não encontrado.")
    with sessao() as s:
        p = PropostaMolde(molde_id=molde_id, campos=json.dumps(campos, ensure_ascii=False), motivo=motivo[:600],
                          evidencias=json.dumps(evidencias or [], ensure_ascii=False))
        s.add(p)
        s.commit()
        s.refresh(p)
    return {"id": p.id, "status": "pendente", "aviso": "Nada mudou no Molde. A pessoa aprova na tela do Lab."}


def decidir_proposta(pid: int, aprovar: bool) -> dict:
    from lampworks import moldes

    with sessao() as s:
        p = s.get(PropostaMolde, pid)
        if p is None or p.status != "pendente":
            raise ValueError("Proposta não encontrada ou já decidida.")
        if aprovar:
            moldes.atualizar_campos(p.molde_id, json.loads(p.campos))
        p.status = "aprovada" if aprovar else "recusada"
        s.add(p)
        s.commit()
        return {"id": p.id, "status": p.status, "molde_id": p.molde_id}


def propostas(status: str = "pendente") -> list[dict]:
    with sessao() as s:
        return [{"id": p.id, "molde_id": p.molde_id, "campos": json.loads(p.campos), "motivo": p.motivo,
                 "evidencias": json.loads(p.evidencias), "status": p.status, "criada_em": p.criada_em.isoformat()}
                for p in s.exec(select(PropostaMolde).where(PropostaMolde.status == status)
                                .order_by(PropostaMolde.id.desc()))]
