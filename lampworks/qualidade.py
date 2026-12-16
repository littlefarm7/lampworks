"""Reference-lock e controle de qualidade por dimensão (4.0).

- comparar: decompõe o vídeo produzido do mesmo jeito que a referência e mede a distância em cada dimensão
  (ritmo, transições, câmera, movimento, cor, luz, tipografia, áudio). Gera uma imagem lado a lado. A nota de
  fidelidade é medida, nunca 100% "por declaração".
- qa_tecnico: notas por dimensão tiradas da checagem real (integridade, áudio, ritmo, movimento, variedade...).
- avaliar: a avaliação do diretor com notas por dimensão e cada problema com causa, agente responsável e tipo
  (limitação técnica, limitação do modelo ou direção criativa).
"""
from __future__ import annotations

from pathlib import Path

from lampworks import audio_analise, decomposicao, estudos

DIMENSOES = ("direcao_de_arte", "animacao", "naturalidade_dos_movimentos", "modelos_3d", "composicao", "iluminacao",
             "texturas", "continuidade", "edicao", "sincronia_musical", "sound_design", "narrativa", "acabamento",
             "integridade_tecnica")
TIPOS_PROBLEMA = ("limitacao_tecnica", "limitacao_do_modelo", "direcao_criativa")
AGENTE_DA_DIMENSAO = {"direcao_de_arte": "Creative Director", "animacao": "Animation Agents",
                      "naturalidade_dos_movimentos": "Animation Agents", "modelos_3d": "3D Artist Agent",
                      "composicao": "Storyboard Agent", "iluminacao": "3D Artist Agent", "texturas": "Asset Acquisition Agent",
                      "continuidade": "Video Editor Agent", "edicao": "Video Editor Agent",
                      "sincronia_musical": "Audio Director", "sound_design": "Audio Director",
                      "narrativa": "Script Agent", "acabamento": "Video Editor Agent",
                      "integridade_tecnica": "Quality Control Agent"}


def _razao(a, b) -> float | None:
    if a is None or b is None:
        return None
    a, b = abs(float(a)), abs(float(b))
    if max(a, b) < 1e-9:
        return 100.0
    return round(100 * min(a, b) / max(a, b), 1)


def _dist_pct(a: dict, b: dict) -> float:
    chaves = set(a) | set(b)
    l1 = sum(abs(a.get(k, 0) - b.get(k, 0)) for k in chaves)
    return round(max(0.0, 100 - l1 / 2), 1)


def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _paleta(a: list[str], b: list[str]) -> float | None:
    if not a or not b:
        return None
    dist = []
    for c in a[:5]:
        r = _rgb(c)
        dist.append(min(sum((x - y) ** 2 for x, y in zip(r, _rgb(d))) ** 0.5 for d in b[:5]))
    media = sum(dist) / len(dist)
    return round(max(0.0, 100 - media / 2.2), 1)


def _diff(a, b, escala: float) -> float | None:
    if a is None or b is None:
        return None
    return round(max(0.0, 100 - abs(float(a) - float(b)) * escala), 1)


def notas_de_perfil(ref: dict, res: dict) -> dict:
    d = {
        "ritmo_de_edicao": _razao(ref.get("duracao_media_plano_s"), res.get("duracao_media_plano_s")),
        "tipos_de_transicao": _dist_pct(ref.get("transicoes_pct") or {}, res.get("transicoes_pct") or {}),
        "movimentos_de_camera": _dist_pct(ref.get("camera_pct") or {}, res.get("camera_pct") or {}),
        "movimento_interno": _razao(max(ref.get("movimento_interno") or 0, 0.002), max(res.get("movimento_interno") or 0, 0.002)),
        "paleta": _paleta(ref.get("paleta") or [], res.get("paleta") or []),
        "luz": _diff(ref.get("luz"), res.get("luz"), 250),
        "saturacao": _diff(ref.get("saturacao"), res.get("saturacao"), 250),
        "densidade_visual": _razao(ref.get("densidade"), res.get("densidade")),
        "texto_na_tela": _diff(ref.get("texto_na_tela_pct"), res.get("texto_na_tela_pct"), 1),
        "volume": _diff(ref.get("volume_medio_db"), res.get("volume_medio_db"), 6),
        "dinamica_do_audio": _diff(ref.get("faixa_dinamica_db"), res.get("faixa_dinamica_db"), 4),
        "andamento_bpm": _razao(ref.get("bpm"), res.get("bpm")) if ref.get("bpm") and res.get("bpm") else None,
        "sincronia_corte_audio": (100.0 if ref.get("sincronia") == res.get("sincronia") else 40.0)
        if ref.get("sincronia") and res.get("sincronia") else None,
    }
    if ref.get("legenda_queimada") is not None and res.get("legenda_queimada") is not None:
        d["legenda"] = 100.0 if ref["legenda_queimada"] == res["legenda_queimada"] else 30.0
    return d


SUGESTOES = {
    "ritmo_de_edicao": "ajuste ritmo_cena_s no Molde ou divida cenas em planos",
    "tipos_de_transicao": "troque o estilo de edição (transições) do Molde",
    "movimentos_de_camera": "use as câmeras/planos da referência nas cenas (camera e planos.movimento)",
    "movimento_interno": "mais (ou menos) elementos animados por cena: entradas, movimentos, personagens, partículas",
    "paleta": "use a paleta medida da referência no Molde e nas artes",
    "luz": "ajuste o look/brilho do Molde",
    "saturacao": "ajuste o look (desbotado, alto contraste...)",
    "densidade_visual": "mais ou menos elementos por quadro",
    "texto_na_tela": "mais ou menos títulos/rótulos na tela",
    "volume": "a mixagem já normaliza; confira trilha e ambiências",
    "dinamica_do_audio": "mais ou menos contraste entre trechos calmos e fortes (intensidade das cenas)",
    "andamento_bpm": "trilha com andamento parecido",
    "sincronia_corte_audio": "cortes nas pausas da fala ou na batida, como a referência",
    "legenda": "ligue/desligue a legenda queimada",
}


def comparar(producao_id: int, estudo_id: int) -> dict:
    from lampworks import producao

    p = producao.obter(producao_id)
    if p is None or not (Path(p.pasta) / "video.mp4").exists():
        raise ValueError("Produção não encontrada ou sem vídeo final.")
    e = estudos.obter(estudo_id)
    if e is None or e.status != "pronto":
        raise ValueError("Estudo não encontrado ou não pronto.")
    pasta = Path(p.pasta) / f"comparacao_estudo_{estudo_id}"
    video = Path(p.pasta) / "video.mp4"
    dec = decomposicao.decompor(video, pasta)
    cortes = [t["t"] for t in dec["transicoes"]]
    aud = audio_analise.analisar(video, pasta, cortes=cortes)
    ref, res = estudos.perfil(estudo_id), estudos.perfil_de(dec, aud)
    notas = notas_de_perfil(ref, res)
    validas = {k: v for k, v in notas.items() if v is not None}
    geral = round(sum(validas.values()) / len(validas), 1) if validas else None
    lacunas = sorted(validas.items(), key=lambda kv: kv[1])[:4]
    lado = _lado_a_lado(Path(e.pasta) / "folha_quadros.jpg", Path(dec["folha"]) if dec.get("folha") else None,
                        pasta / "lado_a_lado.jpg")
    resultado = {"producao_id": producao_id, "estudo_id": estudo_id, "fidelidade_medida": geral, "notas": notas,
                 "referencia": ref, "resultado": res, "lado_a_lado": str(lado) if lado else None,
                 "maiores_diferencas": [{"dimensao": k, "nota": v, "como_aproximar": SUGESTOES.get(k, "")}
                                        for k, v in lacunas],
                 "limitacoes": ["Medidas automáticas de imagem e som: não medem qualidade artística nem roteiro.",
                                "Nota alta não é cópia: conteúdo, personagens e música devem ser originais."]}
    estudos.ligar(estudo_id, comparacao=resultado, producao_id=producao_id)
    return resultado


def _lado_a_lado(a: Path, b: Path | None, destino: Path) -> Path | None:
    from PIL import Image, ImageDraw

    if not a.exists() or b is None or not b.exists():
        return None
    ia, ib = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
    w = 1600
    ia = ia.resize((w, int(ia.height * w / ia.width)))
    ib = ib.resize((w, int(ib.height * w / ib.width)))
    tela = Image.new("RGB", (w, ia.height + ib.height + 60), (12, 12, 12))
    d = ImageDraw.Draw(tela)
    d.text((10, 6), "REFERÊNCIA", fill=(240, 240, 240))
    tela.paste(ia, (0, 26))
    d.text((10, ia.height + 32), "RESULTADO", fill=(240, 240, 240))
    tela.paste(ib, (0, ia.height + 52))
    tela.save(destino, quality=85)
    return destino


# ---------- QA técnico e avaliação por dimensão ----------

def qa_tecnico(producao_id: int) -> dict:
    """Notas 0-10 tiradas da checagem real do vídeo (sem opinião)."""
    from lampworks import producao

    insp = producao.inspecionar(producao_id)
    chk = insp.get("checagem") or {}
    itens = {i["nome"]: i for i in chk.get("itens", [])}

    def ok(nome):
        i = itens.get(nome)
        return None if i is None else bool(i["ok"])

    graves = [i for i in chk.get("itens", []) if i.get("grave")]
    integridade = 10 if graves and all(i["ok"] for i in graves) else (round(10 * sum(i["ok"] for i in graves) / len(graves)) if graves else None)
    n_cenas = max(1, len(insp.get("cenas") or []))

    def contar(nome):
        i = itens.get(nome)
        if not i or i["ok"]:
            return 0
        partes = i.get("detalhe", "").split(":")[-1]
        return len([x for x in partes.replace("/", ",").split(",") if x.strip()])

    notas = {
        "integridade_tecnica": integridade,
        "acabamento": 10 if ok("Sem clipping") and ok("Volume no padrão (-14 LUFS)") else 6,
        "edicao": max(0, 10 - round(10 * contar("Ritmo da montagem") / n_cenas * 3)),
        "animacao": max(0, 10 - round(10 * contar("Cenas com movimento") / n_cenas * 3)),
        "continuidade": max(0, 10 - round(10 * contar("Cenas variadas") / n_cenas * 2)),
    }
    return {"producao_id": producao_id, "notas": notas, "fonte": "checagem automática do vídeo final",
            "faltam_olhar": [d for d in DIMENSOES if d not in notas],
            "aviso": "Dimensões artísticas precisam do diretor olhando quadros (amostrar_quadros) e ouvindo o áudio."}


def avaliar(producao_id: int, notas: dict, aprovado: bool, problemas: list[dict], evidencias: list[str]) -> dict:
    """Avaliação do diretor por dimensão. Cada problema: {problema, cena, dimensao, causa, tipo}."""
    from lampworks import producao

    ruins = [k for k in notas if k not in DIMENSOES]
    if ruins:
        raise ValueError(f"Dimensões desconhecidas: {', '.join(ruins)}. Use: {', '.join(DIMENSOES)}")
    if any(not (0 <= float(v) <= 10) for v in notas.values()):
        raise ValueError("Notas de 0 a 10.")
    if not evidencias:
        raise ValueError("Sem evidência não há avaliação: cite quadros, medidas ou trechos que você conferiu.")
    lista = []
    for pr in problemas[:40]:
        tipo = pr.get("tipo", "direcao_criativa")
        if tipo not in TIPOS_PROBLEMA:
            raise ValueError(f"tipo do problema: {', '.join(TIPOS_PROBLEMA)}")
        dim = pr.get("dimensao", "")
        lista.append({"problema": str(pr.get("problema", ""))[:400], "cena": pr.get("cena"), "dimensao": dim,
                      "causa": str(pr.get("causa", ""))[:400], "tipo": tipo,
                      "agente_responsavel": AGENTE_DA_DIMENSAO.get(dim, "Creative Director"),
                      "corrigir_com": "corrigir_cena" if pr.get("cena") else "atualizar_molde ou nova produção"})
    tec = qa_tecnico(producao_id)["notas"]
    todas = {**{k: v for k, v in tec.items() if v is not None}, **{k: float(v) for k, v in notas.items()}}
    geral = round(sum(todas.values()) / len(todas), 1) if todas else None
    av = producao.avaliar(producao_id, round(geral or 0), aprovado, [p["problema"] for p in lista], evidencias)
    from lampworks.producao import relatorio

    rel = relatorio.ler(Path(producao.obter(producao_id).pasta))
    avs = rel.get("avaliacoes") or []
    if avs:
        avs[-1].update({"notas": todas, "nota_geral": geral, "problemas_detalhados": lista,
                        "notas_automaticas": tec})
        relatorio.geral(Path(producao.obter(producao_id).pasta), avaliacoes=avs)
    return {**av, "notas": todas, "nota_geral": geral, "problemas_detalhados": lista}

