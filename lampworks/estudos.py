"""Engenharia reversa de referências (4.0).

Um Estudo junta: decomposição quadro a quadro, mapa de áudio, transcrição com tempos, estrutura narrativa
sugerida e uma timeline reconstruída (medida). O agente confirma a timeline olhando os quadros
(registrar_timeline) e escreve a metodologia (como executar cada técnica no LampWorks). Tudo fica salvo
e ligado ao que nasceu do estudo: capacidades, recursos, skills, Molde, produção e comparação.
"""
from __future__ import annotations

import json
import shutil
import threading
from pathlib import Path

from pydantic import BaseModel, Field
from sqlmodel import select

from lampworks import audio_analise, decomposicao, midia
from lampworks.config import pasta_dados
from lampworks.db import Estudo, agora, sessao

EXTENSOES = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
ETAPAS_LAB = [
    ("referencia", "Referência encontrada"),
    ("audiovisual", "Análise audiovisual"),
    ("decomposicao", "Decomposição temporal"),
    ("engenharia", "Engenharia reversa"),
    ("ferramentas", "Pesquisa de ferramentas"),
    ("recursos", "Aquisição de recursos"),
    ("skill", "Desenvolvimento de Skill"),
    ("molde", "Criação de Molde"),
    ("demo", "Produção de demonstração"),
    ("avaliacao", "Avaliação de qualidade"),
]


def pasta_estudos() -> Path:
    p = pasta_dados() / "estudos"
    p.mkdir(parents=True, exist_ok=True)
    return p


# ---------- criar e rodar ----------

def iniciar(caminho: Path, titulo: str = "", origem: str = "", nicho: str = "", copiar: bool = True,
            em_segundo_plano: bool = True) -> int:
    caminho = Path(caminho).expanduser()
    if caminho.suffix.lower() not in EXTENSOES:
        raise ValueError("Formato não suportado. Use MP4, MOV, MKV, WEBM, AVI ou M4V.")
    if not caminho.is_file():
        raise ValueError("Vídeo não encontrado nesse caminho.")
    with sessao() as s:
        e = Estudo(titulo=titulo or caminho.stem, arquivo="", origem=origem, nicho=nicho)
        s.add(e)
        s.commit()
        s.refresh(e)
        eid = e.id
    pasta = pasta_estudos() / f"{eid:05d}"
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"referencia{caminho.suffix.lower()}" if copiar else caminho
    if copiar:
        shutil.copyfile(caminho, destino)
    _atualizar(eid, arquivo=str(destino), pasta=str(pasta))
    if em_segundo_plano:
        threading.Thread(target=executar, args=(eid,), daemon=True).start()
    else:
        executar(eid)
    return eid


def _atualizar(eid: int, **campos) -> None:
    with sessao() as s:
        e = s.get(Estudo, eid)
        for k, v in campos.items():
            setattr(e, k, json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v)
        e.atualizado_em = agora()
        s.add(e)
        s.commit()


def executar(eid: int) -> None:
    e = obter(eid)
    pasta, arquivo = Path(e.pasta), Path(e.arquivo)
    _atualizar(eid, status="estudando", erro="")
    try:
        _atualizar(eid, etapa="Decompondo quadro a quadro")
        dec = decomposicao.decompor(arquivo, pasta)
        cortes = [t["t"] for t in dec["transicoes"] if t["tipo"] != "abre do preto"]
        _atualizar(eid, etapa="Transcrevendo a fala")
        falas, idioma = _transcrever(arquivo)
        _atualizar(eid, etapa="Analisando o áudio")
        aud = audio_analise.analisar(arquivo, pasta, cortes=cortes, falas=falas)
        estrutura = []
        if falas:
            from lampworks import estruturas

            estrutura = estruturas.sugerir_batidas(falas, dec["resumo"]["duracao_s"])
        _atualizar(eid, etapa="Reconstruindo a timeline")
        proposta = timeline_medida(dec, aud, falas)
        (pasta / "audio.json").write_text(json.dumps(aud, ensure_ascii=False, indent=1), encoding="utf-8")
        (pasta / "fala.json").write_text(json.dumps({"idioma": idioma, "trechos": falas or []}, ensure_ascii=False,
                                                    indent=1), encoding="utf-8")
        (pasta / "timeline_medida.json").write_text(json.dumps(proposta, ensure_ascii=False, indent=1),
                                                    encoding="utf-8")
        (pasta / "estrutura.json").write_text(json.dumps(estrutura, ensure_ascii=False, indent=1), encoding="utf-8")
        _atualizar(eid, status="pronto", etapa="Pronto")
    except Exception as ex:  # mostra o erro em vez de travar
        msg = str(ex) if isinstance(ex, (midia.ErroMidia, ValueError)) else f"{type(ex).__name__}: {ex}"
        _atualizar(eid, status="erro", erro=msg, etapa="")


def _transcrever(arquivo: Path) -> tuple[list[dict] | None, str | None]:
    try:
        from lampworks import estruturas

        t = estruturas.transcrever_com_tempos(arquivo)
        return t["trechos"], t["idioma"]
    except Exception:  # sem modelo de transcrição: segue sem a fala
        return None, None


def timeline_medida(dec: dict, aud: dict, falas: list[dict] | None) -> list[dict]:
    """Uma linha por plano: tempo, transição de entrada, câmera, movimento, texto, cor, áudio no trecho."""
    segs = aud.get("segmentos") or []
    linhas = []
    transicoes = {round(t["t"], 2): t for t in dec["transicoes"]}
    for p in dec["planos"]:
        ini, fim = p["inicio_s"], p["fim_s"]
        trecho = [s for s in segs if ini - 1 <= s["t"] < fim] or segs[:1]
        entrada = transicoes.get(round(ini, 2))
        fala = [f["texto"] for f in (falas or []) if f["ini"] < fim and f["fim"] > ini]
        linhas.append({
            "inicio_s": ini, "fim_s": fim,
            "entrada": entrada["tipo"] if entrada else ("início" if ini == 0 else "corte seco"),
            "camera": p["movimento"]["camera"], "movimento_interno": p["movimento"]["movimento_interno"],
            "texto_na_tela": [t["texto"] for t in (p.get("texto_ocr") or [])][:4],
            "paleta": p["paleta"][:3], "luz": p["luz"],
            "tensao_audio": round(max([s.get("tensao", 0) for s in trecho] or [0]), 2),
            "efeitos_no_trecho": [x["t"] for x in aud.get("efeitos_provaveis", []) if ini <= x["t"] < fim][:5],
            "fala": " ".join(fala)[:240],
            "hipotese_tecnica": p["hipotese"],
        })
    return linhas


# ---------- leitura ----------

def obter(eid: int) -> Estudo | None:
    with sessao() as s:
        return s.get(Estudo, eid)


def listar(limite: int = 50) -> list[Estudo]:
    with sessao() as s:
        return list(s.exec(select(Estudo).order_by(Estudo.id.desc()).limit(limite)))


def _ler_json(pasta: Path, nome: str, padrao):
    arq = pasta / nome
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else padrao


def detalhes(eid: int, completo: bool = False) -> dict:
    e = obter(eid)
    if e is None:
        raise ValueError("Estudo não encontrado.")
    pasta = Path(e.pasta) if e.pasta else None
    base = {"id": e.id, "titulo": e.titulo, "origem": e.origem, "nicho": e.nicho, "status": e.status,
            "etapa": e.etapa, "erro": e.erro, "arquivo": e.arquivo,
            "timeline_confirmada": json.loads(e.timeline or "[]"),
            "metodologia": json.loads(e.metodologia or "{}"),
            "capacidades": json.loads(e.capacidades or "[]"), "recursos": json.loads(e.recursos or "[]"),
            "skills": json.loads(e.skills or "[]"), "molde_id": e.molde_id, "producao_id": e.producao_id,
            "comparacao": json.loads(e.comparacao or "{}"), "progresso": progresso(e)}
    if e.status != "pronto" or pasta is None:
        return base
    dec = _ler_json(pasta, "decomposicao.json", {})
    aud = _ler_json(pasta, "audio.json", {})
    base.update({
        "visual": dec.get("resumo", {}),
        "audio": {k: aud.get(k) for k in ("tem_audio", "bpm", "bpm_confianca", "ataques_por_s", "volume_medio_db",
                                          "faixa_dinamica_db", "mudancas_musicais_s", "subidas_de_tensao_s",
                                          "sincronia", "hipoteses", "fala_pct", "espectrograma")},
        "efeitos_provaveis": (aud.get("efeitos_provaveis") or [])[:30],
        "estrutura_sugerida": _ler_json(pasta, "estrutura.json", []),
        "timeline_medida": _ler_json(pasta, "timeline_medida.json", []),
        "quadros": dec.get("quadros", []), "folha_quadros": dec.get("folha"),
        "transicoes": dec.get("transicoes", []),
    })
    if completo:
        base["planos"] = dec.get("planos", [])
        base["fala"] = _ler_json(pasta, "fala.json", {})
    return base


def perfil(eid: int) -> dict:
    """Números que definem a linguagem da referência (usados no reference-lock e na comparação)."""
    e = obter(eid)
    if e is None or e.status != "pronto":
        raise ValueError("Estudo não encontrado ou ainda não pronto.")
    pasta = Path(e.pasta)
    return perfil_de(_ler_json(pasta, "decomposicao.json", {}), _ler_json(pasta, "audio.json", {}))


def perfil_de(dec: dict, aud: dict) -> dict:
    r = dec.get("resumo", {})
    total = sum(r.get("transicoes", {}).values()) or 1
    cam_total = sum(r.get("camera_por_tempo_s", {}).values()) or 1
    return {
        "duracao_media_plano_s": r.get("duracao_media_plano_s"),
        "planos_por_minuto": r.get("planos_por_minuto"),
        "transicoes_pct": {k: round(100 * v / total, 1) for k, v in r.get("transicoes", {}).items()},
        "camera_pct": {k: round(100 * v / cam_total, 1) for k, v in r.get("camera_por_tempo_s", {}).items()},
        "movimento_interno": r.get("movimento_interno_medio"),
        "texto_na_tela_pct": r.get("texto_na_tela_pct"),
        "luz": r.get("luz_media"), "saturacao": r.get("saturacao_media"), "densidade": r.get("densidade_media"),
        "contraste": r.get("contraste_medio"), "temperatura": r.get("temperatura_media"),
        "curva_pct": {k: round(100 * v / (sum(r.get("curva_por_tempo_s", {}).values()) or 1), 1)
                      for k, v in r.get("curva_por_tempo_s", {}).items()},
        "suavidade": r.get("suavidade_media"),
        "paleta": r.get("paleta_geral", []),
        "legenda_queimada": (r.get("tipografia") or {}).get("legenda_queimada_provavel"),
        "caixa_alta_pct": (r.get("tipografia") or {}).get("caixa_alta_pct"),
        "bpm": aud.get("bpm") if (aud.get("bpm_confianca") or 0) >= 0.3 else None,
        "volume_medio_db": aud.get("volume_medio_db"), "faixa_dinamica_db": aud.get("faixa_dinamica_db"),
        "ataques_por_s": aud.get("ataques_por_s"),
        "sincronia": (aud.get("sincronia") or {}).get("conclusao"),
    }


# ---------- o que o agente registra ----------

class Segmento(BaseModel):
    inicio_s: float = Field(ge=0)
    fim_s: float = Field(ge=0)
    elemento: str = Field(min_length=1, max_length=200, description="o que aparece (ex.: personagem andando)")
    tecnica: str = Field(min_length=1, max_length=200, description="como parece ter sido feito")
    evidencia: str = Field("", max_length=400, description="quadros/medidas que sustentam (ex.: q_004 12.5 s)")
    confianca: str = Field("media", pattern="^(alta|media|baixa)$")


class Tecnica(BaseModel):
    nome: str = Field(min_length=1, max_length=120)
    onde: str = Field("", max_length=200, description="trechos da referência onde aparece")
    como_executar: str = Field(min_length=1, max_length=800, description="motor/capacidade do LampWorks e parâmetros")
    capacidade: str = Field("", max_length=80, description="slug da capacidade (nativa ou plugin)")
    disponivel: bool = Field(False, description="já existe capacidade validada para isso?")
    ferramentas_pesquisadas: list[str] = Field(default_factory=list)


class Metodologia(BaseModel):
    resumo: str = Field(min_length=1, max_length=1500)
    tecnicas: list[Tecnica] = Field(min_length=1, max_length=40)
    narrativa: str = Field("", max_length=1000)
    audio: str = Field("", max_length=1000)
    lacunas: list[str] = Field(default_factory=list, description="o que ainda não dá para fazer e por quê")


def registrar_timeline(eid: int, segmentos: list[dict]) -> dict:
    validos = [Segmento.model_validate(s).model_dump() for s in segmentos]
    if not validos:
        raise ValueError("Mande pelo menos um segmento.")
    _atualizar(eid, timeline=validos)
    return {"id": eid, "segmentos": len(validos)}


def registrar_metodologia(eid: int, metodologia: dict) -> dict:
    m = Metodologia.model_validate(metodologia).model_dump()
    _atualizar(eid, metodologia=m)
    return {"id": eid, "tecnicas": len(m["tecnicas"]),
            "faltando": [t["nome"] for t in m["tecnicas"] if not t["disponivel"]]}


def ligar(eid: int, **itens) -> None:
    """Liga ao estudo o que nasceu dele: capacidades, recursos, skills (listas) e molde/produção (ids)."""
    e = obter(eid)
    if e is None:
        raise ValueError("Estudo não encontrado.")
    mudancas = {}
    for campo in ("capacidades", "recursos", "skills"):
        if campo in itens and itens[campo] is not None:
            atual = json.loads(getattr(e, campo) or "[]")
            for v in itens[campo] if isinstance(itens[campo], list) else [itens[campo]]:
                if v not in atual:
                    atual.append(v)
            mudancas[campo] = atual
    for campo in ("molde_id", "producao_id"):
        if itens.get(campo) is not None:
            mudancas[campo] = itens[campo]
    if "comparacao" in itens:
        mudancas["comparacao"] = itens["comparacao"]
    if mudancas:
        _atualizar(eid, **mudancas)


# ---------- progresso real (nada aparece concluído sem registro) ----------

def progresso(e: Estudo) -> list[dict]:
    from lampworks.db import Conhecimento

    pasta = Path(e.pasta) if e.pasta else None
    metodologia = json.loads(e.metodologia or "{}")
    with sessao() as s:
        pesquisas = s.exec(select(Conhecimento).where(Conhecimento.tipo == "ferramenta",
                                                      Conhecimento.origem == f"estudo {e.id}")).first()
    producao_ok = False
    if e.producao_id:
        from lampworks import producao

        p = producao.obter(e.producao_id)
        producao_ok = bool(p and p.status == "pronto")
    feito = {
        "referencia": bool(e.arquivo),
        "audiovisual": bool(pasta and (pasta / "audio.json").exists()),
        "decomposicao": bool(pasta and (pasta / "decomposicao.json").exists()),
        "engenharia": bool(metodologia.get("tecnicas")),
        "ferramentas": bool(pesquisas) or any(t.get("ferramentas_pesquisadas") for t in metodologia.get("tecnicas", [])),
        "recursos": bool(json.loads(e.recursos or "[]")) or bool(json.loads(e.capacidades or "[]")),
        "skill": bool(json.loads(e.skills or "[]")),
        "molde": bool(e.molde_id),
        "demo": producao_ok,
        "avaliacao": bool(json.loads(e.comparacao or "{}")),
    }
    return [{"etapa": nome, "chave": k, "feito": feito[k]} for k, nome in ETAPAS_LAB]


