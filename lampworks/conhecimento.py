"""Conhecimento persistente do estúdio (4.0).

Tudo o que os agentes aprendem fica aqui, fora do contexto da conversa: referências estudadas, técnicas,
metodologias de nicho, fatos com fonte, lições de produções, ferramentas pesquisadas, skills e tendências.
Cada item tem fontes (URL, data de consulta, confiabilidade), natureza (fato, hipótese, medido), versão e
histórico. Busca por texto completo (SQLite FTS5) com ranking; sem embeddings (roda em qualquer PC).
O modelo não aprende "nos pesos": o aprendizado é este banco, as skills, as capacidades e os Moldes.
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import date

from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlmodel import select

from lampworks.db import Conhecimento, ConhecimentoVersao, Tendencia, agora, obter_engine, sessao

TIPOS = ("referencia", "tecnica", "metodologia_nicho", "fato", "licao", "ferramenta", "skill", "estilo",
         "estrutura", "asset", "observacao")
CONFIABILIDADE = ("alta", "media", "baixa")


class Fonte(BaseModel):
    url: str = Field("", max_length=600)
    titulo: str = Field("", max_length=300)
    consultado_em: str = Field("", description="AAAA-MM-DD; vazio = hoje")
    confiabilidade: str = Field("media", pattern="^(alta|media|baixa)$")


class Item(BaseModel):
    tipo: str
    titulo: str = Field(min_length=2, max_length=200)
    conteudo: str = Field("", max_length=20_000)
    dados: dict = Field(default_factory=dict)
    fontes: list[Fonte] = Field(default_factory=list)
    natureza: str = Field("fato", pattern="^(fato|hipotese|medido)$")
    nicho: str = Field("", max_length=80)
    estilo: str = Field("", max_length=80)
    tags: list[str] = Field(default_factory=list)
    origem: str = Field("", max_length=120)


def _chave(tipo: str, titulo: str) -> str:
    t = unicodedata.normalize("NFKD", titulo.lower()).encode("ascii", "ignore").decode()
    return f"{tipo}:{re.sub(r'[^a-z0-9]+', '-', t).strip('-')}"


def _fts() -> None:
    with obter_engine().begin() as con:
        con.execute(text("CREATE VIRTUAL TABLE IF NOT EXISTS conhecimento_fts USING fts5("
                         "titulo, conteudo, tags, nicho, tipo, tokenize='unicode61 remove_diacritics 2')"))


def _indexar(c: Conhecimento) -> None:
    _fts()
    with obter_engine().begin() as con:
        con.execute(text("DELETE FROM conhecimento_fts WHERE rowid = :id"), {"id": c.id})
        con.execute(text("INSERT INTO conhecimento_fts(rowid, titulo, conteudo, tags, nicho, tipo) "
                         "VALUES (:id, :t, :c, :g, :n, :y)"),
                    {"id": c.id, "t": c.titulo, "c": c.conteudo + " " + c.dados, "g": c.tags, "n": c.nicho,
                     "y": c.tipo})


def registrar(item: dict) -> dict:
    """Cria ou atualiza (mesmo tipo + título = mesmo item, com nova versão). Fato sem fonte vira hipótese."""
    it = Item.model_validate(item)
    if it.tipo not in TIPOS:
        raise ValueError(f"tipo desconhecido: {it.tipo} (use {', '.join(TIPOS)})")
    hoje = date.today().isoformat()
    fontes = [{**f.model_dump(), "consultado_em": f.consultado_em or hoje} for f in it.fontes]
    natureza = it.natureza
    aviso = ""
    chave = _chave(it.tipo, it.titulo)
    with sessao() as s:
        c = s.exec(select(Conhecimento).where(Conhecimento.chave == chave)).first()
        novo = c is None
        if novo:
            c = Conhecimento(tipo=it.tipo, titulo=it.titulo, chave=chave)
        else:
            # versão nova só quando o conteúdo muda; dados de acompanhamento (status, testes, usos) não contam
            mudou = c.conteudo != it.conteudo
            if mudou:
                s.add(ConhecimentoVersao(conhecimento_id=c.id, versao=c.versao, conteudo=c.conteudo, dados=c.dados,
                                         fontes=c.fontes))
                c.versao += 1
            antigas = json.loads(c.fontes or "[]")
            urls = {f.get("url") for f in antigas}
            fontes = antigas + [f for f in fontes if f["url"] not in urls or not f["url"]]
        if natureza == "fato" and not any(f.get("url") for f in fontes) and it.tipo in ("fato", "tecnica", "ferramenta"):
            natureza, aviso = "hipotese", "Sem fonte com URL: registrado como hipótese."
        c.conteudo, c.dados = it.conteudo, json.dumps(it.dados, ensure_ascii=False)
        c.fontes, c.natureza = json.dumps(fontes, ensure_ascii=False), natureza
        c.nicho, c.estilo, c.tags = it.nicho, it.estilo, ",".join(it.tags)
        c.origem = it.origem or c.origem
        c.atualizado_em = agora()
        s.add(c)
        s.commit()
        s.refresh(c)
    _indexar(c)
    return {"id": c.id, "versao": c.versao, "novo": novo, "natureza": natureza, **({"aviso": aviso} if aviso else {})}


def para_dict(c: Conhecimento, completo: bool = True) -> dict:
    d = {"id": c.id, "tipo": c.tipo, "titulo": c.titulo, "natureza": c.natureza, "nicho": c.nicho,
         "estilo": c.estilo, "tags": [t for t in c.tags.split(",") if t], "versao": c.versao, "origem": c.origem,
         "fontes": json.loads(c.fontes or "[]"), "atualizado_em": c.atualizado_em.isoformat()}
    if completo:
        d["conteudo"] = c.conteudo
        d["dados"] = json.loads(c.dados or "{}")
    else:
        d["resumo"] = c.conteudo[:280]
    return d


def buscar(consulta: str = "", tipo: str = "", nicho: str = "", limite: int = 20) -> list[dict]:
    _fts()
    termos = [re.sub(r"[^\w]", "", p) for p in consulta.split()]
    termos = [t for t in termos if len(t) > 1]
    with sessao() as s:
        if termos:
            expr = " OR ".join(f'"{t}"*' for t in termos)
            ids = [r[0] for r in s.connection().execute(
                text("SELECT rowid FROM conhecimento_fts WHERE conhecimento_fts MATCH :q ORDER BY rank LIMIT 200"),
                {"q": expr})]
            itens = [s.get(Conhecimento, i) for i in ids]
        else:
            itens = list(s.exec(select(Conhecimento).order_by(Conhecimento.atualizado_em.desc()).limit(200)))
        itens = [c for c in itens if c and (not tipo or c.tipo == tipo) and (not nicho or nicho.lower() in c.nicho.lower())]
        return [para_dict(c, completo=False) for c in itens[:limite]]


def obter(cid: int) -> dict | None:
    with sessao() as s:
        c = s.get(Conhecimento, cid)
        if c is None:
            return None
        d = para_dict(c)
        d["historico"] = [{"versao": v.versao, "quando": v.criada_em.isoformat(), "conteudo": v.conteudo[:400]}
                          for v in s.exec(select(ConhecimentoVersao).where(ConhecimentoVersao.conhecimento_id == cid)
                                          .order_by(ConhecimentoVersao.versao.desc()))]
        return d


def relacoes(nicho: str = "", estilo: str = "") -> dict:
    """O que se sabe de um nicho/estilo, agrupado por tipo (para o agente montar a metodologia)."""
    with sessao() as s:
        q = select(Conhecimento)
        itens = [c for c in s.exec(q) if (not nicho or nicho.lower() in c.nicho.lower())
                 and (not estilo or estilo.lower() in c.estilo.lower())]
    grupos: dict[str, list] = {}
    for c in itens:
        grupos.setdefault(c.tipo, []).append({"id": c.id, "titulo": c.titulo, "natureza": c.natureza})
    return grupos


# ---------- metodologias por nicho ----------

BASE_NICHOS = {
    "terror": {"ritmo": "lento com picos; silêncio antes do susto", "imagem": "baixa luz, contraste alto, névoa, "
               "cores frias ou dessaturadas", "camera": "aproximações lentas, planos fixos longos, tremor leve",
               "audio": "drones graves, ambiência (vento, noite, caverna), efeitos secos; trilha some antes do clímax",
               "estrutura": "gancho com ameaça, escalada de tensão, revelação, final em aberto"},
    "historia": {"ritmo": "médio, narração conduz", "imagem": "mapas, linhas do tempo, ilustrações de época, "
                 "personagens, documentos", "camera": "Ken Burns em ilustrações, travellings", "audio":
                 "orquestral/épico com ambiências de época", "estrutura": "contexto, conflito, virada, consequência"},
    "engenharia": {"ritmo": "médio, explicativo", "imagem": "3D de mecanismos, cortes técnicos, diagramas, gráficos",
                   "camera": "órbitas e aproximações em peças", "audio": "trilha industrial discreta, efeitos mecânicos",
                   "estrutura": "problema, como funciona, por que importa"},
    "curiosidades": {"ritmo": "rápido, troca visual a cada 2–4 s", "imagem": "motion graphics, contadores, "
                     "comparações", "camera": "zoom e cortes rápidos", "audio": "batida marcada, efeitos de "
                     "transição", "estrutura": "pergunta no gancho, pistas, revelação, loop"},
    "entretenimento": {"ritmo": "timing de piada: pausa antes da graça", "imagem": "personagens expressivos, cores "
                       "vivas", "camera": "reações em close", "audio": "efeitos cômicos, música leve",
                       "estrutura": "situação, escalada, quebra de expectativa"},
}


def metodologia_do_nicho(nicho: str) -> dict:
    """Base geral do nicho + tudo o que foi aprendido e registrado para ele."""
    n = unicodedata.normalize("NFKD", nicho.lower()).encode("ascii", "ignore").decode()
    base = next((v for k, v in BASE_NICHOS.items() if k in n), None)
    with sessao() as s:
        aprendidas = [para_dict(c) for c in s.exec(select(Conhecimento).where(Conhecimento.tipo == "metodologia_nicho"))
                      if nicho.lower() in c.nicho.lower() or nicho.lower() in c.titulo.lower()]
    return {"nicho": nicho, "base_geral": base, "aprendido": aprendidas, "relacionado": relacoes(nicho=nicho),
            "aviso": None if aprendidas else "Ainda não há metodologia aprendida para este nicho: estude referências "
                                             "(estudar_referencia) e registre com registrar_conhecimento(tipo="
                                             "'metodologia_nicho')."}


# ---------- tendências ----------

def registrar_tendencia(nome: str, descricao: str = "", nicho: str = "", evidencias: list[str] | None = None,
                        nota: str = "", metricas: dict | None = None) -> dict:
    """Cada chamada é uma observação datada. Uma tendência só fica forte com várias observações e evidências."""
    chave = _chave("tendencia", nome)
    evid = [e for e in (evidencias or []) if e]
    with sessao() as s:
        t = s.exec(select(Tendencia).where(Tendencia.chave == chave)).first()
        if t is None:
            t = Tendencia(nome=nome, chave=chave, descricao=descricao, nicho=nicho)
        obs = json.loads(t.observacoes or "[]")
        obs.append({"data": date.today().isoformat(), "evidencias": evid[:20], "nota": nota[:600],
                    "metricas": metricas or {}})
        t.observacoes = json.dumps(obs[-100:], ensure_ascii=False)
        if descricao:
            t.descricao = descricao
        t.atualizado_em = agora()
        s.add(t)
        s.commit()
        s.refresh(t)
    return {"id": t.id, "observacoes": len(obs), "status": t.status}


def mudar_tendencia(tid: int, status: str, capacidade: str = "", molde_id: int | None = None, demo: str = "") -> dict:
    if status not in ("observada", "em_teste", "validada", "descartada"):
        raise ValueError("status: observada, em_teste, validada ou descartada")
    with sessao() as s:
        t = s.get(Tendencia, tid)
        if t is None:
            raise ValueError("Tendência não encontrada.")
        if status == "validada" and not (demo or t.demo):
            raise ValueError("Para validar, ligue uma demonstração produzida (demo).")
        t.status = status
        t.capacidade = capacidade or t.capacidade
        t.molde_id = molde_id or t.molde_id
        t.demo = demo or t.demo
        t.atualizado_em = agora()
        s.add(t)
        s.commit()
        return {"id": t.id, "status": t.status}


def relatorio_tendencias(nicho: str = "") -> dict:
    with sessao() as s:
        itens = list(s.exec(select(Tendencia).order_by(Tendencia.atualizado_em.desc())))
    saida = []
    for t in itens:
        if nicho and nicho.lower() not in t.nicho.lower():
            continue
        obs = json.loads(t.observacoes or "[]")
        datas = sorted({o["data"] for o in obs})
        evid = {e for o in obs for e in o.get("evidencias", [])}
        forca = "forte" if len(datas) >= 3 and len(evid) >= 5 else ("média" if len(evid) >= 3 else "fraca")
        saida.append({"id": t.id, "nome": t.nome, "nicho": t.nicho, "status": t.status, "descricao": t.descricao,
                      "primeira_vez": datas[0] if datas else None, "ultima_vez": datas[-1] if datas else None,
                      "observacoes": len(obs), "dias_observados": len(datas), "evidencias": len(evid),
                      "forca_da_evidencia": forca, "capacidade": t.capacidade, "molde_id": t.molde_id, "demo": t.demo})
    return {"tendencias": saida,
            "limitacoes": ["Força da evidência = quantidade de observações em dias diferentes e de fontes, não prova "
                           "de desempenho.", "Um vídeo viral sozinho não é tendência."]}
