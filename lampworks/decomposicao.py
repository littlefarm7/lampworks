"""Decomposição quadro a quadro de um vídeo de referência (4.0).

Mede, sem inventar: cortes e transições (seco, fade, dissolve, flash), movimento de câmera por plano
(parada, pan, tilt, zoom, tremida), movimento interno (o que se mexe dentro do quadro), cor, luz,
densidade de elementos, provável texto na tela e composição. Escolhe poucos quadros relevantes
(amostragem adaptativa) para o agente olhar, com o tempo de cada um.

O que é medido fica em "medido"; o que é interpretação fica em "hipotese". O agente confirma ou corrige
olhando os quadros e grava a timeline final com registrar_timeline.
"""
from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

import numpy as np

from lampworks import midia

LARGURA = 192  # resolução de análise: rápida e suficiente para movimento e cor


# ---------- leitura ----------

def _fps_analise(duracao: float) -> float:
    if duracao <= 90:
        return 12.0
    if duracao <= 600:
        return 8.0
    return 4.0


def ler_quadros(caminho: Path, fps: float, largura: int = LARGURA) -> tuple[np.ndarray, int, int]:
    """Quadros RGB pequenos, em fps constante, direto do FFmpeg (sem PyAV, sem OpenCV)."""
    info = midia.sondar(caminho)
    w0, h0 = int(info.get("largura") or 16), int(info.get("altura") or 9)
    altura = max(2, int(round(largura * h0 / max(w0, 1) / 2)) * 2)
    cmd = [midia._binario("ffmpeg"), "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(caminho),
           "-an", "-vf", f"fps={fps},scale={largura}:{altura}:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    bruto = subprocess.run(cmd, capture_output=True, timeout=3600).stdout
    n = len(bruto) // (largura * altura * 3)
    if n == 0:
        raise midia.ErroMidia("Não deu para ler os quadros do vídeo.")
    return np.frombuffer(bruto[: n * largura * altura * 3], dtype=np.uint8).reshape(n, altura, largura, 3), largura, altura


# ---------- medidas por quadro ----------

def _hist(q: np.ndarray) -> np.ndarray:
    """Histograma de cor 8x4x4 em HSV aproximado (normalizado)."""
    f = q.astype(np.float32) / 255
    mx, mn = f.max(axis=2), f.min(axis=2)
    s = np.where(mx > 0, (mx - mn) / (mx + 1e-6), 0)
    r, g, b = f[..., 0], f[..., 1], f[..., 2]
    d = mx - mn + 1e-6
    h = np.where(mx == r, ((g - b) / d) % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) / 6
    idx = (np.minimum(h * 8, 7).astype(int) * 16 + np.minimum(s * 4, 3).astype(int) * 4
           + np.minimum(mx * 4, 3).astype(int))
    hist = np.bincount(idx.ravel(), minlength=128).astype(np.float32)
    return hist / hist.sum()


def _cinza(q: np.ndarray) -> np.ndarray:
    return q.astype(np.float32) @ np.array([0.299, 0.587, 0.114], dtype=np.float32)


def _bordas(g: np.ndarray) -> np.ndarray:
    gx = np.abs(np.diff(g, axis=1, prepend=g[:, :1]))
    gy = np.abs(np.diff(g, axis=0, prepend=g[:1]))
    return gx + gy


def medidas_por_quadro(quadros: np.ndarray) -> dict[str, np.ndarray]:
    n = len(quadros)
    luz, sat, borda, texto, contraste, temp = (np.zeros(n, np.float32) for _ in range(6))
    hists = np.zeros((n, 128), np.float32)
    cinzas = []
    for i, q in enumerate(quadros):
        g = _cinza(q)
        cinzas.append(g)
        f = q.astype(np.float32)
        luz[i] = g.mean() / 255
        contraste[i] = g.std() / 255
        temp[i] = float((f[..., 0] - f[..., 2]).mean() / 255)
        mx, mn = f.max(axis=2), f.min(axis=2)
        sat[i] = float(((mx - mn) / (mx + 1)).mean())
        e = _bordas(g)
        borda[i] = float((e > 40).mean())
        texto[i] = _prob_texto(g, e)
        hists[i] = _hist(q)
    dif_hist = np.zeros(n, np.float32)
    dif_pix = np.zeros(n, np.float32)
    for i in range(1, n):
        dif_hist[i] = 0.5 * np.abs(hists[i] - hists[i - 1]).sum()
        dif_pix[i] = np.abs(cinzas[i] - cinzas[i - 1]).mean() / 255
    return {"luz": luz, "saturacao": sat, "bordas": borda, "contraste": contraste, "temperatura": temp, "texto": texto, "hists": hists,
            "dif_hist": dif_hist, "dif_pix": dif_pix, "cinzas": np.stack(cinzas)}


def _prob_texto(g: np.ndarray, e: np.ndarray) -> float:
    """Texto na tela tende a formar faixas horizontais com muitas bordas finas e alto contraste."""
    forte = e > 60
    linhas = forte.mean(axis=1)
    if linhas.max() < 0.08:
        return 0.0
    faixas = (linhas > 0.12).astype(int)
    trocas = int(np.abs(np.diff(faixas)).sum())
    alternancia = (np.abs(np.diff(forte.astype(np.int8), axis=1)).mean(axis=1) > 0.10).mean()
    return float(min(1.0, 0.5 * min(trocas, 8) / 8 + 0.5 * alternancia * 3))


# ---------- cortes e transições ----------

def _limiar(x: np.ndarray, k: float, minimo: float) -> float:
    med = float(np.median(x))
    mad = float(np.median(np.abs(x - med))) + 1e-6
    return max(minimo, med + k * 1.4826 * mad)


def detectar_transicoes(m: dict, fps: float) -> list[dict]:
    """Fronteiras entre planos, com o tipo de transição medido."""
    dh, dp, luz = m["dif_hist"], m["dif_pix"], m["luz"]
    n = len(dh)
    lim_corte = _limiar(dh[1:], 9, 0.30)
    eventos: list[dict] = []
    i = 1
    while i < n:
        if dh[i] >= lim_corte and (dp[i] > 0.02 or dh[i] > 0.6):
            # flash: quadro muito claro que volta logo
            if luz[i] > 0.85 and i + 2 < n and luz[i + 2] < luz[i] - 0.25:
                eventos.append({"quadro": i, "tipo": "flash", "duracao_s": round(2 / fps, 2)})
                i += 2
                continue
            eventos.append({"quadro": i, "tipo": "corte seco", "duracao_s": 0.0})
            i += max(2, int(fps * 0.25))
            continue
        i += 1
    # transições graduais: compara o quadro meio segundo antes com o meio segundo depois.
    # Um dissolve/fade faz um pico isolado nessa diferença; um pan faz um platô (não é transição).
    cinzas = m["cinzas"]
    k = max(2, int(round(fps * 0.4)))
    d2 = np.zeros(n, np.float32)
    for i in range(k, n - k):
        d2[i] = np.abs(cinzas[i + k] - cinzas[i - k]).mean() / 255
    base = d2[k:n - k] if n > 2 * k else d2
    lim_grad = max(0.06, float(np.median(base)) * 2.2)
    marcados = [e["quadro"] for e in eventos]
    i = k
    while i < n - k:
        if d2[i] >= lim_grad and d2[i] == d2[max(0, i - k): i + k + 1].max():
            lados = [d2[max(0, i - 3 * k)], d2[min(n - 1, i + 3 * k)]]
            isolado = d2[i] > 2.0 * max(min(lados), 0.01)
            if isolado and not any(abs(i - q) <= 2 * k for q in marcados):
                meia = d2[i] / 2
                a = i
                while a > 0 and d2[a - 1] > meia:
                    a -= 1
                b = i
                while b < n - 1 and d2[b + 1] > meia:
                    b += 1
                trecho = luz[max(0, i - k): i + k + 1]
                if trecho.min() < 0.06 and trecho.min() < min(trecho[0], trecho[-1]) - 0.1:
                    tipo = "fade pelo preto"
                elif trecho.max() > 0.94 and trecho.max() > max(trecho[0], trecho[-1]) + 0.1:
                    tipo = "fade pelo branco"
                elif _similar(m["hists"][max(0, i - 2 * k)], m["hists"][min(n - 1, i + 2 * k)]) > 0.85:
                    tipo = "mudança de conteúdo no mesmo fundo"
                else:
                    tipo = "dissolve"
                dur = max(1, (b - a + 1) - 2 * k + 2) / fps
                eventos.append({"quadro": i, "tipo": tipo, "duracao_s": round(min(dur, 3.0), 2)})
                marcados.append(i)
                i += 2 * k
                continue
        i += 1
    # dois cortes colados (menos de 0,5 s) são uma transição rápida só (wipe, slide, zoom...)
    juntos: list[dict] = []
    for e in sorted(eventos, key=lambda e: e["quadro"]):
        if juntos and e["tipo"] == "corte seco" and juntos[-1]["tipo"] == "corte seco" \
                and e["quadro"] - juntos[-1]["quadro"] <= fps * 0.5:
            ant = juntos[-1]
            ant["tipo"] = "transição rápida (wipe, slide ou zoom)"
            ant["duracao_s"] = round((e["quadro"] - ant["quadro"]) / fps, 2)
            ant["quadro"] = (ant["quadro"] + e["quadro"]) // 2
            continue
        juntos.append(e)
    eventos = juntos
    # começo e fim em preto
    if luz[0] < 0.05:
        eventos.append({"quadro": 0, "tipo": "abre do preto", "duracao_s": 0.0})
    eventos.sort(key=lambda e: e["quadro"])
    for e in eventos:
        e["t"] = round(e["quadro"] / fps, 2)
    return eventos


def _similar(h1: np.ndarray, h2: np.ndarray) -> float:
    return float(np.minimum(h1, h2).sum())


# ---------- câmera e movimento ----------

def _deslocamento(a: np.ndarray, b: np.ndarray) -> tuple[float, float, float]:
    """(dx, dy, confiança) por correlação de fase entre dois quadros em cinza."""
    win = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1])).astype(np.float32)
    fa = np.fft.fft2((a - a.mean()) * win)
    fb = np.fft.fft2((b - b.mean()) * win)
    r = fa * np.conj(fb)
    r /= np.abs(r) + 1e-9
    c = np.abs(np.fft.ifft2(r))
    y, x = np.unravel_index(np.argmax(c), c.shape)
    conf = float(c.max() / (c.mean() + 1e-9))
    if y > c.shape[0] // 2:
        y -= c.shape[0]
    if x > c.shape[1] // 2:
        x -= c.shape[1]
    return float(-x), float(-y), conf


def _escala(a: np.ndarray, b: np.ndarray) -> float:
    """Zoom entre dois quadros: compara a distribuição radial de bordas em torno do centro."""
    h, w = a.shape
    yy, xx = np.mgrid[0:h, 0:w]
    rr = np.hypot(xx - w / 2, yy - h / 2)
    ea, eb = _bordas(a), _bordas(b)
    ma, mb = (ea * rr).sum() / (ea.sum() + 1e-6), (eb * rr).sum() / (eb.sum() + 1e-6)
    return float(mb / (ma + 1e-6))


def movimento_do_plano(cinzas: np.ndarray, ini: int, fim: int, fps: float) -> dict:
    """Câmera (global) e movimento interno (local) dentro de um plano."""
    passos = list(range(ini, max(ini + 1, fim)))
    if len(passos) < 2:
        return {"camera": "parada", "pan_px_s": 0.0, "tilt_px_s": 0.0, "zoom_por_s": 0.0,
                "tremor": 0.0, "movimento_interno": 0.0}
    dxs, dys, zs, internos = [], [], [], []
    for k in passos[:-1]:
        a, b = cinzas[k], cinzas[k + 1]
        dx, dy, conf = _deslocamento(a, b)
        textura = float((_bordas(a) > 40).mean())
        # correlação fraca, ou quase nada com textura (fundo liso com um objeto): o que se move é o objeto,
        # não a câmera (com fundo liso não dá para saber; assume câmera parada)
        if conf < 6 or textura < 0.06:
            dx = dy = 0.0
        dxs.append(dx)
        dys.append(dy)
        zs.append(_escala(a, b))
        alinhado = np.roll(np.roll(a, int(round(dy)), axis=0), int(round(dx)), axis=1)
        internos.append(float(np.abs(alinhado - b)[4:-4, 4:-4].mean() / 255))
    dx_med, dy_med = float(np.median(dxs)) * fps, float(np.median(dys)) * fps
    zoom = (float(np.prod(zs)) ** (1 / max(1, len(zs))) - 1) * fps
    tremor = float(np.std(dxs) + np.std(dys))
    interno = float(np.median(internos))
    w = cinzas.shape[2]
    lim = w * 0.012  # px/s na resolução de análise
    if tremor > 2.2 and abs(dx_med) < lim * 4:
        camera = "câmera tremida (na mão)"
    elif abs(zoom) > 0.012:
        camera = "zoom in" if zoom > 0 else "zoom out"
    elif abs(dx_med) > lim and abs(dx_med) >= abs(dy_med):
        camera = "pan para a direita" if dx_med > 0 else "pan para a esquerda"
    elif abs(dy_med) > lim:
        camera = "tilt para baixo" if dy_med > 0 else "tilt para cima"
    else:
        camera = "parada"
    curva, suavidade = curva_de_movimento(dxs, dys, zs, w)
    if camera == "parada":
        curva = "parada"
    return {"camera": camera, "pan_px_s": round(dx_med / w * 1920, 1), "tilt_px_s": round(dy_med / w * 1920, 1),
            "zoom_por_s": round(zoom, 4), "tremor": round(tremor, 2), "movimento_interno": round(interno, 4),
            "curva": curva, "suavidade": suavidade}


def curva_de_movimento(dxs: list[float], dys: list[float], zs: list[float], w: int) -> tuple[str, float]:
    """Como a câmera acelera dentro do plano, medido pela velocidade quadro a quadro.

    'suave' (começa e termina devagar), 'entrada' (acelera), 'saida' (freia), 'linear' (velocidade constante),
    'parada'. suavidade 0..1: 1 = velocidade muda sem trancos.
    """
    v = np.hypot(np.asarray(dxs, float), np.asarray(dys, float)) + np.abs(np.asarray(zs, float) - 1) * w / 2
    if len(v) < 6 or float(v.mean()) < w * 0.0015:
        return "parada", 1.0
    v = np.convolve(v, np.ones(3) / 3, mode="same")  # tira o ruído da medida
    a, b, c = (float(x.mean()) for x in np.array_split(v, 3))
    pico = max(a, b, c) + 1e-6
    if b >= max(a, c) and a < 0.75 * b and c < 0.75 * b:
        curva = "suave"
    elif a < 0.7 * c:
        curva = "entrada"
    elif c < 0.7 * a:
        curva = "saida"
    else:
        curva = "linear"
    # tranco: quanto o vetor de velocidade muda de um quadro para o outro (vai e volta = tranco).
    # Mediana: um erro raro de medida não conta como tranco.
    dv = np.hypot(np.diff(np.asarray(dxs, float)), np.diff(np.asarray(dys, float)))
    tranco = float(np.median(dv)) / (float(np.median(np.hypot(dxs, dys))) + 1.0)
    return curva, round(float(np.clip(1 - tranco, 0, 1)), 2)


# ---------- cor e composição ----------

def paleta(quadros: np.ndarray, k: int = 5) -> list[str]:
    px = quadros.reshape(-1, 3).astype(np.float32)
    if len(px) > 6000:
        px = px[np.random.default_rng(0).choice(len(px), 6000, replace=False)]
    centros = px[np.linspace(0, len(px) - 1, k).astype(int)].copy()
    for _ in range(12):
        d = ((px[:, None, :] - centros[None]) ** 2).sum(axis=2)
        rot = d.argmin(axis=1)
        for j in range(k):
            sel = px[rot == j]
            if len(sel):
                centros[j] = sel.mean(axis=0)
    contagem = np.bincount(rot, minlength=k)
    ordem = np.argsort(-contagem)
    return ["#%02X%02X%02X" % tuple(int(v) for v in centros[j]) for j in ordem if contagem[j] > 0]


def composicao(g: np.ndarray) -> dict:
    """Onde está o peso visual (centro de massa das bordas) e se cai nos terços."""
    e = _bordas(g)
    h, w = g.shape
    total = e.sum() + 1e-6
    cx = float((e.sum(axis=0) * np.arange(w)).sum() / total / w)
    cy = float((e.sum(axis=1) * np.arange(h)).sum() / total / h)
    tercos = min(abs(cx - 1 / 3), abs(cx - 2 / 3), abs(cx - 0.5)) < 0.06
    return {"peso_x": round(cx, 2), "peso_y": round(cy, 2),
            "enquadramento": "centralizado" if abs(cx - 0.5) < 0.06 else ("terços" if tercos else "deslocado")}


# ---------- texto na tela (OCR local, opcional) ----------

_ocr: dict = {}


def ocr_disponivel() -> bool:
    if "motor" not in _ocr:
        try:
            from rapidocr_onnxruntime import RapidOCR

            _ocr["motor"] = RapidOCR()
        except Exception:  # pacote opcional ausente ou modelo quebrado
            _ocr["motor"] = None
    return _ocr["motor"] is not None


def ler_texto(arquivo: Path) -> list[dict]:
    """Textos de um quadro, com posição e altura relativas (0 a 1)."""
    if not ocr_disponivel():
        return []
    from PIL import Image

    with Image.open(arquivo) as im:
        w, h = im.size
    res, _ = _ocr["motor"](str(arquivo))
    saida = []
    for caixa, texto, conf in res or []:
        if float(conf) < 0.6 or len(texto.strip()) < 2:
            continue
        xs, ys = [p[0] for p in caixa], [p[1] for p in caixa]
        cy = (min(ys) + max(ys)) / 2 / h
        saida.append({"texto": texto.strip(), "x": round(min(xs) / w, 3), "y": round(min(ys) / h, 3),
                      "largura": round((max(xs) - min(xs)) / w, 3), "altura": round((max(ys) - min(ys)) / h, 3),
                      "faixa": "topo" if cy < 0.33 else ("baixo" if cy > 0.72 else "meio")})
    return saida


def texto_dos_planos(caminho: Path, planos: list[dict], pasta: Path, limite: int = 80) -> None:
    """OCR no quadro do meio de cada plano. Separa legenda (baixo, muda a cada plano) de título/rótulo."""
    if not ocr_disponivel():
        for p in planos:
            p["texto_ocr"] = None
        return
    passo = max(1, math.ceil(len(planos) / limite))
    tmp = pasta / "ocr"
    tmp.mkdir(parents=True, exist_ok=True)
    for i, p in enumerate(planos):
        if i % passo:
            p["texto_ocr"] = None
            continue
        arq = tmp / f"p{p['plano']:03d}.jpg"
        t = (p["inicio_s"] + p["fim_s"]) / 2
        try:
            midia.ffmpeg("-ss", f"{t:.3f}", "-i", str(caminho), "-frames:v", "1", "-vf", "scale='min(960,iw)':-2",
                         "-q:v", "3", str(arq), tempo_limite=60)
            p["texto_ocr"] = ler_texto(arq)
        except midia.ErroMidia:
            p["texto_ocr"] = None
        if p["texto_ocr"] is not None:
            p["texto"] = 1.0 if p["texto_ocr"] else 0.0


def tipografia(planos: list[dict]) -> dict:
    """Resumo da tipografia lida: onde fica, tamanho, caixa alta, se parece legenda queimada."""
    itens = [t for p in planos for t in (p.get("texto_ocr") or [])]
    if not itens:
        return {"lido": any(p.get("texto_ocr") is not None for p in planos), "blocos": 0}
    faixas: dict[str, int] = {}
    for t in itens:
        faixas[t["faixa"]] = faixas.get(t["faixa"], 0) + 1
    letras = "".join(t["texto"] for t in itens if any(c.isalpha() for c in t["texto"]))
    alfas = [c for c in letras if c.isalpha()]
    caixa_alta = sum(c.isupper() for c in alfas) / max(1, len(alfas))
    baixo = [p for p in planos if any(t["faixa"] == "baixo" for t in (p.get("texto_ocr") or []))]
    return {"lido": True, "blocos": len(itens), "faixas": faixas,
            "altura_media": round(float(np.mean([t["altura"] for t in itens])), 3),
            "caixa_alta_pct": round(100 * caixa_alta, 1),
            "legenda_queimada_provavel": len(baixo) >= max(2, len(planos) * 0.4),
            "exemplos": [t["texto"] for t in itens[:12]]}


# ---------- hipótese de técnica (o agente confirma olhando os quadros) ----------

def hipotese_tecnica(p: dict) -> str:
    mov, cam, borda, sat = (p["movimento"]["movimento_interno"], p["movimento"]["camera"], p["densidade"],
                            p["saturacao"])
    textos = p.get("texto_ocr") or []
    area_texto = sum(t["largura"] * t["altura"] for t in textos)
    if textos and area_texto > 0.12 and borda < 0.14:
        base = "tipografia em destaque (motion typography)"
    elif cam.startswith("zoom") and mov < 0.006:
        base = "imagem parada com zoom (Ken Burns)"
    elif cam.startswith("pan") and mov < 0.006:
        base = "imagem parada com pan (Ken Burns)"
    elif "tremida" in cam:
        base = "filmagem na mão (live action)"
    elif mov > 0.05:
        base = "muito movimento interno (ação, animação rápida ou vídeo real)"
    elif mov > 0.012:
        base = "elementos animados dentro do quadro"
    elif sat > 0.45 and borda < 0.10:
        base = "ilustração chapada, quase parada"
    else:
        base = "plano quase parado"
    if textos and not base.startswith("tipografia"):
        rotulos = [t for t in textos if t["faixa"] != "baixo"]
        base += " + rótulos/títulos na tela" if rotulos else " + legenda embaixo"
    return base


# ---------- quadros para o agente ----------

def escolher_quadros(planos: list[dict], transicoes: list[dict], fps: float, limite: int) -> list[float]:
    """Amostragem adaptativa: 1 por plano; mais nos planos longos ou com muito movimento; 1 em cada transição gradual."""
    candidatos: list[tuple[float, float]] = []  # (prioridade, tempo)
    for p in planos:
        ini, fim = p["inicio_s"], p["fim_s"]
        dur = fim - ini
        mov = p["movimento"]["movimento_interno"] + abs(p["movimento"]["zoom_por_s"]) + p["movimento"]["tremor"] / 50
        candidatos.append((10 + dur, (ini + fim) / 2))
        if dur > 4 or mov > 0.02:
            candidatos.append((5 + mov * 100, ini + dur * 0.15))
            candidatos.append((5 + mov * 100, ini + dur * 0.85))
    for t in transicoes:
        if t["tipo"] not in ("corte seco", "abre do preto"):
            candidatos.append((8, t["t"]))
    candidatos.sort(key=lambda c: -c[0])
    escolhidos: list[float] = []
    # metade dos quadros garante cobertura do vídeo inteiro: o melhor candidato de cada faixa de tempo
    fim_total = max([p["fim_s"] for p in planos] or [1.0])
    faixas = max(1, limite // 2)
    for k in range(faixas):
        a, b = fim_total * k / faixas, fim_total * (k + 1) / faixas
        melhor = next((t for _, t in candidatos if a <= t < b), None)
        if melhor is not None and all(abs(melhor - e) > 0.4 for e in escolhidos):
            escolhidos.append(round(melhor, 2))
    for _, t in candidatos:
        if all(abs(t - e) > 0.4 for e in escolhidos):
            escolhidos.append(round(t, 2))
        if len(escolhidos) >= limite:
            break
    return sorted(escolhidos)


def salvar_quadros(caminho: Path, tempos: list[float], pasta: Path, largura: int = 640) -> list[dict]:
    pasta.mkdir(parents=True, exist_ok=True)
    saida = []
    for i, t in enumerate(tempos):
        arq = pasta / f"q_{i:03d}_{t:07.2f}s.jpg"
        if not arq.exists():
            try:
                midia.ffmpeg("-ss", f"{t:.3f}", "-i", str(caminho), "-frames:v", "1", "-vf",
                             f"scale='min({largura},iw)':-2", "-q:v", "4", str(arq), tempo_limite=60)
            except midia.ErroMidia:
                continue
        if arq.exists():
            saida.append({"t": t, "arquivo": str(arq)})
    return saida


def folha(quadros: list[dict], destino: Path, colunas: int = 4) -> Path | None:
    from PIL import Image, ImageDraw

    if not quadros:
        return None
    imgs = [Image.open(q["arquivo"]).convert("RGB") for q in quadros]
    w, h = 400, int(400 * imgs[0].height / imgs[0].width)
    linhas = math.ceil(len(imgs) / colunas)
    tela = Image.new("RGB", (w * colunas, (h + 24) * linhas), (12, 12, 12))
    d = ImageDraw.Draw(tela)
    for i, (im, q) in enumerate(zip(imgs, quadros)):
        x, y = (i % colunas) * w, (i // colunas) * (h + 24)
        tela.paste(im.resize((w, h)), (x, y))
        d.text((x + 6, y + h + 5), f"{q['t']:.2f} s", fill=(230, 230, 230))
    tela.save(destino, quality=85)
    return destino


# ---------- análise completa ----------

def decompor(caminho: Path, pasta: Path, max_quadros: int = 24) -> dict:
    """Decomposição visual e temporal. Grava decomposicao.json e os quadros escolhidos na pasta."""
    caminho, pasta = Path(caminho), Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    duracao = float(midia.sondar(caminho).get("duracao_s") or 0)
    fps = _fps_analise(duracao)
    quadros, w, h = ler_quadros(caminho, fps)
    m = medidas_por_quadro(quadros)
    transicoes = detectar_transicoes(m, fps)
    fronteiras = sorted({0} | {t["quadro"] for t in transicoes if t["tipo"] != "abre do preto"} | {len(quadros)})
    planos = []
    for a, b in zip(fronteiras, fronteiras[1:]):
        if b - a < 1:
            continue
        sel = slice(a, b)
        meio = (a + b) // 2
        p = {
            "plano": len(planos) + 1,
            "inicio_s": round(a / fps, 2), "fim_s": round(b / fps, 2), "duracao_s": round((b - a) / fps, 2),
            "movimento": movimento_do_plano(m["cinzas"], a, b, fps),
            "luz": round(float(m["luz"][sel].mean()), 3),
            "saturacao": round(float(m["saturacao"][sel].mean()), 3),
            "densidade": round(float(m["bordas"][sel].mean()), 3),
            "texto": round(float(np.percentile(m["texto"][sel], 75)), 2),
            "paleta": paleta(quadros[a:b:max(1, (b - a) // 4)], 4),
            "composicao": composicao(m["cinzas"][meio]),
        }
        p["hipotese"] = hipotese_tecnica(p)
        planos.append(p)
    texto_dos_planos(caminho, planos, pasta)
    for p in planos:
        p["hipotese"] = hipotese_tecnica(p)
    for t in transicoes:
        t.pop("quadro", None)
    duracoes = [p["duracao_s"] for p in planos] or [duracao]
    tipos = {}
    for t in transicoes:
        tipos[t["tipo"]] = tipos.get(t["tipo"], 0) + 1
    cameras = {}
    for p in planos:
        cameras[p["movimento"]["camera"]] = round(cameras.get(p["movimento"]["camera"], 0) + p["duracao_s"], 2)
    curvas = {}
    for p in planos:
        cv = p["movimento"].get("curva", "parada")
        if cv != "parada":
            curvas[cv] = round(curvas.get(cv, 0) + p["duracao_s"], 2)
    resumo = {
        "duracao_s": round(duracao, 2), "fps_analise": fps, "resolucao_analise": [w, h],
        "planos": len(planos), "planos_por_minuto": round(len(planos) / max(duracao, 1) * 60, 1),
        "duracao_media_plano_s": round(float(np.mean(duracoes)), 2),
        "duracao_mediana_plano_s": round(float(np.median(duracoes)), 2),
        "transicoes": tipos, "camera_por_tempo_s": cameras, "curva_por_tempo_s": curvas,
        "suavidade_media": round(float(np.mean([p["movimento"].get("suavidade", 1.0) for p in planos
                                                 if p["movimento"].get("curva") != "parada"] or [1.0])), 2),
        "movimento_interno_medio": round(float(np.mean([p["movimento"]["movimento_interno"] for p in planos] or [0])), 4),
        "texto_na_tela_pct": round(100 * float(np.mean([p["texto"] > 0.55 for p in planos] or [0])), 1),
        "tipografia": tipografia(planos),
        "luz_media": round(float(m["luz"].mean()), 3), "saturacao_media": round(float(m["saturacao"].mean()), 3),
        "contraste_medio": round(float(m["contraste"].mean()), 3),
        "temperatura_media": round(float(m["temperatura"].mean()), 3),
        "densidade_media": round(float(m["bordas"].mean()), 3),
        "paleta_geral": paleta(quadros[:: max(1, len(quadros) // 12)], 6),
    }
    tempos = escolher_quadros(planos, transicoes, fps, max_quadros)
    escolhidos = salvar_quadros(caminho, tempos, pasta / "quadros")
    contato = folha(escolhidos, pasta / "folha_quadros.jpg")
    resultado = {
        "versao": 1, "arquivo": str(caminho), "resumo": resumo, "planos": planos, "transicoes": transicoes,
        "quadros": escolhidos, "folha": str(contato) if contato else None,
        "como_ler": ("'medido' = números tirados dos quadros. 'hipotese' = palpite a partir dos números; "
                     "confirme olhando os quadros antes de usar. Nada aqui identifica o programa usado pelo criador."),
    }
    (pasta / "decomposicao.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
    return resultado
