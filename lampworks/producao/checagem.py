"""Etapa 10: checagem final antes de liberar para o upload."""

from __future__ import annotations

import re
from pathlib import Path

from lampworks import midia


CONTEXTUAIS = {"arte_2d": "arte original", "arte_3d": "arte 3D", "agente": "imagem do agente",
               "pexels": "foto do Pexels", "pixabay": "foto do Pixabay",
               "banco_aberto": "mídia com licença aberta (Openverse, Commons, NASA, Met)"}


def _assinatura(caminho: str):
    """Média e desvio do quadro em tons de cinza + hash de média (8x8) para achar cenas repetidas."""
    import numpy as np
    from PIL import Image

    with Image.open(caminho) as img:
        cinza = img.convert("L")
        arr = np.asarray(cinza.resize((160, 90)), dtype=np.float32)
        mini = np.asarray(cinza.resize((8, 8)), dtype=np.float32)
    return float(arr.std()), tuple((mini > mini.mean()).flatten().tolist())


def checar_cenas(cenas: list[dict]) -> tuple[list[dict], list[dict]]:
    """Validação visual de cada cena. Devolve (itens gerais, resultado por cena)."""
    por_cena, genericas, vazias, hashes = [], [], [], {}
    for c in cenas:
        problemas = []
        fonte = c.get("fonte", "?")
        if fonte not in CONTEXTUAIS:
            problemas.append("fundo genérico: a cena não tem arte, imagem ou foto ligada à narração")
            genericas.append(c["indice"] + 1)
        desvio, h = (0.0, None)
        if c.get("quadro") and Path(c["quadro"]).exists():
            desvio, h = _assinatura(c["quadro"])
            if desvio < 6:
                problemas.append("quadro quase liso: sem conteúdo visual")
                vazias.append(c["indice"] + 1)
        else:
            problemas.append("quadro da cena não existe")
            vazias.append(c["indice"] + 1)
        if h is not None:
            hashes.setdefault(h, []).append(c["indice"] + 1)
        por_cena.append({"indice": c["indice"], "fonte": fonte, "origem": CONTEXTUAIS.get(fonte, "genérica"),
                         "contraste": round(desvio, 1), "ok": not problemas, "problemas": problemas})
    repetidas = [v for v in hashes.values() if len(v) > 1]
    itens = [
        {"nome": "Cenas com visual da narração", "ok": not genericas, "grave": True,
         "detalhe": "todas as cenas têm arte, imagem ou foto" if not genericas else
         f"cenas genéricas: {', '.join(map(str, genericas))} (mande arte para elas e use corrigir_cena)"},
        {"nome": "Cenas com conteúdo", "ok": not vazias, "grave": True,
         "detalhe": "nenhuma cena vazia" if not vazias else f"cenas vazias: {', '.join(map(str, vazias))}"},
        {"nome": "Cenas variadas", "ok": not repetidas, "grave": False,
         "detalhe": "nenhuma cena repetida" if not repetidas else
         "cenas muito parecidas: " + "; ".join("/".join(map(str, r)) for r in repetidas)},
    ]
    return itens, por_cena


def checar(video: Path, duracao_alvo: int, formato: str, legenda_cabe: bool, largura: int | None = None,
           altura: int | None = None, fps: int | None = None, cenas: list[dict] | None = None,
           clipes: list[Path] | None = None, duracoes: list[float] | None = None) -> dict:
    """Devolve {'ok': bool, 'itens': [{nome, ok, detalhe, grave}], 'cenas': [...]}."""
    itens = []

    def item(nome, ok, detalhe, grave=True):
        itens.append({"nome": nome, "ok": bool(ok), "detalhe": detalhe, "grave": grave})

    info = midia.sondar(video)
    dur = info["duracao_s"]
    if formato == "short":
        item("Duração de Short", dur <= 180, f"{dur:.1f} s (máximo 180 s)")
        item("Vídeo vertical", info["altura"] > info["largura"], f"{info['largura']}×{info['altura']}")
    else:
        item("Vídeo horizontal", info["largura"] > info["altura"], f"{info['largura']}×{info['altura']}")
    desvio = abs(dur - duracao_alvo) / max(1, duracao_alvo)
    item("Duração perto do alvo", desvio <= 0.5, f"{dur:.1f} s para alvo de {duracao_alvo} s", grave=False)

    proc = midia.ffmpeg("-i", str(video), "-vf", "blackdetect=d=1.0:pix_th=0.03",
                        "-af", "silencedetect=n=-45dB:d=2.5", "-f", "null", "-", tempo_limite=3600)
    pretos = re.findall(r"black_start:([\d.]+)", proc.stderr)
    silencios = re.findall(r"silence_start: ([\d.]+)", proc.stderr)
    item("Sem tela preta", not pretos,
         "nenhum trecho preto" if not pretos else f"tela preta em {', '.join(pretos[:3])} s")
    item("Sem silêncio longo", not silencios,
         "nenhum silêncio de 2,5 s ou mais" if not silencios else f"silêncio em {', '.join(silencios[:3])} s")
    item("Legenda dentro da tela", legenda_cabe, "todas as palavras cabem na área segura"
         if legenda_cabe else "alguma palavra é larga demais para a tela")
    lufs = midia.loudness(video) if info["tem_audio"] else None
    item("Volume no padrão (-14 LUFS)", lufs is not None and -16.5 <= lufs <= -11.5,
         f"{lufs:.1f} LUFS" if lufs is not None else "sem áudio")
    if largura and altura:
        item("Resolução", (info["largura"], info["altura"]) == (largura, altura),
             f"{info['largura']}×{info['altura']} (esperado {largura}×{altura})")
    if fps:
        item("Taxa de quadros", abs(info["fps"] - fps) < 0.5, f"{info['fps']:.2f} fps (esperado {fps})")
    item("Tem áudio", info["tem_audio"], "faixa de áudio presente" if info["tem_audio"] else "vídeo sem áudio")
    item("Codec H.264", info.get("codec", "h264") == "h264", f"codec {info.get('codec', 'h264')}")
    por_cena = []
    if cenas is not None:
        itens_cenas, por_cena = checar_cenas(cenas)
        itens += itens_cenas
    itens += integridade(video)
    if clipes and duracoes and all(c.exists() for c in clipes):
        itens_mov, movs = movimento_das_cenas(clipes, duracoes)
        itens += itens_mov
        for c in por_cena:
            extra = next((m for m in movs if m["indice"] == c["indice"]), None)
            if extra:
                c["movimento"] = extra["movimento"]
    return {"ok": all(i["ok"] for i in itens if i["grave"]), "duracao_s": round(dur, 2), "itens": itens,
            "cenas": por_cena}


# ---------------------------------------------------------------- integridade, áudio e ritmo

def integridade(video: Path) -> list[dict]:
    """Decodifica o vídeo inteiro: quadro corrompido ou áudio quebrado aparecem como erro do decodificador."""
    proc = midia.ffmpeg("-v", "error", "-i", str(video), "-af", "astats=metadata=0:reset=0", "-f", "null", "-",
                        tempo_limite=3600)
    erros = [linha for linha in proc.stderr.splitlines() if linha.strip() and "astats" not in linha.lower()]
    picos = midia.ffmpeg("-i", str(video), "-vn", "-af", "astats=measure_overall=Peak_level:measure_perchannel=0",
                         "-f", "null", "-", tempo_limite=3600).stderr
    m = re.findall(r"Peak level dB:\s*(-?[\d.]+|-inf)", picos)
    pico = float(m[-1]) if m and m[-1] != "-inf" else -99.0
    return [
        {"nome": "Arquivo íntegro", "ok": not erros, "grave": True,
         "detalhe": "decodifica do início ao fim sem erro" if not erros else f"{len(erros)} erro(s): {erros[0][:120]}"},
        {"nome": "Sem clipping", "ok": pico <= -0.2, "grave": True, "detalhe": f"pico do áudio {pico:.1f} dBFS"},
    ]


def movimento_das_cenas(clipes: list[Path], duracoes: list[float]) -> tuple[list[dict], list[dict]]:
    """Mede quanto cada cena se mexe (diferença entre 3 quadros) e o ritmo da montagem."""
    import numpy as np
    from PIL import Image

    por_cena, paradas = [], []
    for k, (clipe, d) in enumerate(zip(clipes, duracoes)):
        quadros = []
        for frac in (0.15, 0.5, 0.85):
            alvo = clipe.with_name(f".mov_{k}_{int(frac * 100)}.png")
            midia.ffmpeg("-ss", f"{d * frac:.2f}", "-i", str(clipe), "-frames:v", "1", "-vf", "scale=160:-2",
                         str(alvo), tempo_limite=120)
            with Image.open(alvo) as img:
                quadros.append(np.asarray(img.convert("L"), dtype=np.float32))
            alvo.unlink(missing_ok=True)
        mov = float(np.mean([np.abs(a - b).mean() for a, b in zip(quadros, quadros[1:])]))
        if mov < 0.6:
            paradas.append(k + 1)
        por_cena.append({"indice": k, "movimento": round(mov, 2), "duracao_s": round(d, 2)})
    longas = [c["indice"] + 1 for c in por_cena if c["duracao_s"] > 14]
    itens = [
        {"nome": "Cenas com movimento", "ok": not paradas, "grave": False,
         "detalhe": "todas as cenas se mexem" if not paradas else f"cenas paradas: {', '.join(map(str, paradas))}"},
        {"nome": "Ritmo da montagem", "ok": not longas, "grave": False,
         "detalhe": "nenhuma cena passa de 14 s" if not longas else
         f"cenas longas (mais de 14 s, pense em dividir em planos): {', '.join(map(str, longas))}"},
    ]
    return itens, por_cena


def amostrar_quadros(video: Path, pasta: Path, quantidade: int = 12) -> dict:
    """Tira quadros espalhados pelo vídeo e monta uma folha de contato, para o diretor (Claude) olhar de verdade."""
    from PIL import Image, ImageDraw

    pasta.mkdir(parents=True, exist_ok=True)
    dur = midia.sondar(video)["duracao_s"]
    arquivos = []
    for i in range(quantidade):
        t = dur * (i + 0.5) / quantidade
        alvo = pasta / f"amostra_{i:02d}.jpg"
        midia.ffmpeg("-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1", "-vf", "scale=640:-2", "-q:v", "3",
                     str(alvo), tempo_limite=120)
        arquivos.append({"segundo": round(t, 2), "arquivo": str(alvo)})
    imgs = [Image.open(a["arquivo"]).convert("RGB") for a in arquivos]
    w, h = imgs[0].size
    colunas = 4
    folha = Image.new("RGB", (w * colunas, h * ((len(imgs) + colunas - 1) // colunas)), (8, 8, 8))
    d = ImageDraw.Draw(folha)
    for i, img in enumerate(imgs):
        x, y = (i % colunas) * w, (i // colunas) * h
        folha.paste(img, (x, y))
        d.rectangle((x, y, x + 86, y + 24), fill=(0, 0, 0))
        d.text((x + 6, y + 5), f"{arquivos[i]['segundo']:.1f}s", fill=(255, 255, 255))
    contato = pasta / "folha_de_contato.jpg"
    folha.save(contato, quality=88)
    return {"folha_de_contato": str(contato), "quadros": arquivos, "duracao_s": round(dur, 2)}
