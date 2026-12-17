"""QA do vídeo pronto: olha o VÍDEO, não o texto do roteiro.

Feito como um diretor de motion exigente (método de revisão das referências do HyperFrames, Apache-2.0, e do
crítico cego do reverse-engineer-video, MIT):
1. Medir: `hyperframes check` na composição (contrato, área segura, contraste do texto, linha sem tempo de leitura,
   trecho morto, quadro 0 vazio) e o arquivo final (trecho parado, quadro preto, volume, pico).
2. Comparar com a referência, quando o Molde tem uma: ritmo, transições, câmera, cor.
3. Folhas para o olho do agente: um quadro por momento, a faixa de cada corte (-0,2 s / 0 / +0,2 s) e tudo em
   largura de celular (360 px).
4. Notas P0 (quebra a leitura: reprova), P1 (enfraquece), P2 (acabamento), no formato
   `t=4.2s · onde · problema → mudança`. Nenhuma nota de 0 a 10 para o vídeo: nota não acha o que consertar.
O crítico cego (critica_cega + registrar_critica) é a segunda opinião do agente, com quadros lado a lado.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

import numpy as np

from lampworks import midia

P0_CODIGOS = {"first_frame_empty", "blank_span", "text_below_floor", "dead_stretch", "text_occluded"}
P1_CODIGOS = {"line_unread", "outside_safe_zone", "film_silent", "contrast_low", "text_contrast"}


def _nota(nivel: str, t: float | None, onde: str, problema: str, mudanca: str) -> dict:
    tt = f"t={t:.1f}s" if isinstance(t, (int, float)) else "t=—"
    return {"nivel": nivel, "t": t, "onde": onde, "problema": problema, "mudanca": mudanca,
            "linha": f"{tt} · {onde} · {problema} → {mudanca}"}


def _em_entrada(sel: str, t, comp: dict) -> bool:
    """O achado caiu na animação de entrada do texto (palavra ainda surgindo)? Aí não é problema de leitura."""
    if not isinstance(t, (int, float)) or not comp:
        return False
    import re as _re

    m = _re.match(r"#nv?(\d+)", sel or "")  # número grande: aparece (0,18 s) e conta
    if m:
        for tx in comp.get("textos", []):
            if tx["i"] == int(m.group(1)) and tx.get("tipo") == "numero" and (
                    tx["entra"] - 0.05 <= t <= tx["entra"] + 0.3 or tx["sai"] - 0.05 <= t <= tx["sai"] + 0.2):
                return True
    m = _re.match(r"#t(\d+)w(\d+)", sel or "")
    if m:  # estilo revelar: palavra ainda não dita fica clara DE PROPÓSITO até a voz chegar nela
        for tx in comp.get("textos", []):
            if tx["i"] == int(m.group(1)) and tx.get("tipo") == "revelar":
                falas = tx.get("falas") or []
                j = int(m.group(2))
                if j < len(falas) and t <= falas[j] + 0.15:
                    return True
    m = _re.match(r"#t(\d+)", sel or "")
    if m:
        for tx in comp.get("textos", []):
            if tx["i"] == int(m.group(1)) and (
                    tx["entra"] - 0.05 <= t <= tx["entra"] + 0.35 + 0.08 * tx.get("n", 3)
                    or tx.get("sai", 1e9) - 0.15 <= t <= tx.get("sai", 1e9) + 0.3):  # entrada ou saída
                return True
    m = _re.match(r"#g(\d+)", sel or "")
    if m:
        for g in comp.get("legendas", []):
            if g["g"] == int(m.group(1)) and (g["ini"] - 0.05 <= t <= g["ini"] + 0.2 or g["fim"] - 0.15 <= t <= g["fim"]):
                return True
    return False


def _do_check(chk: dict, comp: dict | None = None) -> list[dict]:
    notas = []
    for sec in ("lint", "runtime", "layout", "motion", "contrast", "craft"):
        for f in (chk.get(sec) or {}).get("findings", []):
            sev, cod = f.get("severity"), f.get("code", "")
            if sev == "info":
                continue
            msg = (f.get("message") or "")[:220]
            sel = f.get("selector") or ""
            if sev == "error" or cod in P0_CODIGOS:
                nivel = "P0"
            elif cod in P1_CODIGOS or sec in ("contrast",):
                nivel = "P1"
            else:
                nivel = "P2"
            if cod == "line_unread":
                legenda = sel.startswith("#g")
                razao = (f.get("seconds") or 0) / max(0.01, f.get("floorSeconds") or 1)
                if "last line" in msg:
                    nivel = "P0"
                elif legenda:  # legenda presa à fala: não pode ficar mais que a palavra dita
                    nivel = "P2" if razao >= 0.45 else "P1"
            if cod == "outside_safe_zone" and "TikTok" in msg and "Shorts" not in msg and "Reels" not in msg:
                nivel = "P2"
            if sec == "contrast" and _em_entrada(sel, f.get("time"), comp or {}):
                nivel = "P2"
                msg += " (durante a animação de entrada)"
            elif sec == "contrast" and sev != "info":
                nivel = "P0"  # texto pousado sem contraste: não dá para ler
            if cod in ("film_silent", "container_overflow", "duplicate_media_discovery_risk", "negative_z_index"):
                continue  # o som entra depois na mixagem; transbordo do zoom de câmera é proposital
            notas.append(_nota(nivel, f.get("time"), f"{sec}:{cod}", msg, "ver regra no relatório do check"))
    return notas


def _quadros_cinza(video: Path, fps: float = 4.0, largura: int = 160) -> tuple[np.ndarray, float]:
    from lampworks.decomposicao import ler_quadros

    q, _, _ = ler_quadros(video, fps, largura=largura)
    g = q.astype(np.float32).mean(axis=3) if len(q) else np.zeros((0, 1, 1))
    return g, fps


def medir_arquivo(video: Path, formato: str) -> tuple[dict, list[dict]]:
    """Trecho parado, quadro preto, quadro 0, volume e pico no arquivo final."""
    notas = []
    g, fps = _quadros_cinza(video)
    met: dict = {}
    if len(g) > 2:
        dif = np.abs(np.diff(g, axis=0)).mean(axis=(1, 2)) / 255
        parado = dif < 0.0035
        maior, atual, ini_maior, ini = 0, 0, 0, 0
        for i, p in enumerate(parado):
            if p:
                if atual == 0:
                    ini = i
                atual += 1
                if atual > maior:
                    maior, ini_maior = atual, ini
            else:
                atual = 0
        trecho = maior / fps
        met["trecho_parado_mais_longo_s"] = round(trecho, 2)
        limite = 2.5 if formato == "short" else 4.0
        if trecho > limite:
            notas.append(_nota("P0" if trecho > limite * 1.6 else "P1", ini_maior / fps, "vídeo inteiro",
                               f"{trecho:.1f} s sem nada mudando na tela",
                               "punch-in, câmera, texto ou corte nesse trecho"))
        luz = g.mean(axis=(1, 2)) / 255
        escuro = luz < 0.03
        corrido = 0
        for i, e in enumerate(escuro):
            corrido = corrido + 1 if e else 0
            if corrido / fps > 0.35:
                notas.append(_nota("P0", i / fps, "imagem", "tela preta no meio do vídeo", "trocar por imagem"))
                break
        met["mudanca_media"] = round(float(dif.mean()), 4)
        primeiro_desvio = float(g[0].std())
        met["quadro_0_desvio"] = round(primeiro_desvio, 1)
        if primeiro_desvio < 8:
            notas.append(_nota("P0", 0.0, "quadro 0", "quadro 0 vazio (é a thumbnail no feed)",
                               "gancho visual e frase já no quadro 0"))
    info = midia.sondar(video)
    if info.get("tem_audio"):
        lufs = midia.loudness(video)
        met["volume_lufs"] = lufs
        if lufs is not None and abs(lufs + 14) > 1.5:
            notas.append(_nota("P1", None, "som", f"volume {lufs} LUFS (alvo -14)", "normalizar a mixagem"))
        proc = midia.rodar([midia._binario("ffmpeg"), "-hide_banner", "-i", str(video), "-af", "volumedetect",
                            "-f", "null", "-"], tempo_limite=600)
        for linha in proc.stderr.splitlines():
            if "max_volume" in linha:
                pico = float(linha.split("max_volume:")[1].split("dB")[0])
                met["pico_db"] = pico
                if pico > -0.5:
                    notas.append(_nota("P1", None, "som", f"pico em {pico} dB (estoura)", "limitador em -1 dBTP"))
    else:
        notas.append(_nota("P0", None, "som", "vídeo sem som", "voz, trilha e efeitos"))
    return met, notas


def comparar_referencia(video: Path, pasta_qa: Path, estudo_id: int, formato: str) -> tuple[dict, list[dict]]:
    """Ritmo, transições, câmera e cor do vídeo pronto contra a estrutura medida na referência."""
    from lampworks import cor, decomposicao, engenharia_edicao

    est = engenharia_edicao.obter(estudo_id)
    nosso = decomposicao.decompor(video, pasta_qa / "decomposicao", max_quadros=8)
    r = nosso["resumo"]
    notas = []
    ref_cpm = est["pulso"]["cortes_por_minuto"]
    nosso_cpm = r["planos_por_minuto"]
    comp = {"cortes_por_minuto": {"referencia": ref_cpm, "nosso": nosso_cpm},
            "plano_mediano_s": {"referencia": est["pulso"]["plano_mediano_s"], "nosso": r["duracao_mediana_plano_s"]}}
    if ref_cpm and abs(nosso_cpm - ref_cpm) / ref_cpm > 0.45:
        notas.append(_nota("P1", None, "ritmo", f"{nosso_cpm} cortes/min contra {ref_cpm} da referência",
                           "aproximar o plano médio do medido na referência"))
    alvo = cor.alvo_valido({"luz": est["cor"]["luz_media"], "contraste": est["cor"]["contraste_medio"],
                            "saturacao": est["cor"]["saturacao_media"], "temperatura": est["cor"]["temperatura_media"]})
    medido = cor.medir_videos([video])
    dist = cor.distancia(medido, alvo) if alvo else None
    comp["cor"] = {"referencia": alvo, "nosso": medido, "distancia": dist}
    if dist is not None and dist > 0.3:
        notas.append(_nota("P2", None, "cor", f"cor longe da referência (distância {dist})",
                           "look 'medido' no Molde com a cor da referência"))
    return comp, notas


def folhas(video: Path, edl: list[dict], pasta_qa: Path) -> dict:
    """Folhas para olhar: momento a momento, faixa dos cortes e tudo em largura de celular."""
    from PIL import Image

    pasta_qa.mkdir(parents=True, exist_ok=True)

    def quadro(t: float, largura: int) -> Image.Image | None:
        dados = midia.ffmpeg_bytes("-ss", f"{max(0.0, t):.3f}", "-i", str(video), "-frames:v", "1",
                                   "-vf", f"scale={largura}:-2", "-f", "image2pipe", "-vcodec", "png", "-")
        import io
        return Image.open(io.BytesIO(dados)).convert("RGB") if dados else None

    def montar(imgs: list, colunas: int, destino: Path) -> str | None:
        imgs = [i for i in imgs if i is not None]
        if not imgs:
            return None
        w, h = imgs[0].size
        linhas = (len(imgs) + colunas - 1) // colunas
        folha = Image.new("RGB", (w * colunas, h * linhas), (20, 20, 20))
        for k, im in enumerate(imgs):
            folha.paste(im.resize((w, h)), ((k % colunas) * w, (k // colunas) * h))
        folha.save(destino, quality=86)
        return str(destino)

    meios = [(m["inicio_s"] + m["fim_s"]) / 2 for m in edl][:24]
    momentos = montar([quadro(t, 320) for t in meios], 6, pasta_qa / "momentos.jpg")
    seams = [m["inicio_s"] for m in edl[1:] if m["transicao"] not in ("corte", "punch_in")][:8]
    cortes = montar([quadro(t + d, 240) for t in seams for d in (-0.2, 0.0, 0.2)], 3, pasta_qa / "cortes.jpg")
    celular = montar([quadro(t, 360) for t in meios[:12]], 6, pasta_qa / "celular_360px.jpg")
    return {"momentos": momentos, "cortes": cortes, "celular": celular}


def avaliar(pasta: Path, formato: str, estudo_id: int | None = None) -> dict:
    """QA completo de uma produção pronta (pasta do vídeo). Grava qa_video.json e QA.md."""
    pasta = Path(pasta)
    video = pasta / "video.mp4"
    edl = json.loads((pasta / "edicao.json").read_text(encoding="utf-8"))["momentos"] \
        if (pasta / "edicao.json").exists() else []
    notas: list[dict] = []
    chk = json.loads((pasta / "hf_check.json").read_text(encoding="utf-8")) if (pasta / "hf_check.json").exists() else {}
    comp_arq = pasta / "hf" / "edicao_compositor.json"
    comp = json.loads(comp_arq.read_text(encoding="utf-8")) if comp_arq.exists() else {}
    notas += _do_check(chk, comp)
    rel = json.loads((pasta / "relatorio.json").read_text(encoding="utf-8")) if (pasta / "relatorio.json").exists() else {}
    if rel.get("motor") and rel.get("motor") != "hyperframes":
        notas.append(_nota("P1", None, "motor", f"vídeo feito no motor de reserva ({rel.get('motor_reserva', '')[:160]})",
                           "corrigir o HyperFrames e produzir de novo"))
    met, n_arq = medir_arquivo(video, formato)
    notas += n_arq
    comp = {}
    pasta_qa = pasta / "qa"
    if estudo_id:
        try:
            comp, n_ref = comparar_referencia(video, pasta_qa, estudo_id, formato)
            notas += n_ref
        except Exception as e:  # a comparação é bônus; não derruba o QA
            comp = {"erro": str(e)[:300]}
    try:
        sheets = folhas(video, edl, pasta_qa) if edl else {}
    except Exception as e:
        sheets = {"erro": str(e)[:300]}
    ordem = {"P0": 0, "P1": 1, "P2": 2}
    notas.sort(key=lambda n: (ordem[n["nivel"]], n["t"] if isinstance(n["t"], (int, float)) else 1e9))
    p0 = [n for n in notas if n["nivel"] == "P0"]
    resultado = {
        "aprovado": not p0, "p0": len(p0), "p1": sum(n["nivel"] == "P1" for n in notas),
        "p2": sum(n["nivel"] == "P2" for n in notas), "notas": notas, "metricas": met, "referencia": comp,
        "check_hyperframes": {s: {k: (chk.get(s) or {}).get(k) for k in ("errorCount", "warningCount")}
                              for s in ("lint", "runtime", "layout", "contrast", "craft")} if chk else None,
        "folhas": sheets,
        "como_revisar": ("Abra as 3 folhas. Descreva cada quadro como um estranho veria; o que precisar de explicação é "
                         "P0. Cubra o texto: as imagens ainda contam a história? Leia tudo em 360 px. Depois rode o "
                         "crítico cego (critica_cega) quando houver referência."),
    }
    (pasta / "qa_video.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
    linhas = ["# QA do vídeo", "", f"Resultado: {'APROVADO' if not p0 else 'REPROVADO'} "
              f"(P0 {resultado['p0']}, P1 {resultado['p1']}, P2 {resultado['p2']})", ""]
    linhas += [f"- **{n['nivel']}** {n['linha']}" for n in notas] or ["- nada a corrigir"]
    (pasta / "QA.md").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return resultado


# ---------- crítico cego (segunda opinião do agente) ----------

PROMPT_CRITICO = """Você é um diretor de arte rigoroso. Confere se o NOSSO vídeo recria a linguagem visual da
referência tão bem que um espectador acharia que é o mesmo canal. A história é diferente de propósito: não julgue
tema, texto ou história, só o ofício.

Pasta: {pasta}
- referencia.jpg: quadros da referência (o estilo).
- par-1.jpg … par-N.jpg: cada par tem A e B, um quadro da referência e um nosso, em ordem sorteada.

Passo 1, às cegas: para cada par diga qual é a referência, confiança 1–5 e o que entrega (diferença de ofício).
Passo 2: abra gabarito.json (campo "nosso" = letra nossa). Dê 0–10 a cada quadro nosso em: paleta, formas,
personagens/objetos, tipografia, luz, composição (10 = indistinguível; 6 = no espírito, mas o espectador hesita;
4 = ideia parecida, estilo diferente). Diga se o quadro se lê em 1 segundo sem legenda (sim/não).
Caçe defeitos mesmo se o estilo estiver perto: texto sobreposto, bordas cortadas, retângulos de máscara aparentes,
quadro vazio ou preto, objeto cortado pela borda. Defeitos vêm primeiro na lista.
Passo 3: até 7 consertos concretos e verificáveis (o quê, onde, quanto: px, hex, segundos).
Registre com registrar_critica(video_id, avaliacao) onde avaliacao = {{"pares": [{{"par": 1, "referencia": "A",
"confianca": 4, "notas": {{"paleta": 7, "formas": 6, "personagens": 5, "tipografia": 8, "luz": 7,
"composicao": 6}}, "legivel": "sim"}}], "consertos": ["..."], "resumo": "2–3 frases"}}."""


def critica_cega(pasta: Path, video_id: int, estudo_id: int, pares: int = 6) -> dict:
    """Prepara pares cegos (referência x nosso) e devolve o prompt do juiz."""
    from PIL import Image, ImageDraw

    from lampworks import estudos

    e = estudos.obter(estudo_id)
    if e is None or e.status != "pronto":
        raise ValueError("Estudo não encontrado ou ainda não pronto.")
    ref = Path(e.arquivo)
    video = Path(pasta) / "video.mp4"
    destino = Path(pasta) / "qa" / f"critica-{len(list((Path(pasta) / 'qa').glob('critica-*'))) + 1}"
    destino.mkdir(parents=True, exist_ok=True)
    d_ref = float(midia.sondar(ref).get("duracao_s") or 1)
    d_nos = float(midia.sondar(video).get("duracao_s") or 1)
    rnd = random.Random(video_id * 1000 + estudo_id)

    def quadro(arq: Path, t: float, w: int = 480) -> Image.Image:
        import io
        dados = midia.ffmpeg_bytes("-ss", f"{t:.2f}", "-i", str(arq), "-frames:v", "1", "-vf", f"scale={w}:-2",
                                   "-f", "image2pipe", "-vcodec", "png", "-")
        return Image.open(io.BytesIO(dados)).convert("RGB")

    folha_ref = [quadro(ref, d_ref * (k + 0.5) / 12, 320) for k in range(12)]
    w, h = folha_ref[0].size
    f = Image.new("RGB", (w * 4, h * 3))
    for k, im in enumerate(folha_ref):
        f.paste(im, ((k % 4) * w, (k // 4) * h))
    f.save(destino / "referencia.jpg", quality=86)
    gabarito = {}
    for k in range(pares):
        a = quadro(ref, d_ref * rnd.uniform(0.05, 0.95))
        b = quadro(video, d_nos * (k + 0.5) / pares)
        nosso = rnd.choice("AB")
        esq, dir_ = (b, a) if nosso == "A" else (a, b)
        alt = max(esq.height, dir_.height)
        par = Image.new("RGB", (esq.width + dir_.width + 12, alt + 40), (255, 0, 255))
        par.paste(esq, (0, 40))
        par.paste(dir_, (esq.width + 12, 40))
        dr = ImageDraw.Draw(par)
        dr.text((10, 10), "A", fill=(255, 255, 255))
        dr.text((esq.width + 22, 10), "B", fill=(255, 255, 255))
        par.save(destino / f"par-{k + 1}.jpg", quality=88)
        gabarito[str(k + 1)] = nosso
    (destino / "gabarito.json").write_text(json.dumps({"nosso": gabarito}), encoding="utf-8")
    return {"pasta": str(destino), "pares": pares, "prompt_do_juiz": PROMPT_CRITICO.format(pasta=destino),
            "regra": "Use um agente com contexto limpo como juiz, se puder. Ele olha os quadros com a ferramenta de "
                     "leitura de imagem; você não mostra o vídeo à pessoa antes do veredito."}


def registrar_critica(pasta: Path, avaliacao: dict) -> dict:
    """PASSA (média >= 7, nenhum eixo < 5, tudo legível), CONSERTAR (3–7) ou PARAR (< 3)."""
    pares = avaliacao.get("pares") or []
    if not pares:
        raise ValueError("Mande pelo menos um par avaliado.")
    eixos = ("paleta", "formas", "personagens", "tipografia", "luz", "composicao")
    medias = {e: round(float(np.mean([p["notas"][e] for p in pares if e in p.get("notas", {})] or [0])), 2)
              for e in eixos}
    media = round(float(np.mean([v for v in medias.values() if v > 0] or [0])), 2)
    legivel = all(str(p.get("legivel", "sim")).lower().startswith("s") for p in pares)
    acertos = None
    pastas = sorted((Path(pasta) / "qa").glob("critica-*"))
    if pastas and (pastas[-1] / "gabarito.json").exists():
        gab = json.loads((pastas[-1] / "gabarito.json").read_text(encoding="utf-8"))["nosso"]
        acertos = sum(1 for p in pares if gab.get(str(p.get("par"))) and
                      p.get("referencia") and p["referencia"] != gab[str(p["par"])])
    if media >= 7 and min(v for v in medias.values() if v > 0) >= 5 and legivel:
        veredito = "PASSA"
    elif media < 3:
        veredito = "PARAR"
    else:
        veredito = "CONSERTAR"
    resultado = {"veredito": veredito, "media": media, "por_eixo": medias, "tudo_legivel": legivel,
                 "acertou_qual_era_a_referencia": acertos, "consertos": avaliacao.get("consertos", [])[:7],
                 "resumo": avaliacao.get("resumo", "")[:600],
                 "regra": "CONSERTAR: primeiro os defeitos, depois as 2–3 maiores diferenças de estilo; no máximo 3 "
                          "rodadas. PARAR: mudar a base (arte, paleta, motor), consertos pequenos não salvam."}
    arq = Path(pasta) / "qa_video.json"
    dado = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}
    dado.setdefault("criticas", []).append(resultado)
    arq.write_text(json.dumps(dado, ensure_ascii=False, indent=1), encoding="utf-8")
    return resultado
