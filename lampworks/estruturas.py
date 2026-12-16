"""Viral Structure Learning: estruturas narrativas aprendidas de vídeos de referência.

O LampWorks transcreve o vídeo com marcas de tempo e sugere as batidas (gancho, contexto,
virada, revelação, fechamento) por pistas do próprio texto. O agente (Claude) confere, ajusta
e salva a estrutura com nome. Depois, instrucoes_roteiro(estrutura_id=...) faz o roteiro novo
seguir a mesma progressão, com conteúdo original.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from pydantic import BaseModel, Field
from sqlmodel import col, select

from lampworks import midia
from lampworks.db import EstruturaNarrativa, sessao

PERGUNTA = re.compile(r"\?|\b(por que|porque|como|o que|será|você sabia|imagine|e se)\b", re.I)
VIRADA = re.compile(r"\b(mas|porém|só que|até que|de repente|então|no entanto|acontece que)\b", re.I)
REVELA = re.compile(r"\b(na verdade|o segredo|descobriu|descobriram|a resposta|o motivo|foi aí|revel)\w*", re.I)
FECHO = re.compile(r"\b(inscreva|curta|comente|siga|até a próxima|e você|agora você)\b", re.I)


class Batida(BaseModel):
    nome: str = Field(max_length=40)
    inicio_pct: float = Field(ge=0, le=100)
    fim_pct: float = Field(ge=0, le=100)
    objetivo: str = Field("", max_length=300)
    tecnica: str = Field("", max_length=300, description="como prende: pergunta aberta, número forte, contraste...")


def transcrever_com_tempos(caminho: Path) -> dict:
    """Trechos falados com início e fim (faster-whisper)."""
    from faster_whisper import WhisperModel

    from lampworks.config import ler_chave, pasta_dados

    modelo = WhisperModel(ler_chave("LAMPWORKS_WHISPER_MODELO") or "base", device="cpu", compute_type="int8",
                          download_root=str(pasta_dados() / "modelos"))
    segmentos, info = modelo.transcribe(midia.audio_16k(caminho), vad_filter=True)
    trechos = [{"ini": round(s.start, 2), "fim": round(s.end, 2), "texto": s.text.strip()} for s in segmentos]
    return {"idioma": info.language, "duracao": round(info.duration, 2), "trechos": trechos}


SEM_FALA = re.compile(r"^[\[(♪]*\s*(music|música|musica|aplausos|applause|silêncio|risos)?\s*[\])♪.]*$", re.I)


def sugerir_batidas(trechos: list[dict], duracao: float) -> list[dict]:
    """Primeira proposta de estrutura, por pistas do texto. O agente refina."""
    trechos = [t for t in trechos if not SEM_FALA.match(t.get("texto", "").strip())]
    palavras = sum(len(t["texto"].split()) for t in trechos)
    if not trechos or duracao <= 0 or palavras < max(4, duracao / 6):
        return []  # sem narração (só música, ou o Whisper "ouviu" uma palavra solta na trilha)

    def pct(t):
        return round(100 * t / duracao, 1)

    limite = max(8.0, duracao * 0.12)
    gancho_fim = max([t["fim"] for t in trechos if t["fim"] <= limite] or [trechos[0]["fim"]])
    viradas = [t for t in trechos if VIRADA.search(t["texto"]) and t["ini"] >= gancho_fim]
    revelacoes = [t for t in trechos if REVELA.search(t["texto"])]
    fecho = next((t for t in trechos if FECHO.search(t["texto"]) and t["ini"] > duracao * 0.6), None)
    fim_corpo = fecho["ini"] if fecho else duracao * 0.9
    gancho_fim = min(gancho_fim, fim_corpo * 0.5)
    batidas = [{"nome": "gancho", "inicio_pct": 0, "fim_pct": pct(gancho_fim),
                "objetivo": "prender nos primeiros segundos",
                "tecnica": "pergunta aberta" if PERGUNTA.search(trechos[0]["texto"]) else "afirmação forte",
                "exemplo": trechos[0]["texto"][:160]}]
    ini = gancho_fim
    if viradas:
        v = viradas[0]
        batidas.append({"nome": "contexto", "inicio_pct": pct(ini), "fim_pct": pct(v["ini"]),
                        "objetivo": "dar o cenário e o que está em jogo", "tecnica": "fatos curtos em sequência"})
        ini = v["ini"]
        prox_rev = next((r for r in revelacoes if r["ini"] > v["ini"]), None)
        fim_virada = min(fim_corpo, prox_rev["ini"] if prox_rev else v["fim"] + duracao * 0.2)
        batidas.append({"nome": "virada", "inicio_pct": pct(ini), "fim_pct": pct(fim_virada),
                        "objetivo": "quebrar a expectativa", "tecnica": "contraste ('mas', 'até que')",
                        "exemplo": v["texto"][:160]})
        ini = fim_virada
    rev = next((r for r in revelacoes if r["ini"] >= ini), None)
    if rev:
        if rev["ini"] > ini:
            batidas.append({"nome": "desenvolvimento", "inicio_pct": pct(ini), "fim_pct": pct(rev["ini"]),
                            "objetivo": "aumentar a curiosidade até a resposta", "tecnica": "pistas e perguntas"})
        batidas.append({"nome": "revelação", "inicio_pct": pct(rev["ini"]), "fim_pct": pct(fim_corpo),
                        "objetivo": "entregar a resposta prometida no gancho", "tecnica": "resposta clara",
                        "exemplo": rev["texto"][:160]})
    else:
        batidas.append({"nome": "desenvolvimento", "inicio_pct": pct(ini), "fim_pct": pct(fim_corpo),
                        "objetivo": "entregar o conteúdo prometido", "tecnica": "um fato por cena"})
    batidas.append({"nome": "fechamento", "inicio_pct": pct(fim_corpo), "fim_pct": 100,
                    "objetivo": "fechar o ciclo e chamar para a ação" if fecho else "fechar o ciclo",
                    "tecnica": "loop com o começo ou chamada para ação", "exemplo": (fecho or trechos[-1])["texto"][:160]})
    # cada batida começa onde a anterior terminou e nenhuma fica com tamanho zero
    limpas, ini = [], 0.0
    for b in batidas:
        b["inicio_pct"] = max(b["inicio_pct"], ini)
        b["fim_pct"] = min(max(b["fim_pct"], b["inicio_pct"]), 100)
        if b["fim_pct"] - b["inicio_pct"] >= 1 or b["nome"] == "fechamento":
            limpas.append(b)
            ini = b["fim_pct"]
    batidas = limpas
    perguntas = sum(1 for t in trechos if PERGUNTA.search(t["texto"]))
    for b in batidas:
        b["perguntas_no_video"] = perguntas
    return batidas


def salvar(nome: str, batidas: list[dict], descricao: str = "", fontes: list | None = None) -> EstruturaNarrativa:
    validas = [Batida.model_validate(b).model_dump() for b in batidas]
    if not validas:
        raise ValueError("A estrutura precisa de pelo menos uma batida.")
    if validas[0]["inicio_pct"] != 0 or validas[-1]["fim_pct"] != 100:
        raise ValueError("As batidas precisam começar em 0% e terminar em 100%.")
    e = EstruturaNarrativa(nome=nome.strip()[:80], descricao=descricao[:500], batidas=json.dumps(validas, ensure_ascii=False),
                           fontes=json.dumps(fontes or [], ensure_ascii=False))
    with sessao() as s:
        s.add(e)
        s.commit()
        s.refresh(e)
    return e


def listar() -> list[dict]:
    with sessao() as s:
        return [para_dict(e) for e in s.exec(select(EstruturaNarrativa).order_by(col(EstruturaNarrativa.id).desc()))]


def obter(eid: int) -> dict | None:
    with sessao() as s:
        e = s.get(EstruturaNarrativa, eid)
    return para_dict(e) if e else None


def para_dict(e: EstruturaNarrativa) -> dict:
    return {"id": e.id, "nome": e.nome, "descricao": e.descricao, "batidas": json.loads(e.batidas),
            "fontes": json.loads(e.fontes)}


def como_regras(estrutura: dict, duracao_s: int) -> str:
    """Texto para o roteiro seguir a estrutura no tamanho do vídeo novo."""
    linhas = [f"Siga a estrutura '{estrutura['nome']}':"]
    for b in estrutura["batidas"]:
        ini, fim = duracao_s * b["inicio_pct"] / 100, duracao_s * b["fim_pct"] / 100
        linhas.append(f"- {b['nome']} ({ini:.0f}–{fim:.0f} s): {b['objetivo']}" + (f" Técnica: {b['tecnica']}." if b.get("tecnica") else ""))
    linhas.append("Use a mesma progressão com conteúdo 100% original; não copie frases da referência.")
    return "\n".join(linhas)
