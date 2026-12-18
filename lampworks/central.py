"""5.2 — Fluxo da aba Upload: Produção → Fila de Upload → Agendados.

- Produção: vídeos de referência (das caçadas) + o molde de cada um. "Produzir tudo" manda para o Hermes,
  que escreve roteiro novo, edição e metadados e chama `produzir_item` (MCP). O LampWorks faz o resto.
- Fila de Upload: vídeos prontos, com thumb, título, descrição e tags; você escolhe canal, data e hora.
- Agendados: o que já foi para o YouTube com data marcada.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from sqlmodel import col, select

from lampworks import cota, moldes
from lampworks.config import ler_chave
from lampworks.db import (CanalYT, Ideia, ItemProducao, Producao, Publicacao, VideoYT, agora, sessao)

ESTADOS = {
    "escolha_molde": "Escolha um molde", "pronto": "Pronto pra começar",
    "aguardando_hermes": "Com o Hermes: escrevendo roteiro", "produzindo": "Produzindo",
    "na_fila_upload": "Pronto: na fila de upload", "erro": "Erro",
}
AGENDADOS = ("na_fila", "enviando", "agendado", "publicado")
LIMITE_TITULO, LIMITE_DESCRICAO, LIMITE_TAGS = 100, 5000, 500


# ---------- Produção ----------

def adicionar(video_id: str) -> ItemProducao:
    """'Adicionar à fila' no cartão da caçada."""
    with sessao() as s:
        existente = s.exec(select(ItemProducao).where(ItemProducao.video_id == video_id,
                                                      ItemProducao.estado != "removido")).first()
        if existente:
            return existente
        v = s.get(VideoYT, video_id)
        if v is None:
            raise ValueError("Vídeo não encontrado nas caçadas.")
        c = s.get(CanalYT, v.canal_id)
        molde_unico = moldes.listar()
        mid = molde_unico[0].id if len(molde_unico) == 1 else None  # um molde só: já vem escolhido
        it = ItemProducao(video_id=v.id, titulo=v.titulo, thumbnail=v.thumbnail, canal=c.titulo if c else "",
                          multiplicador=round(v.multiplicador, 1), molde_id=mid,
                          estado="pronto" if mid else "escolha_molde")
        s.add(it)
        s.commit()
        s.refresh(it)
        return it


def _item(item_id: int) -> ItemProducao:
    with sessao() as s:
        it = s.get(ItemProducao, item_id)
    if it is None or it.estado == "removido":
        raise ValueError("Item não encontrado.")
    return it


def _salvar(item_id: int, **campos) -> ItemProducao:
    with sessao() as s:
        it = s.get(ItemProducao, item_id)
        for k, v in campos.items():
            setattr(it, k, v)
        it.atualizado_em = agora()
        s.add(it)
        s.commit()
        s.refresh(it)
        return it


def escolher_molde(item_id: int, molde_id: int | None) -> ItemProducao:
    it = _item(item_id)
    if it.estado not in ("escolha_molde", "pronto", "erro"):
        raise ValueError("Esse vídeo já está em produção.")
    if molde_id is not None and moldes.obter(molde_id) is None:
        raise ValueError("Molde não encontrado.")
    return _salvar(item_id, molde_id=molde_id, estado="pronto" if molde_id else "escolha_molde", erro="")


def remover(item_id: int) -> None:
    _salvar(item_id, estado="removido")


def producao_lista() -> list[ItemProducao]:
    sincronizar()
    with sessao() as s:
        return list(s.exec(select(ItemProducao).where(col(ItemProducao.estado).in_(
            ["escolha_molde", "pronto", "aguardando_hermes", "produzindo", "erro"]))
            .order_by(col(ItemProducao.criado_em))))


def produzir(item_id: int) -> ItemProducao:
    """▶ de uma linha: cria a ideia (ligada ao vídeo original) e entrega ao Hermes."""
    it = _item(item_id)
    if it.estado == "escolha_molde" or not it.molde_id:
        raise ValueError("Escolha um molde antes de produzir.")
    if it.estado not in ("pronto", "erro"):
        return it
    d = moldes.dados_de(moldes.obter(it.molde_id))
    with sessao() as s:
        ideia = Ideia(titulo=it.titulo, gancho="", porque=f"Outlier {it.multiplicador}x em {it.canal}",
                      nicho=d.nicho, idioma=d.idioma, video_origem=f"https://www.youtube.com/watch?v={it.video_id}",
                      molde_id=it.molde_id, status="pronta")
        s.add(ideia)
        s.commit()
        s.refresh(ideia)
    return _salvar(item_id, estado="aguardando_hermes", ideia_id=ideia.id, erro="")


def produzir_tudo() -> dict:
    feitos, sem_molde = [], []
    for it in producao_lista():
        if it.estado == "escolha_molde":
            sem_molde.append(it.id)
        elif it.estado in ("pronto", "erro"):
            feitos.append(produzir(it.id).id)
    return {"enviados": feitos, "sem_molde": sem_molde}


def pendentes() -> list[dict]:
    """O que o Hermes precisa produzir agora (a ferramenta MCP fila_de_producao lê isto)."""
    saida = []
    for it in producao_lista():
        if it.estado != "aguardando_hermes":
            continue
        d = moldes.dados_de(moldes.obter(it.molde_id))
        saida.append({"item_id": it.id, "molde_id": it.molde_id, "ideia_id": it.ideia_id, "canal": d.nome_canal,
                      "video_original": f"https://www.youtube.com/watch?v={it.video_id}",
                      "titulo_original": it.titulo, "outlier": it.multiplicador, "canal_original": it.canal,
                      "molde_em_texto": molde_em_texto(d)})
    return saida


def vincular(item_id: int, producao_id: int) -> ItemProducao:
    return _salvar(item_id, estado="produzindo", producao_id=producao_id, erro="")


def sincronizar() -> None:
    """Item produzindo → na fila de upload quando o vídeo fica pronto (ou erro)."""
    with sessao() as s:
        itens = list(s.exec(select(ItemProducao).where(ItemProducao.estado == "produzindo")))
        for it in itens:
            p = s.get(Producao, it.producao_id) if it.producao_id else None
            if p is None:
                continue
            if p.status == "pronto":
                it.estado = "na_fila_upload"
            elif p.status in ("erro", "cancelado"):
                it.estado, it.erro = "erro", (p.erro or "A produção falhou.")[:300]
            else:
                continue
            it.atualizado_em = agora()
            s.add(it)
        s.commit()


def molde_em_texto(d: moldes.MoldeDados) -> dict:
    return {"nicho": d.nicho, "objetivo": d.objetivo, "estilo_da_edicao": d.estilo_edicao_texto,
            "estilo_da_thumbnail": d.estilo_thumb,
            "produto": {"nome": d.produto, "preco": d.produto_preco, "link": d.link_afiliado,
                        "anuncio_comeca_em_s": d.anuncio_produto_s} if d.produto or d.link_afiliado else None,
            "observacoes": d.observacoes}


# ---------- Fila de Upload ----------

def _meta(p: Producao) -> dict:
    arq = Path(p.pasta) / "metadados.json"
    try:
        return json.loads(arq.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _salvar_meta(p: Producao, meta: dict) -> None:
    (Path(p.pasta) / "metadados.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


def fila_upload() -> list[dict]:
    """Vídeos prontos que ainda não foram para o YouTube."""
    sincronizar()
    with sessao() as s:
        prontos = list(s.exec(select(Producao).where(Producao.status == "pronto", Producao.fora_da_fila == False)  # noqa: E712
                              .order_by(col(Producao.atualizado_em).desc())))
        ocupados = {p.producao_id for p in s.exec(select(Publicacao).where(col(Publicacao.status).in_(AGENDADOS)))}
        itens = {it.producao_id: it for it in s.exec(select(ItemProducao).where(ItemProducao.producao_id != None))}  # noqa: E711
    saida = []
    for p in prontos:
        if p.id in ocupados:
            continue
        meta = _meta(p)
        titulos = meta.get("titulos") or [p.titulo or p.tema]
        tags = meta.get("tags") or []
        it = itens.get(p.id)
        thumbs = [n for n in (1, 2, 3) if (Path(p.pasta) / f"thumb_{n}.jpg").exists()]
        saida.append({
            "id": p.id, "molde_id": p.molde_id, "titulo": titulos[meta.get("titulo_escolhido", 0)] if titulos else "",
            "titulos": titulos, "descricao": meta.get("descricao", ""), "tags": ", ".join(tags),
            "thumb": meta.get("thumb_escolhida", thumbs[0] if thumbs else 1), "thumbs": thumbs,
            "duracao": _mmss(p.duracao_s), "original": f"https://www.youtube.com/watch?v={it.video_id}" if it else "",
            "titulo_original": it.titulo if it else "",
            "n_titulo": len(titulos[0]) if titulos else 0, "n_descricao": len(meta.get("descricao", "")),
            "n_tags": len(", ".join(tags))})
    return saida


def _mmss(seg: float) -> str:
    seg = int(seg or 0)
    return f"{seg // 3600}:{seg % 3600 // 60:02d}:{seg % 60:02d}" if seg >= 3600 else f"{seg // 60}:{seg % 60:02d}"


def editar_meta(producao_id: int, titulo: str | None = None, descricao: str | None = None,
                tags: str | None = None, thumb: int | None = None) -> dict:
    with sessao() as s:
        p = s.get(Producao, producao_id)
    if p is None:
        raise ValueError("Vídeo não encontrado.")
    meta = _meta(p)
    if titulo is not None:
        titulo = " ".join(titulo.split())[:LIMITE_TITULO]
        if not titulo:
            raise ValueError("O título não pode ficar vazio.")
        titulos = meta.get("titulos") or []
        i = meta.get("titulo_escolhido", 0)
        if titulos and 0 <= i < len(titulos):
            titulos[i] = titulo
        else:
            titulos, meta["titulo_escolhido"] = [titulo], 0
        meta["titulos"] = titulos
    if descricao is not None:
        meta["descricao"] = descricao.strip()[:LIMITE_DESCRICAO]
    if tags is not None:
        lista = [t.strip() for t in tags.split(",") if t.strip()]
        while lista and len(", ".join(lista)) > LIMITE_TAGS:
            lista.pop()
        meta["tags"] = lista
    if thumb is not None:
        if not (Path(p.pasta) / f"thumb_{thumb}.jpg").exists():
            raise ValueError("Essa thumbnail não existe.")
        meta["thumb_escolhida"] = thumb
    _salvar_meta(p, meta)
    return meta


def tirar_da_fila(producao_id: int) -> None:
    with sessao() as s:
        p = s.get(Producao, producao_id)
        if p is None:
            raise ValueError("Vídeo não encontrado.")
        p.fora_da_fila = True
        s.add(p)
        s.commit()
        for it in s.exec(select(ItemProducao).where(ItemProducao.producao_id == producao_id)):
            it.estado = "removido"
            s.add(it)
        s.commit()


def enviar(producao_id: int, canal_id: int, quando: datetime | None) -> Publicacao:
    """Botão 'Upload': entra na fila de envio com canal, data e hora (o envio roda em segundo plano)."""
    from lampworks import upload

    pub = upload.agendar(producao_id, canal_id=canal_id, quando=quando)
    upload.iniciar_trabalhador()
    with sessao() as s:
        for it in s.exec(select(ItemProducao).where(ItemProducao.producao_id == producao_id)):
            it.estado = "enviado"
            s.add(it)
        s.commit()
    return pub


# ---------- Agendados ----------

def agendados(limite: int = 60) -> list[dict]:
    from lampworks.db import Canal

    with sessao() as s:
        pubs = list(s.exec(select(Publicacao).where(col(Publicacao.status).in_(AGENDADOS))
                           .order_by(col(Publicacao.agendado_para).desc()).limit(limite)))
        canais = {c.id: c for c in s.exec(select(Canal))}
    return [{"id": p.id, "producao_id": p.producao_id, "titulo": p.titulo, "status": p.status,
             "canal": canais[p.canal_id].nome if p.canal_id in canais else "",
             "canal_thumb": canais[p.canal_id].thumbnail if p.canal_id in canais else "",
             "quando": p.agendado_para, "youtube_id": p.youtube_id, "erro": p.erro, "tem_thumb": bool(p.thumb)}
            for p in pubs]


# ---------- Contador do dia ----------

def limite_dia() -> int:
    """Uploads por dia: o menor entre o seu limite e o que a cota do YouTube aguenta (~1.600 unidades cada)."""
    try:
        meu = int(ler_chave("LAMPWORKS_UPLOADS_DIA") or 6)
    except ValueError:
        meu = 6
    lim = cota.limites()
    return max(1, min(meu, lim["uploads"], max(1, lim["unidades"] // 1600)))


def contador() -> dict:
    usado = cota.uso_hoje()["uploads"]
    total = limite_dia()
    return {"usados": min(usado, total), "total": total, "zera": "zera às 0h (Pacífico)"}


def contagens() -> dict:
    return {"producao": len(producao_lista()), "fila": len(fila_upload()), "agendados": len(agendados(500))}
