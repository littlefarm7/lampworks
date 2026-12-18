"""Motor Ativos 3D: modelos, HDRI e texturas livres para o Blender.

Fontes:
- Poly Haven (polyhaven.com): CC0 — HDRI, texturas PBR e modelos .gltf;
- NASA 3D Resources (github.com/nasa/NASA-3D-Resources): modelos oficiais da NASA (domínio
  público conforme as diretrizes de mídia da NASA; conferir a página do arquivo).

Tudo é baixado para `assets/` da cena com o .json de licença e crédito ao lado. Nada é executado:
o Blender só recebe o caminho do modelo.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx

from lampworks.motores.base import ErroMotor, Motor, Operacao, resolver_caminho

POLYHAVEN = "https://api.polyhaven.com"
NASA_REPO = "nasa/NASA-3D-Resources"
NASA_API = "https://api.github.com/repos"
NASA_RAW = "https://raw.githubusercontent.com/nasa/NASA-3D-Resources/master"
UA = {"User-Agent": "LampWorks/6.0 (open-source video tool)"}
TIPOS = ("hdri", "textura", "modelo")
EXT_MODELOS = (".glb", ".gltf", ".obj", ".fbx", ".stl", ".blend")


def _cliente(cliente: httpx.Client | None = None) -> tuple[httpx.Client, bool]:
    if cliente is not None:
        return cliente, False
    return httpx.Client(timeout=60, headers=UA, follow_redirects=True), True


def buscar_polyhaven(consulta: str, tipo: str = "modelo", cliente: httpx.Client | None = None,
                     limite: int = 8) -> list[dict]:
    """Procura no catálogo do Poly Haven. `tipo`: hdri, textura (textures) ou modelo (models)."""
    rota = {"hdri": "hdris", "textura": "textures", "modelo": "models"}.get(tipo)
    if rota is None:
        raise ErroMotor(f"tipo precisa ser um de: {', '.join(TIPOS)}")
    cli, proprio = _cliente(cliente)
    try:
        resp = cli.get(f"{POLYHAVEN}/assets", params={"t": rota})
        resp.raise_for_status()
        catalogo = resp.json()
    except Exception as e:
        raise ErroMotor(f"Poly Haven não respondeu: {e}") from e
    finally:
        if proprio:
            cli.close()
    termos = [t for t in consulta.lower().split() if t]
    achados = []
    for ident, info in catalogo.items():
        texto = " ".join([ident, info.get("name", "")] + list(info.get("categories", []) or []) +
                         list(info.get("tags", []) or [])).lower()
        pontos = sum(1 for t in termos if t in texto)
        if termos and pontos == 0:
            continue
        achados.append((pontos, ident, info))
    achados.sort(key=lambda x: (-x[0], x[1]))
    return [{
        "fonte": "polyhaven", "id": ident, "tipo": tipo, "titulo": info.get("name") or ident,
        "licenca": "CC0", "autor": "Poly Haven", "credito": f"Poly Haven — {info.get('name') or ident} (CC0)",
        "precisa_credito": False, "url_pagina": f"https://polyhaven.com/a/{ident}",
    } for _, ident, info in achados[:max(1, limite)]]


def buscar_nasa(consulta: str, cliente: httpx.Client | None = None, limite: int = 8) -> list[dict]:
    """Procura modelos 3D no repositório oficial NASA 3D Resources (árvore do GitHub)."""
    cli, proprio = _cliente(cliente)
    try:
        resp = cli.get(f"{NASA_API}/{NASA_REPO}/git/trees/master", params={"recursive": "1"})
        resp.raise_for_status()
        arvore = resp.json().get("tree", [])
    except Exception as e:
        raise ErroMotor(f"NASA 3D Resources não respondeu: {e}") from e
    finally:
        if proprio:
            cli.close()
    termos = [t for t in consulta.lower().split() if t]
    achados = []
    for item in arvore:
        caminho = item.get("path", "")
        if item.get("type") != "blob" or not caminho.lower().endswith(EXT_MODELOS):
            continue
        baixo = caminho.lower()
        pontos = sum(1 for t in termos if t in baixo)
        if termos and pontos == 0:
            continue
        achados.append((pontos, -len(caminho), caminho))
    achados.sort(reverse=True)
    saida = []
    for _, _, caminho in achados[:max(1, limite)]:
        nome = Path(caminho).stem
        saida.append({
            "fonte": "nasa3d", "id": caminho, "tipo": "modelo", "titulo": nome,
            "licenca": "nasa", "autor": "NASA 3D Resources",
            "credito": f"NASA 3D Resources — {nome} (domínio público; conferir diretrizes de mídia da NASA)",
            "precisa_credito": False, "url_pagina": f"https://github.com/{NASA_REPO}/blob/master/{caminho}",
            "url_arquivo": f"{NASA_RAW}/{caminho.replace(' ', '%20')}", "extensao": Path(caminho).suffix.lower(),
        })
    return saida


def buscar(consulta: str, tipo: str = "modelo", limite: int = 8, cliente: httpx.Client | None = None) -> dict:
    """Busca em Poly Haven e (para modelos) na NASA. Devolve resultado + erros por fonte."""
    resultados: list[dict] = []
    erros: dict[str, str] = {}
    consulta = (consulta or "").strip()
    if not consulta:
        raise ErroMotor("consulta vazia")
    if tipo in ("hdri", "textura", "modelo"):
        try:
            resultados += buscar_polyhaven(consulta, tipo, cliente=cliente, limite=limite)
        except ErroMotor as e:
            erros["polyhaven"] = str(e)
    else:
        raise ErroMotor(f"tipo precisa ser um de: {', '.join(TIPOS)}")
    if tipo == "modelo":
        try:
            resultados += buscar_nasa(consulta, cliente=cliente, limite=limite)
        except ErroMotor as e:
            erros["nasa3d"] = str(e)
    return {"consulta": consulta, "tipo": tipo, "resultados": resultados, "erros": erros}


def arquivos_polyhaven(ident: str, tipo: str, cliente: httpx.Client | None = None, resolucao: str = "1k") -> dict:
    """Devolve o arquivo principal (URL) e os arquivos que o acompanham (texturas do .gltf)."""
    cli, proprio = _cliente(cliente)
    try:
        resp = cli.get(f"{POLYHAVEN}/files/{ident}")
        resp.raise_for_status()
        dados = resp.json()
    except Exception as e:
        raise ErroMotor(f"não consegui ver os arquivos de {ident} no Poly Haven: {e}") from e
    finally:
        if proprio:
            cli.close()
    if tipo == "hdri":
        no = (dados.get("hdri") or {}).get(resolucao, {}).get("hdr") or (dados.get("hdri") or {}).get(resolucao, {}).get("exr")
        if not no or not no.get("url"):
            raise ErroMotor(f"HDRI {ident} sem arquivo {resolucao}")
        return {"url": no["url"], "extensao": ".hdr" if "hdr" in (dados.get("hdri") or {}).get(resolucao, {}) else ".exr",
                "extras": {}}
    if tipo == "textura":
        mapa = dados.get("Diffuse") or dados.get("diffuse") or dados.get("arm") or next(iter(dados.values()), {})
        no = (mapa or {}).get(resolucao, {}).get("jpg") or (mapa or {}).get(resolucao, {}).get("png")
        if not no or not no.get("url"):
            raise ErroMotor(f"textura {ident} sem arquivo {resolucao}")
        return {"url": no["url"], "extensao": ".jpg" if ".jpg" in no["url"].lower() else ".png", "extras": {}}
    # modelo: prefere gltf (mais portátil) e cai para glb/fbx/obj
    for chave in ("gltf", "glb", "fbx", "obj"):
        no = (dados.get(chave) or {}).get(resolucao)
        if chave == "gltf" and no:
            no = no.get("gltf") or next(iter(no.values()), {})
            if no.get("url"):
                extras = {rel: info.get("url") for rel, info in (no.get("include") or {}).items() if info.get("url")}
                return {"url": no["url"], "extensao": ".gltf", "extras": extras}
        elif no:
            item = no.get(chave) if isinstance(no, dict) else None
            if item and item.get("url"):
                return {"url": item["url"], "extensao": "." + chave, "extras": {}}
    raise ErroMotor(f"modelo {ident} sem arquivo {resolucao} conhecido")


def adquirir(consulta: str, tipo: str = "modelo", destino: str = "assets/ativo", projeto: Path | None = None,
             cliente: httpx.Client | None = None, resolucao: str = "1k", evitar: list[str] | None = None) -> dict:
    """Busca, baixa e grava o ativo com o .json de licença. Se `projeto` for dado, valida o destino na caixa de areia."""
    evitar = set(evitar or [])
    achado = buscar(consulta, tipo, cliente=cliente)
    for item in achado["resultados"]:
        if item["id"] in evitar:
            continue
        cli, proprio = _cliente(cliente)
        try:
            if item["fonte"] == "polyhaven":
                arquivos = arquivos_polyhaven(item["id"], tipo, cliente=cli, resolucao=resolucao)
                url, extras, ext = arquivos["url"], arquivos["extras"], arquivos["extensao"]
            else:
                url, extras, ext = item["url_arquivo"], {}, item.get("extensao", ".glb")
            if projeto is not None:
                final_rel = Path(destino).with_suffix(ext)
                final = resolver_caminho(projeto, final_rel)
            else:
                final = Path(destino).with_suffix(ext)
            final.parent.mkdir(parents=True, exist_ok=True)
            resp = cli.get(url)
            resp.raise_for_status()
            final.write_bytes(resp.content)
            for rel, url_extra in extras.items():
                if projeto is not None:
                    extra = resolver_caminho(projeto, final_rel.parent / rel)
                else:
                    extra = final.parent / rel
                extra.parent.mkdir(parents=True, exist_ok=True)
                r2 = cli.get(url_extra)
                r2.raise_for_status()
                extra.write_bytes(r2.content)
        except Exception:
            continue
        finally:
            if proprio:
                cli.close()
        rel_final = str(final.relative_to(Path(projeto).resolve())) if projeto is not None else str(final)
        meta = {**item, "arquivo": rel_final, "extras": sorted(extras), "resolucao": resolucao if item["fonte"] == "polyhaven" else None}
        final.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        return meta
    raise ErroMotor(f"nenhum ativo 3D encontrado para {consulta!r}")


class MotorAtivos3D(Motor):
    nome = "ativos3d"
    titulo = "Ativos 3D (Poly Haven + NASA)"
    descricao = "Modelos, HDRI e texturas livres (CC0 do Poly Haven; NASA 3D Resources) com licença e crédito."
    licenca = "CC0 (Poly Haven) e domínio público (NASA)"
    site = "https://polyhaven.com"
    OPERACOES = {
        "buscar": "procura HDRIs, texturas ou modelos 3D",
        "adquirir": "baixa e guarda o ativo (e as texturas que o acompanham) dentro da pasta do projeto",
    }
    CAPACIDADES = ["hdri", "textura", "modelo", "licenca", "credito"]

    def binario(self) -> str | None:
        return "integrado"

    def detectar(self) -> dict:
        estado = super().detectar()
        estado.update({"instalado": True, "cli": None, "versao": "integrado", "mcp": False, "motivo": "",
                       "faltando": [], "fontes": ["Poly Haven (CC0)", "NASA 3D Resources"]})
        return estado

    def _executar_uma(self, projeto: Path, op: Operacao) -> dict:
        p = op.params
        if op.op == "buscar":
            return buscar(str(p.get("consulta") or ""), str(p.get("tipo") or "modelo"),
                          limite=int(p.get("limite", 8)))
        if op.op == "adquirir":
            consulta = str(p.get("consulta") or "")
            tipo = str(p.get("tipo") or "modelo")
            destino = str(p.get("destino") or "assets/ativo")
            res = adquirir(consulta, tipo, destino=destino, projeto=projeto,
                           resolucao=str(p.get("resolucao") or "1k"), evitar=list(p.get("evitar") or []))
            return {k: res.get(k) for k in ("fonte", "id", "titulo", "licenca", "credito", "arquivo", "extras",
                                            "precisa_credito", "url_pagina")}
        raise ErroMotor(f"operação desconhecida do motor ativos3d: {op.op}")
