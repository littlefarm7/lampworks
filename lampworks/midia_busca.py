"""Pesquisa de mídia em várias fontes com licença: imagens, vídeos (inserts/B-roll) e sons.

Fontes (todas por API oficial; nada de raspar site):
- Openverse (WordPress): imagens e áudios com licença aberta, sem chave;
- Wikimedia Commons: fotos, mapas, ilustrações, vídeos, sem chave;
- NASA Image and Video Library: fotos e vídeos da NASA, sem chave;
- The Met (Open Access): obras em domínio público (CC0), sem chave;
- Pexels e Pixabay: fotos e vídeos, com chave grátis no .env (PEXELS_API_KEY, PIXABAY_API_KEY).

Só entram licenças que deixam usar num canal monetizado: domínio público, CC0, CC BY, CC BY-SA e as licenças
próprias do Pexels/Pixabay. NC (não comercial) e ND (sem derivados) ficam de fora. Cada arquivo baixado leva um
.json ao lado com fonte, autor, licença e o crédito pronto para a descrição do vídeo.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import httpx

from lampworks.config import ler_chave, pasta_dados

def _ua() -> dict:
    """Identificação genérica; o contato (se a pessoa quiser pôr) vem do .env, nunca de dados do projeto."""
    contato = (ler_chave("LAMPWORKS_CONTATO") or "").strip()
    return {"User-Agent": "LampWorks/5.1 (open-source video tool)" + (f" contato: {contato}" if contato else "")}
TIPOS = ("imagem", "video", "audio")
OK_LICENCAS = ("cc0", "pdm", "pd", "by", "by-sa", "pexels", "pixabay", "nasa", "met-cc0")
PRECISA_CREDITO = ("by", "by-sa")


class ErroBusca(Exception):
    pass


def _lic(texto: str) -> str:
    t = (texto or "").lower().replace("_", "-").strip()
    if "nc" in t.split("-") or "-nc" in t or "nd" in t.split("-") or "-nd" in t:
        return "proibida"
    if t in ("cc0", "cc-zero", "cc0 1.0") or "cc0" in t:
        return "cc0"
    if "public domain" in t or t in ("pdm", "pd", "domínio público") or t.startswith("pd-"):
        return "pdm"
    if "by-sa" in t or "by sa" in t:
        return "by-sa"
    if re.search(r"\bby\b", t) or t.startswith("cc-by") or t.startswith("cc by"):
        return "by"
    return "desconhecida"


def _item(fonte, ident, tipo, titulo, arquivo, pagina, licenca, autor, largura=None, altura=None, duracao=None,
          previa=None) -> dict:
    credito = f"\"{titulo[:80]}\" — {autor or 'autor desconhecido'} ({fonte}, {licenca.upper()})"
    return {"fonte": fonte, "id": str(ident), "tipo": tipo, "titulo": (titulo or "")[:160], "url_arquivo": arquivo,
            "url_pagina": pagina, "licenca": licenca, "autor": (autor or "")[:120], "largura": largura,
            "altura": altura, "duracao_s": duracao, "previa": previa or arquivo,
            "credito": credito, "precisa_credito": licenca in PRECISA_CREDITO}


# ---------- fontes ----------

def _openverse(cli: httpx.Client, q: str, tipo: str, n: int) -> list[dict]:
    if tipo == "video":
        return []
    rota = "images" if tipo == "imagem" else "audio"
    r = cli.get(f"https://api.openverse.org/v1/{rota}/", params={
        "q": q, "page_size": min(n, 20), "license_type": "commercial,modification", "mature": "false"})
    r.raise_for_status()
    saida = []
    for x in r.json().get("results", []):
        lic = _lic(x.get("license", ""))
        saida.append(_item("Openverse/" + (x.get("source") or x.get("provider") or "?"), x["id"], tipo,
                           x.get("title") or "", x.get("url"), x.get("foreign_landing_url"), lic, x.get("creator"),
                           x.get("width"), x.get("height"),
                           (x.get("duration") or 0) / 1000 if tipo == "audio" else None, x.get("thumbnail")))
    return saida


def _commons(cli: httpx.Client, q: str, tipo: str, n: int) -> list[dict]:
    if tipo == "audio":
        filtro = "filetype:audio"
    elif tipo == "video":
        filtro = "filetype:video"
    else:
        filtro = "filetype:bitmap"
    r = cli.get("https://commons.wikimedia.org/w/api.php", params={
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
        "gsrsearch": f"{q} {filtro}", "gsrlimit": min(n, 20), "prop": "imageinfo",
        "iiprop": "url|size|extmetadata|mediatype", "iiurlwidth": 1920})
    r.raise_for_status()
    saida = []
    for p in (r.json().get("query") or {}).get("pages", {}).values():
        ii = (p.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata") or {}
        lic = _lic((meta.get("LicenseShortName") or {}).get("value", ""))
        autor = re.sub(r"<[^>]+>", "", (meta.get("Artist") or {}).get("value", "")).strip()
        arquivo = ii.get("url") if tipo != "imagem" else (ii.get("thumburl") or ii.get("url"))
        saida.append(_item("Wikimedia Commons", p.get("pageid"), tipo, p.get("title", "").removeprefix("File:"),
                           arquivo, ii.get("descriptionurl"), lic, autor, ii.get("width"), ii.get("height"),
                           None, ii.get("thumburl")))
    return saida


def _nasa(cli: httpx.Client, q: str, tipo: str, n: int) -> list[dict]:
    if tipo == "audio":
        return []
    r = cli.get("https://images-api.nasa.gov/search", params={"q": q, "media_type": "image" if tipo == "imagem"
                                                               else "video", "page_size": min(n, 20)})
    r.raise_for_status()
    saida = []
    for it in r.json().get("collection", {}).get("items", [])[:n]:
        d = (it.get("data") or [{}])[0]
        previa = next((link["href"] for link in it.get("links", []) if link.get("rel") == "preview"), None)
        nid = d.get("nasa_id")
        # o arquivo grande sai do manifesto (resolvido no download); créditos de terceiros ficam no autor
        saida.append(_item("NASA", nid, tipo, d.get("title", ""), f"nasa:{nid}",
                           f"https://images.nasa.gov/details/{nid}", "nasa",
                           d.get("photographer") or d.get("secondary_creator") or d.get("center") or "NASA",
                           previa=previa))
    return saida


def _met(cli: httpx.Client, q: str, tipo: str, n: int) -> list[dict]:
    if tipo != "imagem":
        return []
    r = cli.get("https://collectionapi.metmuseum.org/public/collection/v1/search",
                params={"q": q, "hasImages": "true", "isPublicDomain": "true"})
    r.raise_for_status()
    saida = []
    for oid in (r.json().get("objectIDs") or [])[: min(n, 8)]:
        o = cli.get(f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{oid}").json()
        if not o.get("isPublicDomain") or not o.get("primaryImage"):
            continue
        saida.append(_item("The Met", oid, "imagem", o.get("title", ""), o["primaryImage"], o.get("objectURL"),
                           "met-cc0", o.get("artistDisplayName") or "The Met", previa=o.get("primaryImageSmall")))
    return saida


def _pexels(cli: httpx.Client, q: str, tipo: str, n: int) -> list[dict]:
    chave = ler_chave("PEXELS_API_KEY")
    if not chave or tipo == "audio":
        return []
    if tipo == "imagem":
        r = cli.get("https://api.pexels.com/v1/search", headers={"Authorization": chave},
                    params={"query": q, "per_page": min(n, 20)})
        r.raise_for_status()
        return [_item("Pexels", f["id"], "imagem", f.get("alt") or q, f["src"].get("large2x") or f["src"]["original"],
                      f.get("url"), "pexels", f.get("photographer"), f.get("width"), f.get("height"),
                      previa=f["src"].get("medium")) for f in r.json().get("photos", [])]
    r = cli.get("https://api.pexels.com/videos/search", headers={"Authorization": chave},
                params={"query": q, "per_page": min(n, 15)})
    r.raise_for_status()
    saida = []
    for v in r.json().get("videos", []):
        arqs = sorted((f for f in v.get("video_files", []) if f.get("link") and (f.get("height") or 0) <= 2160),
                      key=lambda f: -(f.get("height") or 0))
        if arqs:
            saida.append(_item("Pexels", v["id"], "video", q, arqs[0]["link"], v.get("url"), "pexels",
                               (v.get("user") or {}).get("name"), arqs[0].get("width"), arqs[0].get("height"),
                               v.get("duration"), v.get("image")))
    return saida


def _pixabay(cli: httpx.Client, q: str, tipo: str, n: int) -> list[dict]:
    chave = ler_chave("PIXABAY_API_KEY")
    if not chave or tipo == "audio":
        return []
    if tipo == "imagem":
        r = cli.get("https://pixabay.com/api/", params={"key": chave, "q": q[:100], "image_type": "photo",
                                                         "per_page": min(max(n, 3), 20), "safesearch": "true"})
        r.raise_for_status()
        return [_item("Pixabay", h["id"], "imagem", h.get("tags", q), h["largeImageURL"], h.get("pageURL"),
                      "pixabay", h.get("user"), h.get("imageWidth"), h.get("imageHeight"),
                      previa=h.get("previewURL")) for h in r.json().get("hits", [])]
    r = cli.get("https://pixabay.com/api/videos/", params={"key": chave, "q": q[:100], "per_page": min(max(n, 3), 20),
                                                            "safesearch": "true"})
    r.raise_for_status()
    saida = []
    for h in r.json().get("hits", []):
        v = h.get("videos", {})
        melhor = v.get("large") or v.get("medium") or {}
        if melhor.get("url"):
            saida.append(_item("Pixabay", h["id"], "video", h.get("tags", q), melhor["url"], h.get("pageURL"),
                               "pixabay", h.get("user"), melhor.get("width"), melhor.get("height"), h.get("duration")))
    return saida


FONTES = {"openverse": _openverse, "commons": _commons, "nasa": _nasa, "met": _met, "pexels": _pexels,
          "pixabay": _pixabay}


def buscar(consulta: str, tipo: str = "imagem", fontes: list[str] | None = None, por_fonte: int = 6,
           vertical: bool | None = None, cliente: httpx.Client | None = None) -> dict:
    """Busca em todas as fontes e devolve só o que tem licença boa, misturando as fontes e preferindo resolução alta
    (e a orientação pedida)."""
    if tipo not in TIPOS:
        raise ErroBusca(f"tipo: {', '.join(TIPOS)}")
    consulta = (consulta or "").strip()
    if not consulta:
        raise ErroBusca("Escreva o que procurar (em inglês acha mais).")
    proprio = cliente is None
    cli = cliente or httpx.Client(timeout=25, headers=_ua(), follow_redirects=True)
    resultados, erros = [], {}
    try:
        for nome in fontes or list(FONTES):
            f = FONTES.get(nome)
            if f is None:
                continue
            try:
                resultados.append([x for x in f(cli, consulta, tipo, por_fonte) if x["licenca"] in OK_LICENCAS])
            except Exception as e:  # uma fonte fora do ar não derruba as outras
                erros[nome] = f"{type(e).__name__}: {str(e)[:120]}"
    finally:
        if proprio:
            cli.close()

    def nota(x: dict) -> float:
        w, h = x.get("largura") or 0, x.get("altura") or 0
        n = min(1.0, min(w, h) / 1080) if w and h else 0.5
        if vertical is not None and w and h:
            n += 0.3 if (h > w) == vertical else 0.0
        if x["licenca"] in ("cc0", "pdm", "nasa", "met-cc0"):
            n += 0.15  # sem obrigação de crédito
        return n

    for lista in resultados:
        lista.sort(key=nota, reverse=True)
    misturados = []
    for k in range(max((len(l) for l in resultados), default=0)):  # intercala as fontes
        for lista in resultados:
            if k < len(lista):
                misturados.append(lista[k])
    return {"consulta": consulta, "tipo": tipo, "resultados": misturados, "erros": erros,
            "regra": "Só licenças que permitem uso comercial. CC BY e CC BY-SA exigem o crédito na descrição "
                     "(o LampWorks põe sozinho quando a mídia entra num vídeo)."}


def pasta_midia() -> Path:
    p = pasta_dados() / "midia"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _resolver_nasa(cli: httpx.Client, url: str, tipo: str) -> str:
    nid = url.split(":", 1)[1]
    r = cli.get(f"https://images-api.nasa.gov/asset/{nid}")
    r.raise_for_status()
    hrefs = [i["href"] for i in r.json().get("collection", {}).get("items", [])]
    preferidos = ("~orig.jpg", "~large.jpg", "~orig.png") if tipo == "imagem" else ("~orig.mp4", "~large.mp4",
                                                                                     "~medium.mp4", ".mp4")
    for suf in preferidos:
        for h in hrefs:
            if h.endswith(suf):
                return h.replace("http://", "https://")
    raise ErroBusca("A NASA não tem arquivo desse item.")


def baixar(item: dict, cliente: httpx.Client | None = None) -> dict:
    """Baixa um resultado de buscar() e grava ao lado o .json com fonte, autor, licença e crédito."""
    if item.get("licenca") not in OK_LICENCAS:
        raise ErroBusca("Licença não permite uso no canal.")
    ext = {"imagem": ".jpg", "video": ".mp4", "audio": ".mp3"}[item["tipo"]]
    nome = hashlib.sha1(f"{item['fonte']}:{item['id']}".encode()).hexdigest()[:16]
    destino = pasta_midia() / item["tipo"] / f"{nome}{ext}"
    destino.parent.mkdir(parents=True, exist_ok=True)
    meta = destino.with_suffix(".json")
    if destino.exists() and meta.exists():
        return {"arquivo": str(destino), **json.loads(meta.read_text(encoding="utf-8"))}
    proprio = cliente is None
    cli = cliente or httpx.Client(timeout=120, headers=_ua(), follow_redirects=True)
    try:
        url = item["url_arquivo"]
        if url.startswith("nasa:"):
            url = _resolver_nasa(cli, url, item["tipo"])
        r = cli.get(url)
        r.raise_for_status()
        dados = r.content
    finally:
        if proprio:
            cli.close()
    if item["tipo"] == "imagem":
        import io

        from PIL import Image

        img = Image.open(io.BytesIO(dados)).convert("RGB")
        img.thumbnail((3200, 3200))
        img.save(destino, "JPEG", quality=92)
    else:
        if url.lower().split("?")[0].endswith((".webm", ".ogv", ".ogg", ".wav", ".flac", ".m4a")):
            destino = destino.with_suffix(Path(url.split("?")[0]).suffix.lower())
            meta = destino.with_suffix(".json")
        destino.write_bytes(dados)
    info = {k: item.get(k) for k in ("fonte", "id", "tipo", "titulo", "url_pagina", "licenca", "autor", "credito",
                                     "precisa_credito")}
    meta.write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"arquivo": str(destino), **info}


def credito_de(arquivo: str | Path) -> dict | None:
    """O crédito gravado ao lado de um arquivo baixado (se ele veio da pesquisa)."""
    meta = Path(arquivo).with_suffix(".json")
    if meta.exists():
        try:
            return json.loads(meta.read_text(encoding="utf-8"))
        except ValueError:
            return None
    return None


def melhor(consulta: str, tipo: str = "imagem", vertical: bool | None = None, evitar: set | None = None) -> dict | None:
    """Busca e baixa o melhor resultado que ainda não foi usado. None se nada servir."""
    evitar = evitar or set()
    with httpx.Client(timeout=60, headers=_ua(), follow_redirects=True) as cli:
        res = buscar(consulta, tipo, vertical=vertical, cliente=cli)
        for item in res["resultados"]:
            chave = f"{item['fonte']}:{item['id']}"
            if chave in evitar:
                continue
            try:
                feito = baixar(item, cli)
            except Exception:
                continue
            evitar.add(chave)
            return feito
    return None
