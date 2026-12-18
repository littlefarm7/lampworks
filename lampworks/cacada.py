"""5.2 — Caçada em uma frase: "caça 15 ideias do nicho cuidado de gatos em inglês com outlier alto".

Entende quantidade, nicho, idioma, outlier mínimo, faixa de inscritos, formato e idade. Roda em segundo
plano com 5 etapas visíveis (pedido recebido → buscando vídeos → verificando outliers → escolhendo os
melhores → carregando na página) e guarda o resultado como caçada salva, com nome e data.
"""

from __future__ import annotations

import asyncio
import json
import re
import threading
import unicodedata
from datetime import datetime

from sqlmodel import col, select

from lampworks import ideias
from lampworks.db import Cacada, CanalYT, VideoYT, agora, como_utc, sessao

ETAPAS = ["Pedido recebido", "Buscando vídeos", "Verificando outliers", "Escolhendo os melhores",
          "Carregando na página"]

IDIOMAS_FALA = {
    "ingles": "en", "english": "en", "gringo": "en", "gringos": "en", "eua": "en",
    "espanhol": "es", "spanish": "es", "latino": "es",
    "portugues": "pt", "pt-br": "pt", "brasil": "pt", "brasileiro": "pt", "brasileiros": "pt",
    "japones": "ja", "frances": "fr", "alemao": "de", "italiano": "it", "coreano": "ko", "hindi": "hi",
    "russo": "ru", "arabe": "ar", "turco": "tr", "indonesio": "id",
}
NOMES_IDIOMA = {"pt": "português", "en": "inglês", "es": "espanhol", "ja": "japonês", "fr": "francês",
                "de": "alemão", "it": "italiano", "ko": "coreano", "hi": "hindi", "ru": "russo", "ar": "árabe",
                "tr": "turco", "id": "indonésio"}
OUTLIER_PALAVRA = {"altissimo": 30.0, "muito alto": 20.0, "alto": 10.0, "medio": 5.0, "baixo": 3.0}
POR_CANAL = 2  # no máximo 2 vídeos do mesmo canal (variedade)

_tarefas: dict[int, threading.Thread] = {}


def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def _numero(txt: str, mult: str = "") -> int:
    n = float(txt.replace(".", "").replace(",", ".")) if txt.count(".") and not txt.count(",") and \
        len(txt.split(".")[-1]) == 3 else float(txt.replace(",", "."))
    m = (mult or "").strip()
    if m in ("mil", "k"):
        n *= 1_000
    elif m.startswith(("milh", "m")):
        n *= 1_000_000
    return int(n)


def entender(pedido: str) -> dict:
    """Frase → filtros. Nada é inventado: o que a frase não diz fica no padrão."""
    bruto = " ".join((pedido or "").split())
    t = _sem_acento(bruto.lower())
    f: dict = {"pedido": bruto, "quantidade": 15, "idioma": "pt", "outlier_min": ideias.MULTIPLICADOR_MINIMO,
               "min_inscritos": 0, "max_inscritos": 0, "formato": "todos", "max_dias": 0, "nicho": ""}

    m = re.search(r"\b(\d{1,3})\s*(?:ideias?|videos?|outliers?|titulos?)\b", t)
    if m:
        f["quantidade"] = max(1, min(60, int(m.group(1))))

    for palavra, cod in IDIOMAS_FALA.items():
        if re.search(rf"\b{re.escape(palavra)}\b", t):
            f["idioma"] = cod
            break

    m = re.search(r"outliers?\s*(?:de|acima de|minimo de|>=?|maior que)?\s*(\d+(?:[.,]\d+)?)\s*x", t)
    if m:
        f["outlier_min"] = max(1.0, float(m.group(1).replace(",", ".")))
    else:
        for palavra, valor in OUTLIER_PALAVRA.items():
            if re.search(rf"outliers?\s+{palavra}\b", t):
                f["outlier_min"] = valor
                break

    num = r"(\d+(?:[.,]\d+)?)\s*(mil|k|milhoes|milhao|mi|m)?\s*(?:de\s+)?inscritos"
    m = re.search(rf"(?:ate|no maximo|menos de|abaixo de|<=?)\s*{num}", t)
    if m:
        f["max_inscritos"] = _numero(m.group(1), m.group(2) or "")
    m = re.search(rf"(?:mais de|acima de|pelo menos|no minimo|>=?)\s*{num}", t)
    if m:
        f["min_inscritos"] = _numero(m.group(1), m.group(2) or "")

    if re.search(r"\bshorts?\b", t):
        f["formato"] = "shorts"
    elif re.search(r"\b(longos?|videos longos|longform)\b", t):
        f["formato"] = "longos"

    m = re.search(r"(?:ultimos?|ultimas?|dos ultimos)\s*(\d{1,3})\s*(dias?|semanas?|mes(?:es)?|anos?)", t)
    if m:
        n, u = int(m.group(1)), m.group(2)
        f["max_dias"] = n * (1 if u.startswith("dia") else 7 if u.startswith("semana")
                             else 30 if u.startswith("mes") else 365)

    f["nicho"] = _nicho(bruto)
    return f


def _nicho(bruto: str) -> str:
    """O assunto: depois de 'nicho'/'sobre'/'de', antes dos filtros."""
    t = bruto
    m = re.search(r"\b(?:nicho|sobre|tema|assunto)\s+(?:de\s+|do\s+|da\s+|dos\s+|das\s+)?(.+)", t, re.I)
    resto = m.group(1) if m else re.sub(
        r"^\s*(?:ca[cç]a(?:r)?|busca(?:r)?|procura(?:r)?|ache|acha(?:r)?|me\s+d[aê]|d[aê])\s+", "", t, flags=re.I)
    resto = re.sub(r"^\s*(?:\d{1,3}\s*)?(?:ideias?|v[ií]deos?|outliers?|t[ií]tulos?)\s*(?:de|do|da|sobre)?\s*", "",
                   resto, flags=re.I)
    corte = re.split(
        r"\s+(?:em|no idioma|com outliers?|com|de canais|de at[eé]|at[eé]|dos [uú]ltimos|nos [uú]ltimos|"
        r"s[oó]\s+shorts?|que|para|pra)\b|[,;.]", resto, maxsplit=1, flags=re.I)[0]
    return " ".join(corte.split())[:120]


# ---------- rodar ----------

def _salvar(cid: int, **campos) -> Cacada:
    with sessao() as s:
        c = s.get(Cacada, cid)
        for k, v in campos.items():
            setattr(c, k, v)
        s.add(c)
        s.commit()
        s.refresh(c)
        return c


def _cancelada(cid: int) -> bool:
    with sessao() as s:
        c = s.get(Cacada, cid)
        return c is None or c.estado == "cancelada"


def pedir(pedido: str, em_segundo_plano: bool = True) -> Cacada:
    """Registra a caçada e começa. Devolve na hora (a página acompanha pela barrinha)."""
    f = entender(pedido)
    if not f["nicho"]:
        raise ValueError("Diga o nicho. Ex.: \"caça 15 ideias do nicho cuidado de gatos em inglês com outlier alto\".")
    nome = f"{f['nicho'][:1].upper()}{f['nicho'][1:40]} {agora().strftime('%d/%m')}"
    with sessao() as s:
        c = Cacada(pedido=f["pedido"], nome=nome, filtros=json.dumps(f, ensure_ascii=False), etapa=1,
                   estado="cacando", texto="Pedido recebido")
        s.add(c)
        s.commit()
        s.refresh(c)
    if em_segundo_plano:
        th = threading.Thread(target=executar, args=(c.id,), daemon=True, name=f"cacada-{c.id}")
        _tarefas[c.id] = th
        th.start()
    else:
        executar(c.id)
    return obter(c.id)


def executar(cid: int) -> None:
    try:
        _executar(cid)
    except (ideias.SemChave, ideias.CotaEsgotada, ideias.ErroYouTube, ValueError) as e:
        _salvar(cid, estado="erro", erro=str(e), texto=str(e), terminada_em=agora())
    except Exception as e:  # nunca deixa a barrinha presa
        _salvar(cid, estado="erro", erro=f"Falhou: {e}", texto="Falhou", terminada_em=agora())


def _executar(cid: int) -> None:
    with sessao() as s:
        f = json.loads(s.get(Cacada, cid).filtros)
    _salvar(cid, etapa=2, texto=f"Buscando vídeos de \"{f['nicho']}\" em {NOMES_IDIOMA.get(f['idioma'], f['idioma'])}")
    r = asyncio.run(ideias.cacar(f["nicho"], f["idioma"] if f["idioma"] in ideias.IDIOMAS else "pt",
                                 f["formato"], limite=300))
    if _cancelada(cid):
        return
    _salvar(cid, etapa=3, texto=f"Verificando outliers de {r.canais} canais")
    candidatos = [v for v in r.videos if _passa(v, f)]
    if _cancelada(cid):
        return
    _salvar(cid, etapa=4, texto=f"Escolhendo os melhores entre {len(candidatos)}")
    escolhidos, por_canal = [], {}
    for v in sorted(candidatos, key=lambda v: -v["multiplicador"]):
        if por_canal.get(v["canal_id"], 0) >= POR_CANAL:
            continue
        por_canal[v["canal_id"]] = por_canal.get(v["canal_id"], 0) + 1
        escolhidos.append(v["id"])
        if len(escolhidos) >= f["quantidade"]:
            break
    if _cancelada(cid):
        return
    _salvar(cid, etapa=5, texto="Carregando na página")
    falta = f["quantidade"] - len(escolhidos)
    texto = (f"{len(escolhidos)} ideias" + (f" (pedidas {f['quantidade']}: o filtro deixou só essas)" if falta > 0 else ""))
    _salvar(cid, estado="pronta", video_ids=json.dumps(escolhidos), texto=texto, terminada_em=agora())


def _passa(v: dict, f: dict) -> bool:
    if v["multiplicador"] < f["outlier_min"]:
        return False
    if f["max_inscritos"] and v["inscritos"] > f["max_inscritos"]:
        return False
    if f["min_inscritos"] and v["inscritos"] < f["min_inscritos"]:
        return False
    if f["max_dias"] and v["idade_dias"] > f["max_dias"]:
        return False
    return True


# ---------- ler ----------

def obter(cid: int) -> Cacada | None:
    with sessao() as s:
        return s.get(Cacada, cid)


def listar(limite: int = 40) -> list[Cacada]:
    with sessao() as s:
        return list(s.exec(select(Cacada).where(Cacada.estado != "cancelada")
                           .order_by(col(Cacada.criada_em).desc()).limit(limite)))


def cancelar(cid: int) -> None:
    _salvar(cid, estado="cancelada", texto="Cancelada", terminada_em=agora())


def excluir(cid: int) -> None:
    with sessao() as s:
        c = s.get(Cacada, cid)
        if c:
            s.delete(c)
            s.commit()


def em_andamento() -> Cacada | None:
    with sessao() as s:
        return s.exec(select(Cacada).where(Cacada.estado == "cacando").order_by(col(Cacada.criada_em).desc())).first()


def progresso(c: Cacada) -> dict:
    inicio = como_utc(c.criada_em)
    fim = como_utc(c.terminada_em) if c.terminada_em else agora()
    seg = max(0, int((fim - inicio).total_seconds()))
    return {"id": c.id, "pedido": c.pedido, "nome": c.nome, "etapa": c.etapa, "estado": c.estado,
            "texto": c.texto, "erro": c.erro, "etapas": ETAPAS, "tempo": f"{seg // 60}:{seg % 60:02d}",
            "porcentagem": 100 if c.estado == "pronta" else min(96, c.etapa * 20 - 10),
            "quantidade": len(json.loads(c.video_ids or "[]"))}


def videos(c: Cacada, ordem: str = "outlier") -> list[dict]:
    """Cartões da caçada (mesmo formato dos cartões da aba Ideias)."""
    ids = json.loads(c.video_ids or "[]")
    if not ids:
        return []
    momento = agora()
    with sessao() as s:
        vs = {v.id: v for v in s.exec(select(VideoYT).where(col(VideoYT.id).in_(ids)))}
        canais = {k.id: k for k in s.exec(select(CanalYT).where(col(CanalYT.id).in_({v.canal_id for v in vs.values()})))}
    cards = [ideias._card(vs[i], canais.get(vs[i].canal_id), momento) for i in ids if i in vs]
    chave = {"outlier": lambda v: -v["multiplicador"], "views": lambda v: -v["views"],
             "recentes": lambda v: v["idade_dias"], "menores": lambda v: v["inscritos"]}.get(ordem)
    return sorted(cards, key=chave) if chave else cards


def quando(dt: datetime | None) -> str:
    return como_utc(dt).strftime("%d/%m") if dt else ""
