"""Compositor HyperFrames: o motor padrão do LampWorks.

Pega o roteiro de edição (linha do tempo com tempos reais), as mídias de cada cena (placa animada do motor 2D/3D
ou imagem) e os tempos das palavras, e escreve um projeto HyperFrames (HTML + GSAP) com:
- planos com câmera (push-in, pan, pull-out, tremor) na curva pedida, enquadramento por foco;
- transições com motivo (whip, push, zoom através, troca por desfoque, íris, wipe, flash, glitch, luz, dip);
- texto cinético (impacto, palavra a palavra, desfoque, máquina, marcador, slot) que pousa na palavra e fica
  parado enquanto é lido;
- número grande que conta até o valor;
- legenda palavra por palavra com a palavra falada em destaque, dentro da área segura.

Renderiza localmente (Chrome sem tela + FFmpeg do app), sem conta, sem nuvem, sem telemetria. O som (voz, trilha,
efeitos) é mixado pelo LampWorks e juntado depois; a cor final (look e cor medida) vai no acabamento do FFmpeg.

Números de ofício: ver skills/hyperframes-pro (referências do HyperFrames, Apache-2.0, adaptadas).
"""
from __future__ import annotations

import html
import json
import re
import shutil
from pathlib import Path

from PIL import Image, ImageFont

from lampworks import fontes
from lampworks.producao.edicao import CURVAS

# quanto cada transição se sobrepõe ao corte (s)
SOBREPOSICAO = {"corte": 0.0, "punch_in": 0.0, "dip": 0.0, "whip": 0.32, "zoom_through": 0.42, "blur_swap": 0.3,
                "iris": 0.45, "flash": 0.0, "glitch": 0.0, "push": 0.45, "wipe": 0.45, "luz": 0.6}
ESCALA_PLANO = {"geral": 1.0, "medio": 1.22, "close": 1.48, "detalhe": 1.8}
# área livre do YouTube Shorts e do Reels em 1080x1920 (tabela do `hyperframes check`: Shorts y 288–1248,
# x 48–888; Reels x 65–1015). Faixa simétrica em volta do centro (192–888): texto centrado de verdade e longe dos
# botões da direita. No TikTok a legenda de baixo pode encostar no trilho de botões (avisado no QA).
SEGURA_VERTICAL = {"texto": (192, 888, 288, 900), "legenda": (192, 888, 900, 1248)}


class ErroCompositor(Exception):
    pass


def _fonte_arquivo(nome: str) -> tuple[str, str]:
    nome = fontes.resolver(nome)
    arq = fontes.FONTES[nome][0]
    familia = re.sub(r"[^A-Za-z0-9 ]", "", nome)
    return arq, familia


def _medir(texto: str, arq_fonte: str, tamanho: int) -> float:
    f = ImageFont.truetype(str(fontes.PASTA / arq_fonte), tamanho)
    return f.getlength(texto)


def ajustar_fonte(texto: str, arq_fonte: str, base: int, minimo: int, largura_max: float) -> int:
    """Maior tamanho (passo 2) em que a linha cabe: medido com a fonte de verdade, sem medir no navegador."""
    t = base
    while t > minimo and _medir(texto, arq_fonte, t) > largura_max:
        t -= 2
    return max(t, minimo)


def ajustar_bloco(palavras: list[str], arq_fonte: str, base: int, minimo: int, largura_max: float,
                  max_linhas: int) -> tuple[int, list[list[str]]]:
    """Maior fonte em que o texto cabe em até `max_linhas` linhas (quebra antes de encolher)."""
    t = base
    while True:
        linhas = _quebrar(palavras, arq_fonte, t, largura_max, 99)
        largo = max((_medir(" ".join(l), arq_fonte, t) for l in linhas), default=0)
        if (len(linhas) <= max_linhas and largo <= largura_max) or t <= minimo:
            return t, linhas
        t -= 2


def _quebrar(palavras: list[str], arq_fonte: str, tamanho: int, largura_max: float, max_linhas: int = 2) -> list[list[str]]:
    linhas, atual = [], []
    for w in palavras:
        teste = " ".join(atual + [w])
        if atual and _medir(teste, arq_fonte, tamanho) > largura_max:
            linhas.append(atual)
            atual = [w]
        else:
            atual.append(w)
    if atual:
        linhas.append(atual)
    return linhas[:max_linhas] if len(linhas) <= max_linhas else linhas


def grupos_de_legenda(palavras_globais: list[tuple[str, float, float]], por_grupo: int,
                      max_grupo: int = 5) -> list[list[tuple]]:
    """Agrupa palavras (texto, ini, fim) em 2–5 por vez, quebrando em fim de frase e pausas de 150 ms, mas só
    quando o grupo já ficou tempo suficiente para ser lido (0,35 s por palavra)."""
    grupos, atual = [], []
    for i, p in enumerate(palavras_globais):
        if atual:
            pausa = p[1] - atual[-1][2]
            fim_frase = re.search(r"[.!?…:;]$", atual[-1][0])
            lido = p[1] - atual[0][1] >= 0.35 * len(atual)
            quer_quebrar = len(atual) >= por_grupo or pausa >= 0.15 or fim_frase
            if (quer_quebrar and lido) or len(atual) >= max_grupo or pausa >= 0.6:
                grupos.append(atual)
                atual = []
        atual.append(p)
    if atual:
        grupos.append(atual)
    return grupos


def _luminancia_faixa(imagem: Path | None, y0: float, y1: float) -> float:
    """Brilho médio (0–255) da faixa onde a legenda fica: decide a sombra/caixa por trás do texto."""
    if imagem is None or not Path(imagem).exists():
        return 90.0
    try:
        with Image.open(imagem) as im:
            g = im.convert("L").resize((96, 96))
            faixa = g.crop((8, int(96 * y0), 88, max(int(96 * y0) + 1, int(96 * y1))))
            import numpy as np

            return float(np.asarray(faixa, dtype=np.float32).mean())
    except Exception:
        return 90.0


def _lum(hex_: str) -> float:
    def c(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hex_[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * c(r) + 0.7152 * c(g) + 0.0722 * c(b)


def cor_legivel(cor: str, fundo: str = "#EEE9E1", minimo: float = 3.3) -> str:
    """Escurece a cor de acento só o necessário para ter contraste (WCAG) sobre um fundo claro."""
    r, g, b = (int(cor[i:i + 2], 16) for i in (1, 3, 5))
    lf = _lum(fundo)
    for _ in range(30):
        atual = "#%02X%02X%02X" % (r, g, b)
        if (lf + 0.05) / (_lum(atual) + 0.05) >= minimo:
            return atual
        r, g, b = int(r * 0.92), int(g * 0.92), int(b * 0.92)
    return "#%02X%02X%02X" % (r, g, b)


def _fundo_regiao(imagem, x0: float, y0: float, x1: float, y1: float) -> str:
    """'liso_claro' (papel, creme: texto vira tinta escura), 'claro' (foto clara: caixa escura) ou 'escuro'."""
    if imagem is None or not Path(imagem).exists():
        return "escuro"
    try:
        import numpy as np

        with Image.open(imagem) as im:
            g = np.asarray(im.convert("L").resize((108, 192) if im.height > im.width else (192, 108)),
                           dtype=np.float32)
        h, w = g.shape
        reg = g[int(h * y0):max(int(h * y0) + 1, int(h * y1)), int(w * x0):max(int(w * x0) + 1, int(w * x1))]
        if not reg.size:
            return "escuro"
        claro = float(np.percentile(reg, 70)) > 120
        # Papel liso de verdade: até o lado mais escuro da região é claro e quase não varia.
        # Arte animada ou foto com sombra cai em "claro" (caixa escura), que aguenta movimento.
        if claro and float(np.percentile(reg, 5)) > 175 and float(reg.std()) < 22:
            return "liso_claro"
        return "claro" if claro else "escuro"
    except Exception:
        return "escuro"


def _luminancia_regiao(imagem, x0: float, y0: float, x1: float, y1: float) -> float:
    """Brilho (0–255, percentil 70: o lado claro manda) atrás de um texto."""
    if imagem is None or not Path(imagem).exists():
        return 90.0
    try:
        import numpy as np

        with Image.open(imagem) as im:
            g = np.asarray(im.convert("L").resize((108, 192) if im.height > im.width else (192, 108)),
                           dtype=np.float32)
        h, w = g.shape
        reg = g[int(h * y0):max(int(h * y0) + 1, int(h * y1)), int(w * x0):max(int(w * x0) + 1, int(w * x1))]
        return float(np.percentile(reg, 70)) if reg.size else 90.0
    except Exception:
        return 90.0


def _quadro_de(video: Path, destino: Path, t: float = 0.4) -> Path | None:
    """Amostra do fundo de um clipe: o lado mais escuro de 4 quadros ao longo dele.

    Arte animada muda durante o plano (câmera, camadas, vinheta). Um quadro só engana a escolha
    entre "tinta sem caixa" e "caixa escura"; o mínimo por pixel mostra o pior momento.
    """
    from lampworks import midia

    try:
        dur = float(midia.sondar(video).get("duracao_s") or 0.0)
    except Exception:
        dur = 0.0
    tempos = [t] if dur <= t + 0.2 else [min(dur - 0.05, max(0.0, dur * f)) for f in (0.08, 0.35, 0.65, 0.92)]
    quadros = []
    for j, tj in enumerate(tempos):
        tmp = destino.with_name(f"{destino.stem}_{j}{destino.suffix}")
        try:
            midia.ffmpeg("-ss", f"{tj:.2f}", "-i", str(video), "-frames:v", "1", "-q:v", "4", str(tmp),
                         tempo_limite=60)
        except Exception:
            continue
        if tmp.exists():
            quadros.append(tmp)
    if not quadros:
        return None
    try:
        import numpy as np

        pilha = []
        for q in quadros:
            with Image.open(q) as im:
                pilha.append(np.asarray(im.convert("RGB"), dtype=np.uint8))
        Image.fromarray(np.min(np.stack(pilha), axis=0)).save(destino, quality=88)
        for q in quadros:
            q.unlink(missing_ok=True)
        return destino
    except Exception:
        return quadros[0]


def _esc(t: str) -> str:
    return html.escape(t, quote=True)


def compor(pasta: Path, edl: list[dict], midias: list[dict], palavras_globais: list[tuple[str, float, float]],
           total: float, largura: int, altura: int, fps: int, estilo: dict, audio: Path | None = None) -> Path:
    """Escreve o projeto HyperFrames em `pasta` e devolve o index.html.

    midias[k] = {"tipo": "video"|"imagem", "arquivo": Path, "inicio_s": início da cena no vídeo}
    estilo = {"fonte_titulo", "fonte_legenda", "cor_texto", "cor_destaque", "fundo", "caixa_alta", "por_grupo"}
    """
    from lampworks import hyperframes

    pasta = Path(pasta)
    assets = pasta / "assets"
    (assets / "midia").mkdir(parents=True, exist_ok=True)
    hyperframes._copiar_vendor(pasta)
    hyperframes._copiar_fontes(pasta)
    vertical = altura > largura
    W, H = largura, altura

    # mídias das cenas dentro do projeto (link quando dá: sem duplicar gigabytes)
    fontes_midia = []
    for k, m in enumerate(midias):
        origem = Path(m["arquivo"])
        nome = f"cena_{k:02d}{origem.suffix.lower()}"
        alvo = assets / "midia" / nome
        if not alvo.exists():
            try:
                alvo.hardlink_to(origem)
            except OSError:
                shutil.copyfile(origem, alvo)
        info = {"src": f"assets/midia/{nome}", "tipo": m["tipo"], "inicio_s": float(m["inicio_s"])}
        if m["tipo"] == "imagem":
            with Image.open(origem) as im:
                info["w"], info["h"] = im.size
            info["amostra"] = origem
        else:
            info["w"], info["h"] = W, H
            info["amostra"] = _quadro_de(origem, assets / "midia" / f"amostra_{k:02d}.jpg")
        fontes_midia.append(info)

    arq_tit, fam_tit = _fonte_arquivo(estilo.get("fonte_titulo") or "Anton")
    arq_leg, fam_leg = _fonte_arquivo(estilo.get("fonte_legenda") or "Montserrat ExtraBold")
    cor_txt = estilo.get("cor_texto") or "#FFFFFF"
    acento = estilo.get("cor_destaque") or "#FFD400"
    fundo = estilo.get("fundo") or "#0E0E10"
    fundo_cartela = estilo.get("fundo_cartela") or acento
    r_, g_, b_ = (int(fundo_cartela[i:i + 2], 16) for i in (1, 3, 5))
    tinta_cartela = "#111111" if (0.299 * r_ + 0.587 * g_ + 0.114 * b_) > 140 else "#FFFFFF"
    caixa_alta = estilo.get("caixa_alta", True)

    # ---------- planos ----------
    shots, html_shots = [], []
    for i, m in enumerate(edl):
        k = m["cena"]
        md = fontes_midia[k]
        sob_in = SOBREPOSICAO.get(m["transicao"], 0.0) if i else 0.0
        sob_out = SOBREPOSICAO.get(edl[i + 1]["transicao"], 0.0) if i + 1 < len(edl) else 0.0
        vis_ini = max(0.0, m["inicio_s"] - sob_in / 2)
        vis_fim = min(total, m["fim_s"] + sob_out / 2)
        # escala máxima sem perder nitidez (imagem pequena não aguenta close de 1,8x)
        nitidez = max(1.0, min(md["w"] / W, md["h"] / H) * 1.25) if md["tipo"] == "imagem" else 1.35
        base = min(ESCALA_PLANO[m["enquadramento"]], nitidez)
        fx, fy = m.get("foco") or [0.5, 0.5]
        shots.append({"i": i, "ini": round(vis_ini, 3), "fim": round(vis_fim, 3), "corte": m["inicio_s"],
                      "trans": m["transicao"] if i else "corte", "cam": m["camera"], "ease": CURVAS[m["curva"]],
                      "base": round(base, 3), "fx": fx, "fy": fy, "visual": m["visual"],
                      "placa": md["tipo"] == "video"})
        if m["visual"] == "texto":  # cartela: cor de acento cheia (nunca um fundo escuro vazio)
            midia_html = f'<div class="solido" style="background:{_esc(fundo_cartela)}"></div>'
        elif md["tipo"] == "video":
            inicio_midia = max(0.0, vis_ini - md["inicio_s"])
            midia_html = (f'<video id="v{i}" class="clip" src="{md["src"]}" muted playsinline '
                          f'data-start="{vis_ini:.3f}" data-duration="{max(0.04, vis_fim - vis_ini):.3f}" '
                          f'data-media-start="{inicio_midia:.3f}" data-track-index="{2 + i % 2}"></video>')
        else:
            midia_html = f'<img id="im{i}" src="{md["src"]}#p{i}" alt="">'
        html_shots.append(f'<div class="shot" id="s{i}"><div class="cam" id="c{i}" '
                          f'style="transform-origin:{fx * 100:.1f}% {fy * 100:.1f}%">{midia_html}</div></div>')

    # ---------- texto na tela e números ----------
    textos, html_textos = [], []
    if vertical:
        tx0, tx1, ty0, ty1 = SEGURA_VERTICAL["texto"]
        lx0, lx1, _, ly1 = SEGURA_VERTICAL["legenda"]
    else:  # 80% (title-safe) no horizontal
        tx0, tx1, ty0, ty1 = int(W * 0.1), int(W * 0.9), int(H * 0.1), int(H * 0.72)
        lx0, lx1, ly1 = int(W * 0.1), int(W * 0.9), int(H * 0.9)
    largura_txt = (tx1 - tx0) * 0.96
    # quando cada texto entra e até quando pode ficar (o próximo texto manda; o último fica até o fim)
    entradas_txt = []
    for i, m in enumerate(edl):
        if m.get("texto") or m.get("numero"):
            sob_in = SOBREPOSICAO.get(m["transicao"], 0.0) if i else 0.0
            entradas_txt.append((i, m["inicio_s"] + sob_in / 2 + (0.05 if i else 0.1)))
    proxima_entrada = {i: (entradas_txt[j + 1][1] if j + 1 < len(entradas_txt) else total)
                       for j, (i, _) in enumerate(entradas_txt)}
    for i, m in enumerate(edl):
        tx, num = m.get("texto"), m.get("numero")
        sob_in = SOBREPOSICAO.get(m["transicao"], 0.0) if i else 0.0
        entra = m["inicio_s"] + sob_in / 2 + (0.05 if i else 0.0)
        n_palavras = len((tx or {}).get("conteudo", "").split()) if tx else 3
        leitura = max(0.5 + 0.3 * n_palavras + 0.25, 2.15 + 0.07 * n_palavras)  # título fica 2 s+ quando dá
        limite = proxima_entrada.get(i, total) - 0.08
        troca_cena = next((x["inicio_s"] for x in edl[i + 1:] if x["cena"] != m["cena"]), None)
        if troca_cena is not None:  # o texto é da cena: nunca atravessa para a próxima
            limite = min(limite, troca_cena - 0.12)
        ultimo = limite >= total - 0.1
        sai = (total - 0.05) if ultimo else min(limite, max(m["fim_s"] - 0.16, entra + leitura))
        if m["visual"] == "texto" and i + 1 < len(edl):  # texto da cartela sai antes da cartela
            sob_prox = SOBREPOSICAO.get(edl[i + 1]["transicao"], 0.0)
            sai = min(sai, edl[i + 1]["inicio_s"] - sob_prox / 2 - 0.3)
        cor = m.get("cor") or acento
        if num:
            valor = num["valor"]
            casas = int(num.get("casas") or 0)
            num = dict(num, sufixo=(num.get("sufixo") or "").upper(), prefixo=(num.get("prefixo") or "").upper())
            final = f'{num.get("prefixo", "")}{valor:,.{casas}f}{num.get("sufixo", "")}'.replace(",", "X").replace(
                ".", ",").replace("X", ".")
            tam = ajustar_fonte(final, arq_tit, int(H * (0.13 if not vertical else 0.085)), 40, largura_txt)
            rot = _esc(num.get("rotulo", "")[:50])
            html_textos.append(
                f'<div class="numero" id="n{i}"><div class="escurece"></div><div class="caixa">'
                f'<div class="num-valor" id="nv{i}" style="font-size:{tam}px;color:{_esc(cor)}">0</div>'
                f'<div class="num-rotulo" style="font-size:{max(int(min(W, H) * 0.05), int(tam * 0.36))}px">{rot}</div></div></div>')
            textos.append({"i": i, "tipo": "numero", "entra": round(entra, 3), "sai": round(sai, 3),
                           "valor": valor, "casas": casas, "pre": num.get("prefixo", ""),
                           "suf": num.get("sufixo", "")})
            continue
        if not tx:
            continue
        conteudo = tx["conteudo"].upper() if caixa_alta and tx["estilo"] != "maquina" else tx["conteudo"]
        palavras = conteudo.split()
        grande = m["visual"] == "texto" or tx["estilo"] == "impacto"
        base_px = int(H * (0.11 if grande else 0.075)) if not vertical else int(W * (0.14 if grande else 0.09))
        tam, linhas = ajustar_bloco(palavras, arq_tit, base_px, int(min(W, H) * 0.05), largura_txt,
                                    2 if len(palavras) <= 6 else 3)
        destaque = re.sub(r"[^\w]", "", (tx.get("destaque") or "").lower())
        spans, j = [], 0
        for linha in linhas:
            partes = []
            for w in linha:
                alvo = re.sub(r"[^\w]", "", w.lower())
                if destaque and alvo == destaque:
                    mk = f'<i class="mk" id="mk{i}"></i>' if tx["estilo"] == "destaque" else ""
                    partes.append(f'<span class="w hl" id="t{i}w{j}">{mk}{_esc(w)}</span>')
                else:
                    partes.append(f'<span class="w" id="t{i}w{j}">{_esc(w)}</span>')
                j += 1
            spans.append(f'<div class="linha">{" ".join(partes)}</div>')
        falas = []
        if tx["estilo"] == "revelar":  # cada palavra escurece quando é dita (casada pela fala, em ordem)
            import unicodedata

            def _n(w):
                return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", w.lower()).encode("ascii", "ignore").decode())
            faladas = [(_n(w), a) for w, a, _b in palavras_globais if a >= entra - 0.3]
            pos = 0
            for k_w, w in enumerate(palavras):
                alvo_w, achou = _n(w), None
                for q in range(pos, min(len(faladas), pos + 12)):
                    if alvo_w and faladas[q][0] == alvo_w:
                        achou, pos = faladas[q][1], q + 1
                        break
                falas.append(round(achou if achou is not None else entra + 0.25 * k_w, 3))
        textos.append({"i": i, "tipo": tx["estilo"], "entra": round(entra, 3), "sai": round(sai, 3),
                       "n": j, "pos": tx["posicao"], "falas": falas})
        marcador = ""
        altura_bloco = tam * 1.05 * len(linhas)
        if tx["posicao"] == "topo":
            topo = ty0 + int(H * 0.02)
        elif tx["posicao"] == "base":
            topo = ty1 - altura_bloco - 12
        else:  # centro e esquerda: meio da área segura de texto
            topo = (ty0 + ty1) / 2 - altura_bloco / 2
        alinhar = "left" if tx["posicao"] == "esquerda" else "center"
        amostra = fontes_midia[m["cena"]].get("amostra") if m["visual"] != "texto" else None
        tipo_fundo = "escuro" if m["visual"] == "texto" else _fundo_regiao(
            amostra, tx0 / W, max(ty0, topo) / H, tx1 / W, min(H, max(ty0, topo) + altura_bloco) / H)
        claro = tipo_fundo == "claro"
        if tipo_fundo == "liso_claro":  # papel/creme: tinta escura direto, sem caixa (como editorial impresso)
            cor = cor_legivel(cor)
        cor_tinta = (f"color:{tinta_cartela};text-shadow:none;" if m["visual"] == "texto"
                     else ("color:#121213;text-shadow:none;" if tipo_fundo == "liso_claro" else ""))
        if m["visual"] == "texto" and tinta_cartela == "#111111":
            cor = "#FFFFFF" if cor.upper() == acento.upper() else cor  # destaque não some na cartela da mesma cor
        if tx.get("rotulo"):
            marcador = f'<div class="rotulo" id="r{i}">{_esc(tx["rotulo"].upper())}</div>'
        html_textos.append(f'<div class="tx{" escuro" if claro else ""}{" esq" if alinhar == "left" else ""}" id="t{i}" style="{cor_tinta}font-size:{tam}px;left:{tx0}px;width:{tx1 - tx0}px;'
                           f'top:{max(ty0, topo):.0f}px;text-align:{alinhar};--acento:{_esc(cor)}">'
                           f'{marcador}{"".join(spans)}</div>')

    # ---------- legendas palavra por palavra ----------
    por_grupo = int(estilo.get("por_grupo") or (3 if vertical else 5))
    grupos = grupos_de_legenda(palavras_globais, por_grupo, max_grupo=4 if vertical else 6)
    tam_leg_base = int(W * 0.074) if vertical else int(H * 0.062)
    max_leg = (lx1 - lx0) * 0.86  # folga para o destaque (escala 1,08) e o contorno
    caixa_y = ((ly1 - H * 0.08) / H, ly1 / H)
    legendas, html_leg = [], []
    for g_i, g in enumerate(grupos):
        ws = [w[0].upper() if caixa_alta else w[0] for w in g]
        tam, _ = ajustar_bloco(ws, arq_leg, tam_leg_base, int(min(W, H) * 0.052), max_leg, 2)
        ini = g[0][1] - 0.04
        fim = g[-1][2] + 0.25
        if g_i + 1 < len(grupos):
            proximo = grupos[g_i + 1][0][1] - 0.06
            fim = proximo if proximo - g[-1][2] < 0.7 else min(fim + 0.3, proximo)
        palavras_js = []
        spans = []
        for j, (w, wi, wf) in enumerate(g):
            spans.append(f'<span class="lw" id="g{g_i}w{j}">{_esc(ws[j])}</span>')  # espaço via margem
            palavras_js.append(round(wi, 3))
        legendas.append({"g": g_i, "ini": round(max(0.0, ini), 3), "fim": round(max(ini + 0.2, fim), 3),
                         "ws": palavras_js})
        # Todos os planos que aparecem atrás da legenda (inclusive na transição): tinta sem caixa
        # só se todos forem papel liso; se algum for claro, caixa escura.
        planos = [sh for sh in shots if sh["ini"] < fim and sh["fim"] > ini] or shots[:1]
        fundos = [("escuro" if sh["visual"] == "texto" else
                   _fundo_regiao(fontes_midia[edl[sh["i"]]["cena"]].get("amostra"), lx0 / W, caixa_y[0],
                                 lx1 / W, caixa_y[1])) for sh in planos]
        if any(t["tipo"] == "numero" and t["entra"] < fim and t["sai"] > ini for t in textos):
            fundos.append("claro")  # o número escurece a tela inteira: papel deixa de ser papel
        fundo_leg = ("liso_claro" if fundos and all(f == "liso_claro" for f in fundos)
                     else "claro" if any(f in ("claro", "liso_claro") for f in fundos) else "escuro")
        classe = {"claro": " escuro", "liso_claro": " tinta"}.get(fundo_leg, "")
        legendas[-1]["tinta"] = fundo_leg == "liso_claro"
        html_leg.append(f'<div class="leg{classe}" id="g{g_i}" style="font-size:{tam}px">'
                        f'<span class="caixa">{" ".join(spans)}</span></div>')
    brilho = sum(_luminancia_faixa(f.get("amostra"), *caixa_y) for f in fontes_midia) / max(1, len(fontes_midia))
    sombra_forte = brilho > 140

    # ---------- HTML ----------
    base_legenda = H - ly1 + int(H * 0.014)
    css = f"""
@font-face{{font-family:"{fam_tit}";src:url("assets/fonts/{arq_tit}")}}
@font-face{{font-family:"{fam_leg}";src:url("assets/fonts/{arq_leg}")}}
@font-face{{font-family:"Share Tech Mono";src:url("assets/fonts/ShareTechMono-Regular.ttf")}}
html,body{{margin:0;width:{W}px;height:{H}px;background:#000;overflow:hidden}}
#root{{position:relative;width:{W}px;height:{H}px;overflow:hidden;background:{fundo}}}
.shot{{position:absolute;inset:0;visibility:hidden;opacity:0;overflow:hidden;will-change:transform,filter}}
.cam{{position:absolute;inset:0}}
.cam img,.cam video{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}}
.solido{{position:absolute;inset:0}}
.tx{{position:absolute;font-family:"{fam_tit}";color:{cor_txt};line-height:1.02;
  z-index:60;visibility:hidden;opacity:0;letter-spacing:.01em;
  text-shadow:0 6px 24px rgba(0,0,0,.55),0 2px 4px rgba(0,0,0,.6)}}
.tx .linha{{display:block}}
.tx .w{{display:inline-block;position:relative;isolation:isolate;margin:0 .03em;will-change:transform,filter,opacity}}
.tx .hl{{color:var(--acento)}}
.tx .rotulo{{font-family:"Share Tech Mono",monospace;font-size:.2em;letter-spacing:.12em;opacity:.75;margin-bottom:.35em}}
.tx .mk{{position:absolute;left:-.12em;right:-.12em;top:.5em;height:.48em;background:var(--acento);opacity:.45;
  transform-origin:0 50%;z-index:-1;border-radius:.06em}}
.tx .hl:has(.mk){{color:{cor_txt}}}
.numero{{position:absolute;inset:0;z-index:55;visibility:hidden;opacity:0}}
.numero .caixa{{position:absolute;left:{tx0}px;width:{tx1 - tx0}px;top:{ty0}px;height:{ty1 - ty0}px;display:flex;
  flex-direction:column;align-items:center;justify-content:center;text-align:center}}
.numero .escurece{{position:absolute;inset:0;background:radial-gradient(ellipse at center,rgba(0,0,0,.62),rgba(0,0,0,.35))}}
.num-valor{{position:relative;font-family:"{fam_tit}";line-height:1;text-shadow:0 8px 30px rgba(0,0,0,.5)}}
.num-rotulo{{position:relative;font-family:"{fam_leg}";color:{cor_txt};margin-top:.4em;max-width:100%;
  text-transform:uppercase;letter-spacing:.04em}}
.leg{{position:absolute;left:{lx0}px;width:{lx1 - lx0}px;bottom:{base_legenda}px;text-align:center;font-family:"{fam_leg}";
  color:{cor_txt};z-index:80;visibility:hidden;opacity:0;line-height:1.08;box-sizing:border-box;
  paint-order:stroke fill;-webkit-text-stroke:{max(4, int(W * 0.006))}px rgba(0,0,0,.92);
  text-shadow:0 4px {18 if sombra_forte else 10}px rgba(0,0,0,{0.9 if sombra_forte else 0.6})}}
.lw{{display:inline-block;margin:0 .07em}}
.leg.tinta{{color:#121213;-webkit-text-stroke:0;text-shadow:none}}
.leg.escuro .caixa{{background:rgba(8,8,10,.86);padding:.16em .3em .12em;border-radius:.12em;
  -webkit-box-decoration-break:clone;box-decoration-break:clone}}
.tx.escuro .linha{{display:table;margin:.06em auto;background:rgba(8,8,10,.84);padding:.26em .3em .22em;line-height:1.12;border-radius:.1em}}
.tx.esq.escuro .linha{{margin-left:0}}
#flash{{position:absolute;inset:0;background:#fff;z-index:90;opacity:0;visibility:hidden}}
#dip{{position:absolute;inset:0;background:#000;z-index:89;opacity:0;visibility:hidden}}
#luz{{position:absolute;inset:-20%;z-index:88;opacity:0;visibility:hidden;mix-blend-mode:screen;
  background:radial-gradient(circle at 30% 50%,rgba(255,170,80,.95),rgba(255,90,40,.4) 35%,transparent 60%)}}
"""
    audio_html = ""
    if audio is not None and Path(audio).exists():  # a mixagem do LampWorks, para a prévia e o check terem som
        alvo_a = assets / f"mix{Path(audio).suffix}"
        shutil.copyfile(audio, alvo_a)
        audio_html = (f'<audio id="mix" class="clip" src="assets/{alvo_a.name}" data-start="0" '
                      f'data-duration="{total:.3f}" data-track-index="9" data-volume="1"></audio>')
    acento_claro = cor_legivel(acento, "#E2DED6", 4.6)  # legenda é texto pequeno: AA pede 4,5:1 no papel
    dados = {"W": W, "H": H, "total": round(total, 3), "acento_claro": acento_claro, "shots": shots, "textos": textos, "legendas": legendas,
             "acento": acento, "cor": cor_txt}
    js = _RUNTIME.replace("__DADOS__", json.dumps(dados, ensure_ascii=False))
    pagina = f"""<!doctype html>
<html lang="pt"><head><meta charset="UTF-8"><meta name="viewport" content="width={W}, height={H}">
<script src="assets/vendor/gsap.min.js"></script><style>{css}</style></head>
<body><div id="root" data-composition-id="main" data-start="0" data-duration="{total:.3f}" data-fps="{fps}"
 data-width="{W}" data-height="{H}">
{chr(10).join(html_shots)}
{chr(10).join(html_textos)}
{chr(10).join(html_leg)}
<div id="dip"></div><div id="luz"></div><div id="flash"></div>
{audio_html}
</div>
<script>{js}</script></body></html>"""
    pagina = hyperframes.checar_html(pagina)
    (pasta / "index.html").write_text(pagina, encoding="utf-8")
    (pasta / "hyperframes.json").write_text(json.dumps({"name": "lampworks-video", "width": W, "height": H}),
                                            encoding="utf-8")
    (pasta / "edicao_compositor.json").write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    return pasta / "index.html"


def renderizar(pasta: Path, destino: Path, fps: int, qualidade: str = "standard") -> Path:
    """Render local do projeto (vídeo sem som; o som entra depois, mixado pelo LampWorks)."""
    from lampworks import hyperframes, midia

    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_suffix(".hf.mp4")
    proc = hyperframes.executar(["render", "-o", str(parcial), "--quality", qualidade, "--fps", str(fps), "--quiet"],
                                Path(pasta), tempo=7200)
    if proc.returncode != 0 or not parcial.exists():
        raise ErroCompositor(f"O render do HyperFrames falhou: {(proc.stderr or proc.stdout)[-1500:]}")
    # tira qualquer faixa de áudio que o render tenha posto (o som final é o do LampWorks)
    midia.ffmpeg("-i", str(parcial), "-an", "-c:v", "copy", str(destino), tempo_limite=600)
    parcial.unlink(missing_ok=True)
    return destino


def verificar(pasta: Path) -> dict:
    """`hyperframes check`: erros de contrato e avisos de ofício (trecho morto, texto pequeno, linha sem tempo de
    leitura, quadro 0 vazio, fora da área segura)."""
    from lampworks import hyperframes

    proc = hyperframes.executar(["check", "--json"], Path(pasta), tempo=600)
    dado = hyperframes._json_saida(proc) or {}
    return {"ok": proc.returncode == 0, "resultado": dado, "saida": (proc.stdout or proc.stderr)[-3000:]}


_RUNTIME = r"""
(function(){
const D = __DADOS__;
const W = D.W, H = D.H;
const tl = gsap.timeline({paused:true});
const $ = (id) => document.getElementById(id);
const BLUR = (px) => "blur(" + px + "px)";
// semente fixa: tremor de câmera igual em todo render
let semente = 7;
const rnd = () => { semente = (semente * 16807) % 2147483647; return (semente - 1) / 2147483646; };

D.shots.forEach((s) => {
  const el = $("s" + s.i), cam = $("c" + s.i);
  const dur = Math.max(0.05, s.fim - s.ini);
  tl.set(el, {autoAlpha: 1, zIndex: 10 + s.i, x: 0, scale: 1, filter: "none", clipPath: "none"}, s.ini);
  tl.set(el, {autoAlpha: 0}, s.fim);
  // câmera dentro do plano
  const b = s.base, amp = s.placa ? 0.018 : 0.035;  // placa animada já tem câmera própria: aqui é só um toque
  const de = {scale: b, x: 0, y: 0}, para = {scale: b, x: 0, y: 0};
  const zoom = s.placa ? 1.04 : 1.09;
  if (s.cam === "push_in") { para.scale = b * zoom; }
  else if (s.cam === "pull_out") { de.scale = b * (zoom + 0.01); }
  else if (s.cam === "pan_esquerda") { de.scale = para.scale = b * 1.08; de.x = W * amp; para.x = -W * amp; }
  else if (s.cam === "pan_direita") { de.scale = para.scale = b * 1.08; de.x = -W * amp; para.x = W * amp; }
  else if (s.cam === "subir") { de.scale = para.scale = b * 1.08; de.y = H * amp; para.y = -H * amp; }
  else if (s.cam === "descer") { de.scale = para.scale = b * 1.08; de.y = -H * amp; para.y = H * amp; }
  else if (s.cam === "deriva") { para.scale = b * 1.035; para.x = -W * 0.012; }
  if (s.cam === "tremor") {
    tl.set(cam, {scale: b * 1.06, x: 0, y: 0}, s.ini);
    for (let t = 0; t < dur; t += 0.12) {
      tl.to(cam, {x: (rnd() - 0.5) * W * 0.012, y: (rnd() - 0.5) * H * 0.012, rotation: (rnd() - 0.5) * 0.6,
                  duration: 0.12, ease: "sine.inOut"}, s.ini + t);
    }
  } else if (s.cam !== "parada") {
    tl.fromTo(cam, de, Object.assign({}, para, {duration: dur, ease: s.ease}), s.ini);
  } else {
    tl.set(cam, de, s.ini);
  }
  // transição de entrada (o plano anterior sai junto)
  const c = s.corte, prev = s.i > 0 ? $("s" + (s.i - 1)) : null;
  const meia = (c - s.ini);
  switch (s.trans) {
    case "punch_in":
      tl.fromTo(cam, {scale: b * 1.12}, {scale: b * 1.06, duration: 0.25, ease: "expo.out"}, c);
      break;
    case "whip":
      if (prev) tl.to(prev, {x: -W * 0.55, filter: BLUR(22), duration: meia, ease: "power3.in"}, s.ini);
      tl.fromTo(el, {x: W * 0.5, filter: BLUR(22)}, {x: 0, filter: BLUR(0), duration: meia + 0.05, ease: "expo.out"}, c);
      break;
    case "push":
      if (prev) tl.to(prev, {x: -W, duration: meia * 2, ease: "power3.inOut"}, s.ini);
      tl.fromTo(el, {x: W}, {x: 0, duration: meia * 2, ease: "power3.inOut"}, s.ini);
      break;
    case "zoom_through":
      if (prev) tl.to(prev, {scale: 2.6, autoAlpha: 0, filter: BLUR(14), duration: meia + 0.04, ease: "power3.in"}, s.ini);
      // o plano novo chega GRANDE e assenta (nunca menor que o quadro: a borda não pode aparecer)
      tl.fromTo(el, {scale: 1.3, filter: BLUR(12)}, {scale: 1, filter: BLUR(0), duration: meia + 0.12, ease: "expo.out"}, c - 0.04);
      break;
    case "blur_swap":
      if (prev) tl.to(prev, {opacity: 0, filter: BLUR(8), duration: meia, ease: "power2.in"}, s.ini);
      tl.fromTo(el, {opacity: 0, filter: BLUR(8)}, {opacity: 1, filter: BLUR(0), duration: meia + 0.03, ease: "power2.out"}, s.ini + 0.05);
      break;
    case "iris":
      tl.fromTo(el, {clipPath: "circle(0% at " + s.fx * 100 + "% " + s.fy * 100 + "%)"},
                {clipPath: "circle(150% at " + s.fx * 100 + "% " + s.fy * 100 + "%)", duration: meia * 2, ease: "power2.inOut"}, s.ini);
      break;
    case "wipe":
      tl.fromTo(el, {clipPath: "inset(0% 0% 0% 100%)"}, {clipPath: "inset(0% 0% 0% 0%)", duration: meia * 2, ease: "power3.inOut"}, s.ini);
      break;
    case "luz":
      tl.fromTo(el, {opacity: 0}, {opacity: 1, duration: meia * 2, ease: "power1.inOut"}, s.ini);
      tl.set($("luz"), {autoAlpha: 0, x: -W * 0.4}, s.ini);
      tl.to($("luz"), {autoAlpha: 0.9, x: 0, duration: meia, ease: "power2.out"}, s.ini);
      tl.to($("luz"), {autoAlpha: 0, x: W * 0.4, duration: meia, ease: "power2.in"}, c);
      break;
    case "flash":
      tl.set($("flash"), {autoAlpha: 0}, c - 0.09);
      tl.to($("flash"), {autoAlpha: 1, duration: 0.08, ease: "power2.in"}, c - 0.08);
      tl.to($("flash"), {autoAlpha: 0, duration: 0.2, ease: "power2.out"}, c);
      break;
    case "dip":
      tl.set($("dip"), {autoAlpha: 0}, c - 0.11);
      tl.to($("dip"), {autoAlpha: 0.45, duration: 0.1, ease: "power1.in"}, c - 0.1);
      tl.set($("dip"), {autoAlpha: 0}, c);
      break;
    case "glitch":
      [0, 0.04, 0.08, 0.12, 0.16].forEach((dt, k) => {
        tl.set(el, {x: (k % 2 ? -1 : 1) * W * 0.02 * (5 - k) / 5, filter: k < 4 ? "hue-rotate(" + (k * 70) + "deg) saturate(2)" : "none"}, c + dt);
      });
      tl.set(el, {x: 0, filter: "none"}, c + 0.2);
      break;
  }
});

D.textos.forEach((t) => {
  if (t.entra <= 0.001 && t.tipo !== "numero") {  // gancho: pousado no quadro 0 (thumbnail no feed)
    const box0 = $("t" + t.i);
    const ws0 = []; for (let j = 0; j < t.n; j++) ws0.push($("t" + t.i + "w" + j));
    tl.set(box0, {autoAlpha: 1}, 0);
    tl.set(ws0, {opacity: 1, scale: 1, filter: "none"}, 0);
    tl.fromTo(ws0, {scale: 1.06}, {scale: 1, duration: 0.5, ease: "expo.out", stagger: 0.03}, 0);
    const sai0 = Math.max(0.6, t.sai - 0.12);
    tl.to(ws0, {opacity: 0, filter: BLUR(6), duration: 0.12, ease: "power2.in", stagger: 0.02}, sai0);
    tl.set(box0, {autoAlpha: 0}, sai0 + 0.12 + ws0.length * 0.02);
    return;
  }
  if (t.tipo === "numero") {
    const box = $("n" + t.i), val = $("nv" + t.i);
    const o = {v: 0};
    const fmt = (v) => t.pre + v.toFixed(t.casas).replace(".", ",").replace(/\B(?=(\d{3})+(?!\d))/g, ".") + t.suf;
    tl.set(box, {autoAlpha: 0}, 0);
    tl.fromTo(box, {autoAlpha: 0}, {autoAlpha: 1, duration: 0.18, ease: "power2.out"}, t.entra);
    tl.set(o, {v: 0, onUpdate: () => { val.textContent = fmt(o.v); }}, t.entra);
    const conta = Math.min(1.4, Math.max(0.6, (t.sai - t.entra) * 0.45));
    tl.to(o, {v: t.valor, duration: conta, ease: "power3.out", onUpdate: () => { val.textContent = fmt(o.v); }}, t.entra);
    tl.fromTo(val, {scale: 0.9}, {scale: 1, duration: conta, ease: "power3.out"}, t.entra);
    tl.fromTo(val, {scale: 1.12}, {scale: 1, duration: 0.35, ease: "back.out(2)"}, t.entra + conta);
    tl.to(box, {autoAlpha: 0, duration: 0.15, ease: "power2.in"}, t.sai);
    return;
  }
  const box = $("t" + t.i);
  const ws = []; for (let j = 0; j < t.n; j++) ws.push($("t" + t.i + "w" + j));
  tl.set(box, {autoAlpha: 1}, t.entra);
  const passo = {impacto: 0.07, palavra_a_palavra: 0.067, desfoque: 0, maquina: 0.045, destaque: 0.05, slot: 0.08}[t.tipo] || 0.067;
  const rot = $("r" + t.i);
  if (rot) tl.fromTo(rot, {opacity: 0, y: 8}, {opacity: 0.75, y: 0, duration: 0.2, ease: "power2.out"}, t.entra);
  if (t.tipo === "revelar") {  // a frase inteira aparece clara e cada palavra escurece quando é dita
    tl.fromTo(ws, {opacity: 0, filter: BLUR(6)}, {opacity: 0.28, filter: BLUR(0), duration: 0.2, ease: "power2.out"}, t.entra);
    ws.forEach((w, j) => {
      tl.to(w, {opacity: 1, duration: 0.09, ease: "power2.out"}, Math.max(t.entra + 0.1, (t.falas || [])[j] || t.entra));
    });
    const saiR = Math.max(t.entra + 0.4, t.sai - 0.12);
    tl.to(ws, {opacity: 0, filter: BLUR(6), duration: 0.12, ease: "power2.in", stagger: 0.02}, saiR);
    if (rot) tl.to(rot, {opacity: 0, duration: 0.1}, saiR);
    tl.set(box, {autoAlpha: 0}, saiR + 0.12 + ws.length * 0.02);
    return;
  }
  ws.forEach((w, j) => {
    const em = t.entra + j * passo;
    if (t.tipo === "impacto") {
      tl.fromTo(w, {opacity: 0, scale: 1.4, filter: BLUR(10)}, {opacity: 1, scale: 1, filter: BLUR(0), duration: 0.24, ease: "expo.out"}, em);
    } else if (t.tipo === "desfoque") {
      tl.fromTo(w, {opacity: 0, filter: BLUR(9)}, {opacity: 1, filter: BLUR(0), duration: 0.2, ease: "power2.out"}, t.entra);
    } else if (t.tipo === "maquina") {
      tl.fromTo(w, {opacity: 0}, {opacity: 1, duration: 0.01}, em);
    } else if (t.tipo === "slot") {
      tl.fromTo(w, {opacity: 0, yPercent: 80, filter: BLUR(6)}, {opacity: 1, yPercent: 0, filter: BLUR(0), duration: 0.3, ease: "back.out(1.6)"}, em);
    } else {
      tl.fromTo(w, {opacity: 0, filter: BLUR(6)}, {opacity: 1, filter: BLUR(0), duration: 0.14, ease: "power2.out"}, em);
    }
  });
  const mk = $("mk" + t.i);
  if (mk) tl.fromTo(mk, {scaleX: 0}, {scaleX: 1, duration: 0.35, ease: "power3.out"}, t.entra + ws.length * passo);
  // pousou: fica parado; sai rápido (40–50% do tempo de entrada), palavra a palavra
  const sai = Math.max(t.entra + 0.4, t.sai - 0.12);
  tl.to(ws, {opacity: 0, filter: BLUR(6), duration: 0.12, ease: "power2.in", stagger: 0.02}, sai);
  if (mk) tl.to(mk, {opacity: 0, duration: 0.1}, sai);
  tl.set(box, {autoAlpha: 0}, sai + 0.12 + ws.length * 0.02);
});

D.legendas.forEach((g) => {
  const box = $("g" + g.g);
  tl.set(box, {autoAlpha: 1}, g.ini);
  tl.fromTo(box, {y: 14}, {y: 0, duration: 0.16, ease: "power3.out"}, g.ini);
  g.ws.forEach((t0, j) => {
    const w = $("g" + g.g + "w" + j);
    const base = g.tinta ? "#121213" : D.cor;
    tl.set(w, {color: base, scale: 1}, g.ini);
    tl.to(w, {color: g.tinta ? D.acento_claro : D.acento, scale: 1.08, duration: 0.08, ease: "power2.out"}, Math.max(g.ini, t0));
    if (j + 1 < g.ws.length) tl.to(w, {color: base, scale: 1, duration: 0.08}, g.ws[j + 1]);
  });
  tl.to(box, {opacity: 0, duration: 0.1, ease: "power2.in"}, g.fim - 0.1);
  tl.set(box, {autoAlpha: 0}, g.fim);
});

tl.set({}, {}, D.total);
window.__timelines = window.__timelines || {};
window.__timelines["main"] = tl;
})();
"""
