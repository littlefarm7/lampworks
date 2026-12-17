"""reverse-engineer-video: a estrutura de EDIÇÃO medida numa referência, para um roteiro novo seguir.

O produto é a linguagem, não o vídeo: copia-se o ritmo, a ordem dos planos, as transições, a câmera e a curva,
o texto na tela, a cor e o som em relação aos cortes. A história, as falas, as imagens e a música são novas.

Método adaptado de:
- reverse-engineer-video (Bajanpunkw, MIT): "o produto é o estilo"; ficha de estilo com números; pulso
  (cortes/min, plano médio, trecho parado mais longo, primeira mudança); crítico cego antes de mostrar;
- reverse-engineer-video do simcraft (dotslashsimran, MIT): leitura do gancho (primeiro corte, cortes nos 2 s,
  movimento no começo contra o resto, som no quadro 1) e mapa de batidas plano a plano;
- referências do HyperFrames (HeyGen, Apache-2.0): transições com motivo, curvas por papel, tempos de leitura.
Tudo roda no computador, sobre o estudo que o LampWorks já fez (quadros, cortes, câmera, OCR, áudio, fala).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from lampworks.producao import edicao

MAPA_TRANSICAO = {
    "corte seco": "corte", "dissolve": "blur_swap", "fade": "blur_swap", "flash": "flash",
    "transição rápida (wipe, slide ou zoom)": "whip", "mudança de conteúdo no mesmo fundo": "blur_swap",
    "abre do preto": "dip", "fecha no preto": "dip", "fade para o preto": "dip",
}
MAPA_CAMERA = {
    "parada": "parada", "zoom in": "push_in", "zoom out": "pull_out", "pan para a direita": "pan_direita",
    "pan para a esquerda": "pan_esquerda", "tilt para cima": "subir", "tilt para baixo": "descer",
    "câmera tremida (na mão)": "tremor",
}
MAPA_CURVA = {"suave": "suave", "entrada": "acelera", "saida": "freia", "linear": "linear", "parada": "suave"}


def _ler(pasta: Path, nome: str, padrao):
    arq = pasta / nome
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else padrao


def _pct(contagem: dict) -> dict:
    total = sum(contagem.values()) or 1
    return {k: round(100 * v / total, 1) for k, v in sorted(contagem.items(), key=lambda x: -x[1])}


def _papel(ini: float, fim: float, total: float) -> str:
    if ini < min(3.0, total * 0.12):
        return "gancho"
    if fim > total - max(3.0, total * 0.1):
        return "fecho"
    if ini > total * 0.6:
        return "virada/pagamento"
    return "desenvolvimento"


def estrutura(estudo_id: int) -> dict:
    """Mede a estrutura de edição de um estudo pronto e grava estrutura_edicao.json/.md na pasta dele."""
    from lampworks import estudos

    e = estudos.obter(estudo_id)
    if e is None or e.status != "pronto":
        raise ValueError("Estudo não encontrado ou ainda não pronto.")
    pasta = Path(e.pasta)
    dec = _ler(pasta, "decomposicao.json", {})
    aud = _ler(pasta, "audio.json", {})
    fala = _ler(pasta, "fala.json", {})
    planos = dec.get("planos", [])
    if not planos:
        raise ValueError("O estudo não tem planos medidos.")
    total = float(dec.get("resumo", {}).get("duracao_s") or planos[-1]["fim_s"])
    trans_por_t = {round(t["t"], 1): t["tipo"] for t in dec.get("transicoes", [])}
    ataques = np.asarray(aud.get("ataques") or [], dtype=float)

    mapa = []
    for p in planos:
        orig = trans_por_t.get(round(p["inicio_s"], 1), "corte seco" if p["inicio_s"] > 0 else "abertura")
        mov = p.get("movimento", {})
        ocr = p.get("texto_ocr") or []
        faixas = sorted({o.get("faixa", "?") for o in ocr})
        som_no_corte = bool(len(ataques) and np.min(np.abs(ataques - p["inicio_s"])) < 0.08) if p["inicio_s"] > 0 else None
        mapa.append({
            "plano": p["plano"], "inicio_s": p["inicio_s"], "duracao_s": p["duracao_s"],
            "papel": _papel(p["inicio_s"], p["fim_s"], total),
            "transicao_entrada": MAPA_TRANSICAO.get(orig, "corte") if p["inicio_s"] > 0 else "abertura",
            "transicao_medida": orig,
            "camera": MAPA_CAMERA.get(mov.get("camera", "parada"), "parada"),
            "curva": MAPA_CURVA.get(mov.get("curva", "suave"), "suave"),
            "suavidade": mov.get("suavidade"),
            "movimento_interno": mov.get("movimento_interno"),
            "texto_na_tela": p.get("texto", 0) > 0.55 or bool(ocr), "texto_onde": faixas,
            "texto_lido": [o["texto"] for o in ocr][:3],
            "som_no_corte": som_no_corte,
            "luz": p.get("luz"), "paleta": (p.get("paleta") or [])[:3], "hipotese": p.get("hipotese", ""),
        })

    duracoes = np.asarray([m["duracao_s"] for m in mapa])
    cortes = [m["inicio_s"] for m in mapa[1:]]
    corpo = [m["duracao_s"] for m in mapa if m["papel"] == "desenvolvimento"] or list(duracoes)
    mov_ini = [m["movimento_interno"] or 0 for m in mapa if m["inicio_s"] < 2.0]
    mov_todos = [m["movimento_interno"] or 0 for m in mapa]
    pausas = aud.get("pausas") or []
    palavras = sum(len(t.get("texto", "").split()) for t in fala.get("trechos", []))
    em_ataque = [m["som_no_corte"] for m in mapa if m["som_no_corte"] is not None]

    trans = {}
    for m in mapa[1:]:
        trans[m["transicao_entrada"]] = trans.get(m["transicao_entrada"], 0) + 1
    cams, curvas = {}, {}
    for m in mapa:
        cams[m["camera"]] = cams.get(m["camera"], 0) + m["duracao_s"]
        curvas[m["curva"]] = curvas.get(m["curva"], 0) + m["duracao_s"]

    resultado = {
        "versao": 1, "estudo_id": estudo_id, "titulo": e.titulo, "duracao_s": round(total, 2),
        "pulso": {
            "planos": len(mapa), "cortes_por_minuto": round(len(cortes) / max(total, 1) * 60, 1),
            "plano_mediano_s": round(float(np.median(duracoes)), 2),
            "plano_p25_s": round(float(np.percentile(duracoes, 25)), 2),
            "plano_p75_s": round(float(np.percentile(duracoes, 75)), 2),
            "plano_corpo_mediano_s": round(float(np.median(corpo)), 2),
            "plano_mais_longo_s": round(float(duracoes.max()), 2),
            "palavras_por_minuto": round(palavras / max(total, 1) * 60, 1) if palavras else None,
            "fala_pct": aud.get("fala_pct"),
        },
        "gancho": {
            "primeiro_corte_s": round(cortes[0], 2) if cortes else None,
            "cortes_nos_2s": sum(1 for c in cortes if c < 2.0),
            "texto_no_quadro_1": bool(mapa[0]["texto_na_tela"]),
            "som_no_quadro_1": not (pausas and pausas[0][0] <= 0.05 and pausas[0][1] > 0.25),
            "movimento_2s_contra_resto": round(float(np.mean(mov_ini)) / max(1e-6, float(np.mean(mov_todos))), 2)
            if mov_ini else None,
        },
        "transicoes_pct": _pct(trans), "camera_pct": _pct(cams), "curva_pct": _pct(curvas),
        "texto": {
            "planos_com_texto_pct": round(100 * np.mean([m["texto_na_tela"] for m in mapa]), 1),
            "faixas": _pct({f: sum(1 for m in mapa if f in m["texto_onde"]) for m in mapa for f in m["texto_onde"]}),
            "tipografia": dec.get("resumo", {}).get("tipografia"),
        },
        "som": {
            "bpm": aud.get("bpm") if (aud.get("bpm_confianca") or 0) >= 0.3 else None,
            "cortes_com_ataque_pct": round(100 * np.mean(em_ataque), 1) if em_ataque else None,
            "efeitos_por_minuto": round(len(aud.get("efeitos_provaveis") or []) / max(total, 1) * 60, 1),
            "mudancas_musicais_rel": [round(t / total, 3) for t in aud.get("mudancas_musicais_s") or []],
            "subidas_de_tensao_rel": [round(t / total, 3) for t in aud.get("subidas_de_tensao_s") or []],
        },
        "cor": {k: dec.get("resumo", {}).get(k) for k in ("luz_media", "contraste_medio", "saturacao_media",
                                                          "temperatura_media", "paleta_geral")},
        "mapa_de_batidas": [{"inicio_rel": round(m["inicio_s"] / total, 4), "duracao_rel": round(m["duracao_s"] / total, 4),
                             "papel": m["papel"], "transicao": m["transicao_entrada"], "camera": m["camera"],
                             "curva": m["curva"], "texto": m["texto_na_tela"], "som": bool(m["som_no_corte"])}
                            for m in mapa],
        "planos": mapa,
        "regra": "Copie a estrutura (ritmo, ordem, transições, câmera, texto, som nos cortes). História, falas, "
                 "imagens e música são novas. Nunca use o material da referência.",
    }
    (pasta / "estrutura_edicao.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
    (pasta / "estrutura_edicao.md").write_text(ficha_md(resultado), encoding="utf-8")
    return resultado


def obter(estudo_id: int) -> dict:
    from lampworks import estudos

    e = estudos.obter(estudo_id)
    if e is None:
        raise ValueError("Estudo não encontrado.")
    arq = Path(e.pasta) / "estrutura_edicao.json"
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else estrutura(estudo_id)


def _pesos(pct: dict, permitidos: tuple, tirar: set[str]) -> dict[str, float]:
    return {k: max(0.5, v / 10) for k, v in pct.items() if k in permitidos and k not in tirar}


def alvo_de(est: dict, formato: str) -> edicao.Alvo:
    """Metas para o Editor a partir da estrutura medida."""
    p = est["pulso"]
    padrao = edicao.alvo_padrao(formato)
    mediana = p["plano_corpo_mediano_s"] or p["plano_mediano_s"]
    # vídeo longo medido num Short (ou o contrário) mantém a proporção, dentro do que funciona no formato
    limites = (0.6, 4.0) if formato == "short" else (1.0, 9.0)
    plano = float(np.clip(mediana, *limites))
    trans = _pesos(est["transicoes_pct"], edicao.TRANSICOES, {"corte", "punch_in"})
    cams = _pesos(est["camera_pct"], edicao.CAMERAS, set())
    if "parada" in cams and len(cams) > 1:
        cams["parada"] *= 0.5  # parada vira deriva leve: nunca um quadro morto
    cortes_pct = est["transicoes_pct"].get("corte", 0) / 100
    return edicao.Alvo(
        plano_s=round(plano, 2), plano_min_s=round(max(0.5, min(plano * 0.6, p["plano_p25_s"] or plano)), 2),
        plano_max_s=round(max(plano * 1.5, min(p["plano_p75_s"] * 1.3, plano * 2.6)), 2),
        transicoes=trans or padrao.transicoes, cameras=cams or padrao.cameras,
        texto_freq=round(est["texto"]["planos_com_texto_pct"] / 100, 2),
        cortes_secos_max=round(min(0.9, max(0.15, cortes_pct)), 2),
        origem=f"medido em '{est['titulo']}' (estudo {est['estudo_id']})")


def alvo_do_estudo(estudo_id: int, formato: str) -> edicao.Alvo:
    return alvo_de(obter(estudo_id), formato)


def estrutura_para(estudo_id: int, duracao_alvo_s: float) -> list[dict]:
    """O mapa de batidas da referência para o vídeo novo. Copia o RITMO (duração dos planos em segundos):
    com durações parecidas estica na proporção; muito diferentes, usa os tempos reais da referência e guarda o fecho."""
    est = obter(estudo_id)
    ref = est["duracao_s"] or 1.0
    fator = duracao_alvo_s / ref
    batidas = est["mapa_de_batidas"]

    def slot(b, inicio, duracao):
        return {"inicio_s": round(inicio, 2), "duracao_s": round(duracao, 2), "papel": b["papel"],
                "transicao": b["transicao"] if b["transicao"] != "abertura" else "corte", "camera": b["camera"],
                "curva": b["curva"], "texto_na_tela": b["texto"], "som": bool(b.get("som"))}

    if 0.7 <= fator <= 1.4:
        return [slot(b, b["inicio_rel"] * duracao_alvo_s, b["duracao_rel"] * duracao_alvo_s) for b in batidas]
    fecho = batidas[-1]
    d_fecho = min(fecho["duracao_rel"] * ref, duracao_alvo_s * 0.3)
    saida, t = [], 0.0
    for b in batidas[:-1]:
        d = b["duracao_rel"] * ref
        if t + d > duracao_alvo_s - d_fecho:
            break
        saida.append(slot(b, t, d))
        t += d
    if fator > 1.4:  # vídeo mais longo: repete o miolo no mesmo ritmo
        miolo = [b for b in batidas[1:-1]] or batidas
        k = 0
        while t < duracao_alvo_s - d_fecho - 0.5 and miolo:
            b = miolo[k % len(miolo)]
            d = b["duracao_rel"] * ref
            saida.append(slot(b, t, min(d, duracao_alvo_s - d_fecho - t)))
            t += d
            k += 1
    saida.append(slot(fecho, max(t, duracao_alvo_s - d_fecho), d_fecho))
    return saida


def ficha_md(est: dict) -> str:
    p, g = est["pulso"], est["gancho"]
    linhas = [f"# Estrutura de edição: {est['titulo']}", "",
              "Copie a estrutura; a história, as falas, as imagens e a música são novas.", "",
              "## Pulso", f"- {p['planos']} planos em {est['duracao_s']} s: {p['cortes_por_minuto']} cortes por minuto",
              f"- plano mediano {p['plano_mediano_s']} s (25%: {p['plano_p25_s']} s; 75%: {p['plano_p75_s']} s; "
              f"mais longo {p['plano_mais_longo_s']} s)",
              f"- fala: {p['palavras_por_minuto'] or '?'} palavras por minuto ({p['fala_pct'] or '?'}% do tempo)", "",
              "## Gancho (2 primeiros segundos)",
              f"- primeiro corte: {g['primeiro_corte_s']} s; cortes nos 2 s: {g['cortes_nos_2s']}",
              f"- texto no quadro 1: {'sim' if g['texto_no_quadro_1'] else 'não'}; som no quadro 1: "
              f"{'sim' if g['som_no_quadro_1'] else 'não'}; movimento no começo contra o resto: "
              f"{g['movimento_2s_contra_resto']}", "",
              "## Transições, câmera e curva",
              "- transições: " + ", ".join(f"{k} {v}%" for k, v in est["transicoes_pct"].items()),
              "- câmera: " + ", ".join(f"{k} {v}%" for k, v in est["camera_pct"].items()),
              "- curva: " + ", ".join(f"{k} {v}%" for k, v in est["curva_pct"].items()), "",
              "## Texto, som e cor",
              f"- planos com texto: {est['texto']['planos_com_texto_pct']}%; faixas: "
              + ", ".join(f"{k} {v}%" for k, v in est["texto"]["faixas"].items()),
              f"- bpm: {est['som']['bpm'] or 'sem pulso claro'}; cortes com ataque de som: "
              f"{est['som']['cortes_com_ataque_pct']}%; efeitos por minuto: {est['som']['efeitos_por_minuto']}",
              f"- cor: luz {est['cor']['luz_media']}, contraste {est['cor']['contraste_medio']}, saturação "
              f"{est['cor']['saturacao_media']}, temperatura {est['cor']['temperatura_media']}", "",
              "## Mapa de batidas", "", "| # | Início | Duração | Papel | Entra com | Câmera (curva) | Texto |",
              "|---|---|---|---|---|---|---|"]
    for m in est["planos"]:
        linhas.append(f"| {m['plano']} | {m['inicio_s']:.2f} s | {m['duracao_s']:.2f} s | {m['papel']} | "
                      f"{m['transicao_entrada']} ({m['transicao_medida']}) | {m['camera']} ({m['curva']}) | "
                      f"{'; '.join(m['texto_lido']) or ('sim' if m['texto_na_tela'] else '-')} |")
    return "\n".join(linhas) + "\n"


def molde_que_copia(estudo_id: int, nome_canal: str, nicho: str = "") -> dict:
    """Molde novo que copia TUDO o que foi medido na referência: duração, formato, paleta, cor medida, ritmo,
    transições, câmera e curva, estilo do texto, e liga o reference-lock (o roteiro de edição segue a referência
    plano a plano). A narração do vídeo novo é escrita de novo: falas, imagens e música da referência não entram."""
    from lampworks import cor, estudos, moldes, receitas

    e = estudos.obter(estudo_id)
    if e is None or e.status != "pronto":
        raise ValueError("Estudo não encontrado ou ainda não pronto.")
    est = obter(estudo_id)
    dec = _ler(Path(e.pasta), "decomposicao.json", {})
    w, h = (dec.get("resumo", {}).get("resolucao_analise") or [16, 9])[:2]
    formato = "short" if h > w and est["duracao_s"] <= 180 else "longo"
    r = receitas.receita_de_estudo(estudo_id, f"cópia de {e.titulo}"[:60])
    paleta = [c for c in (est["cor"].get("paleta_geral") or []) if isinstance(c, str)][:5]
    # a cor de acento é a mais saturada da paleta (laranja, amarelo...), não o fundo
    def saturacao(hx: str) -> float:
        rr, gg, bb = (int(hx[i:i + 2], 16) for i in (1, 3, 5))
        return (max(rr, gg, bb) - min(rr, gg, bb)) / 255
    if paleta:
        acento = max(paleta, key=saturacao)
        paleta = [acento] + [c for c in paleta if c != acento]
    tipo = est["texto"].get("tipografia") or {}
    alvo_cor = cor.alvo_valido({"luz": est["cor"]["luz_media"], "contraste": est["cor"]["contraste_medio"],
                                "saturacao": est["cor"]["saturacao_media"],
                                "temperatura": est["cor"]["temperatura_media"]})
    tracos = "; ".join(f"{p['o_que']}: {p['decisao']}" for p in r["passos"])[:1400]
    dados = moldes.padrao(nome_canal, nicho=nicho or e.nicho, formato=formato,
                          duracao_alvo_s=int(max(10, min(3600, round(est["duracao_s"])))))
    campos = {
        "paleta": paleta or dados.paleta,
        "legenda": {"caixa_alta": bool((tipo.get("caixa_alta_pct") or 0) > 50)},
        "producao": {
            "referencia_estudo_id": estudo_id, "referencia_lock": True, "aprovado": False,
            "look": "medido" if alvo_cor else "neutro", "cor_medida": alvo_cor,
            "curva_movimento": r["campos"].get("producao.curva_movimento", "suave"),
            "ritmo_cena_s": r["campos"].get("producao.ritmo_cena_s", 0.0), "receita": r["slug"],
            "linguagem_visual": ("Copiar a linguagem da referência: " + tracos)[:1500],
            "limitacoes": "Narração, imagens e música são novas (não se copia o conteúdo de outro criador).",
        },
    }
    m = moldes.criar(moldes.mesclar_campos(dados, campos), f"copia tudo do estudo {estudo_id}")
    return {"molde_id": m.id, "formato": formato, "duracao_alvo_s": dados.duracao_alvo_s, "paleta": campos["paleta"],
            "cor_medida": alvo_cor, "receita": r["slug"], "reference_lock": True,
            "copia": ["duração", "formato", "paleta e cor medida", "ritmo de corte", "transições", "câmera e curva",
                      "texto na tela", "efeitos nos cortes", "roteiro de edição plano a plano"],
            "nao_copia": ["falas", "imagens", "música", "personagens e marcas"]}
