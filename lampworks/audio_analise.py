"""Análise do áudio de uma referência (4.0), só com numpy e FFmpeg.

Mede: volume ao longo do tempo, silêncios, ataques (onsets), andamento (BPM) com confiança, batidas,
mudanças musicais (novidade harmônica), possíveis efeitos sonoros (ataques fortes e isolados), brilho e
graves, curva de tensão e o quanto os cortes caem nos ataques/batidas. Gera um espectrograma em PNG para o
agente ver. Gênero e instrumentos ficam como hipótese: o espectro sozinho não prova o instrumento.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from lampworks import midia

SR = 16000
N_FFT = 1024
HOP = 256  # 16 ms


def _stft_mag(x: np.ndarray) -> np.ndarray:
    if len(x) < N_FFT:
        x = np.pad(x, (0, N_FFT - len(x)))
    n = 1 + (len(x) - N_FFT) // HOP
    idx = np.arange(N_FFT)[None, :] + HOP * np.arange(n)[:, None]
    quadros = x[idx] * np.hanning(N_FFT).astype(np.float32)
    return np.abs(np.fft.rfft(quadros, axis=1)).astype(np.float32)  # (tempo, freq)


def _db(v: np.ndarray) -> np.ndarray:
    return 20 * np.log10(np.maximum(v, 1e-6))


def _suavizar(v: np.ndarray, n: int) -> np.ndarray:
    if n <= 1 or len(v) < n:
        return v
    k = np.hanning(n)
    return np.convolve(v, k / k.sum(), mode="same")


def _picos(v: np.ndarray, limiar: float, distancia: int) -> list[int]:
    picos = []
    for i in range(1, len(v) - 1):
        if v[i] >= limiar and v[i] >= v[i - 1] and v[i] > v[i + 1]:
            if picos and i - picos[-1] < distancia:
                if v[i] > v[picos[-1]]:
                    picos[-1] = i
                continue
            picos.append(i)
    return picos


def andamento(onset: np.ndarray, fps_env: float) -> tuple[float, float, float]:
    """(bpm, confiança 0-1, fase em s) pela autocorrelação do envelope de ataques."""
    o = onset - onset.mean()
    if len(o) < fps_env * 4 or not np.any(o):
        return 0.0, 0.0, 0.0
    ac = np.correlate(o, o, mode="full")[len(o) - 1:]
    ac /= ac[0] + 1e-9
    lag_min, lag_max = int(fps_env * 60 / 180), int(fps_env * 60 / 60)
    if lag_max >= len(ac):
        return 0.0, 0.0, 0.0
    trecho = ac[lag_min:lag_max]
    lag = lag_min + int(np.argmax(trecho))
    pico = float(ac[lag])
    fundo = float(np.median(trecho))
    conf = max(0.0, min(1.0, (pico - fundo) / (1 - fundo + 1e-9) * 2))
    bpm = 60 * fps_env / lag
    fases = [onset[f::lag].sum() for f in range(lag)]
    return round(bpm, 1), round(conf, 2), round(int(np.argmax(fases)) / fps_env, 3)


def _croma(mag: np.ndarray) -> np.ndarray:
    freqs = np.fft.rfftfreq(N_FFT, 1 / SR)
    validos = (freqs > 60) & (freqs < 4000)
    notas = (np.round(12 * np.log2(freqs[validos] / 440)) % 12).astype(int)
    c = np.zeros((mag.shape[0], 12), np.float32)
    for n in range(12):
        c[:, n] = mag[:, validos][:, notas == n].sum(axis=1)
    return c / (np.linalg.norm(c, axis=1, keepdims=True) + 1e-9)


def mudancas_musicais(croma: np.ndarray, fps_env: float, duracao: float) -> list[float]:
    """Pontos de novidade harmônica (troca de seção/acorde dominante), por janela de 2 s."""
    passo = max(1, int(fps_env * 0.5))
    blocos = np.array([croma[i:i + passo].mean(axis=0) for i in range(0, len(croma), passo)])
    if len(blocos) < 8:
        return []
    w = 4  # 2 s de cada lado
    nov = np.zeros(len(blocos))
    for i in range(w, len(blocos) - w):
        a, b = blocos[i - w:i].mean(axis=0), blocos[i:i + w].mean(axis=0)
        nov[i] = 1 - float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))
    lim = max(0.08, float(np.median(nov)) * 3)
    return [round(i * passo / fps_env, 2) for i in _picos(nov, lim, w * 2) if 1 < i * passo / fps_env < duracao - 1]


def espectrograma_png(mag: np.ndarray, rms_db: np.ndarray, cortes: list[float], duracao: float, destino: Path) -> Path:
    from PIL import Image, ImageDraw

    largura, alto = 1200, 300
    s = _db(mag[:, : N_FFT // 4].T)  # até 4 kHz
    s = np.clip((s - (s.max() - 70)) / 70, 0, 1)
    img = Image.fromarray((255 * (1 - s[::-1])).astype(np.uint8)).resize((largura, alto))
    tela = Image.new("RGB", (largura, alto + 90), (250, 250, 250))
    tela.paste(img.convert("RGB"), (0, 0))
    d = ImageDraw.Draw(tela)
    xs = np.linspace(0, largura - 1, len(rms_db))
    ys = alto + 85 - np.clip((rms_db + 60) / 60, 0, 1) * 80
    d.line(list(zip(xs.tolist(), ys.tolist())), fill=(30, 30, 30), width=1)
    for c in cortes:
        x = c / max(duracao, 1e-6) * largura
        d.line([(x, 0), (x, alto + 90)], fill=(200, 40, 40), width=1)
    for seg in range(0, int(duracao) + 1, 10 if duracao > 60 else 5):
        x = seg / max(duracao, 1e-6) * largura
        d.text((x + 2, alto + 2), f"{seg}s", fill=(80, 80, 80))
    tela.save(destino)
    return destino


def analisar(caminho: Path, pasta: Path, cortes: list[float] | None = None, falas: list[dict] | None = None) -> dict:
    """Mapa de áudio sincronizado com a timeline. cortes = tempos dos cortes de imagem (da decomposição)."""
    pasta = Path(pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    try:
        x = midia.audio_16k(caminho)
    except midia.ErroMidia:
        return {"tem_audio": False}
    if len(x) < SR:
        return {"tem_audio": False}
    duracao = len(x) / SR
    mag = _stft_mag(x)
    fps_env = SR / HOP
    n_q = mag.shape[0]
    xp = np.pad(x, (0, max(0, n_q * HOP + N_FFT - len(x))))
    rms = np.sqrt(np.array([np.mean(xp[i * HOP: i * HOP + N_FFT] ** 2) for i in range(n_q)], dtype=np.float32))
    rms_db = _db(rms)
    # ataques: fluxo espectral positivo
    log = np.log1p(mag * 10)
    fluxo = np.maximum(0, np.diff(log, axis=0, prepend=log[:1])).sum(axis=1)
    fluxo = fluxo - _suavizar(fluxo, int(fps_env * 1.0))
    fluxo = np.maximum(fluxo, 0)
    fluxo /= fluxo.max() + 1e-9
    lim_on = max(0.15, float(np.percentile(fluxo, 90)))
    onsets = _picos(fluxo, lim_on, int(fps_env * 0.08))
    t_onsets = [round(i / fps_env, 3) for i in onsets]
    bpm, conf, fase = andamento(fluxo, fps_env)
    batidas = [round(fase + k * 60 / bpm, 3) for k in range(int((duracao - fase) * bpm / 60) + 1)] if bpm and conf >= 0.3 else []
    # silêncios (abaixo de -45 dBFS por 0,4 s ou mais)
    baixo = rms_db < -45
    silencios, ini = [], None
    for i, b in enumerate(list(baixo) + [False]):
        if b and ini is None:
            ini = i
        elif not b and ini is not None:
            if (i - ini) / fps_env >= 0.4:
                silencios.append([round(ini / fps_env, 2), round(i / fps_env, 2)])
            ini = None
    # pausas: trechos bem mais baixos que o normal do próprio vídeo (respiros da narração, cortes de música)
    ref = float(np.median(rms_db))
    pausas, ini = [], None
    for i, b in enumerate(list(rms_db < ref - 12) + [False]):
        if b and ini is None:
            ini = i
        elif not b and ini is not None:
            if (i - ini) / fps_env >= 0.3:
                pausas.append([round(ini / fps_env, 2), round(i / fps_env, 2)])
            ini = None
    # efeitos sonoros prováveis: ataque forte e isolado, fora da grade de batidas e da fala
    forte = [i for i in onsets if fluxo[i] > max(0.5, lim_on * 2)]
    sfx = []
    for i in forte:
        t = i / fps_env
        perto_batida = any(abs(t - b) < 0.05 for b in batidas)
        em_fala = any(f["ini"] <= t <= f["fim"] for f in (falas or []))
        vizinhos = [o for o in onsets if abs(o - i) < fps_env * 0.6 and o != i]
        if not perto_batida and len(vizinhos) <= 1:
            sfx.append({"t": round(t, 2), "forca": round(float(fluxo[i]), 2), "durante_fala": em_fala})
    # brilho, graves, densidade de ataques por janela de 2 s
    freqs = np.fft.rfftfreq(N_FFT, 1 / SR)
    janela = int(fps_env * 2)
    segmentos = []
    for k in range(0, len(mag), janela):
        bloco = mag[k:k + janela]
        if not len(bloco):
            continue
        energia = bloco.sum(axis=0) + 1e-9
        centroide = float((energia * freqs).sum() / energia.sum())
        graves = float(energia[freqs < 200].sum() / energia.sum())
        t0 = k / fps_env
        densidade = sum(1 for t in t_onsets if t0 <= t < t0 + 2) / 2
        vol = float(np.mean(rms_db[k:k + janela]))
        segmentos.append({"t": round(t0, 1), "volume_db": round(vol, 1), "brilho_hz": round(centroide),
                          "graves_pct": round(100 * graves, 1), "ataques_por_s": round(densidade, 1)})
    vols = np.array([s["volume_db"] for s in segmentos])
    dens = np.array([s["ataques_por_s"] for s in segmentos])
    tensao = _suavizar(((vols - vols.min()) / (np.ptp(vols) + 1e-9)) * 0.6
                       + ((dens - dens.min()) / (np.ptp(dens) + 1e-9)) * 0.4, 3) if len(segmentos) > 2 else np.zeros(len(segmentos))
    for s, v in zip(segmentos, tensao):
        s["tensao"] = round(float(v), 2)
    crescendos = []
    for i in range(2, len(segmentos)):
        if tensao[i] - tensao[i - 2] > 0.35:
            crescendos.append(segmentos[i]["t"])
    mudancas = mudancas_musicais(_croma(mag), fps_env, duracao)
    # sincronia dos cortes de imagem com o áudio
    sincronia = None
    if cortes:
        def perto(lista, tol):
            return sum(1 for c in cortes if any(abs(c - t) <= tol for t in lista)) / len(cortes)
        acaso = min(1.0, len(t_onsets) / max(duracao, 1) * 0.16)
        sincronia = {"cortes": len(cortes),
                     "cortes_em_ataques_pct": round(100 * perto(t_onsets, 0.08), 1),
                     "esperado_por_acaso_pct": round(100 * acaso, 1),
                     "cortes_na_batida_pct": round(100 * perto(batidas, 0.08), 1) if batidas else None,
                     "cortes_em_mudanca_musical": sum(1 for c in cortes if any(abs(c - m) < 0.6 for m in mudancas)),
                     "cortes_em_pausa_pct": round(100 * sum(1 for c in cortes if any(a - 0.3 <= c <= b + 0.3
                                                                                      for a, b in pausas)) / len(cortes), 1)}
        if sincronia["cortes_em_ataques_pct"] > max(35.0, 2 * sincronia["esperado_por_acaso_pct"]):
            sincronia["conclusao"] = "cortes seguem o ritmo do áudio"
        elif sincronia["cortes_em_pausa_pct"] >= 50:
            sincronia["conclusao"] = "cortes caem nas pausas (entre frases da narração)"
        else:
            sincronia["conclusao"] = "cortes não seguem o ritmo do áudio (seguem a história)"
    fala_s = sum(f["fim"] - f["ini"] for f in (falas or []))
    media_brilho = float(np.mean([s["brilho_hz"] for s in segmentos])) if segmentos else 0
    media_graves = float(np.mean([s["graves_pct"] for s in segmentos])) if segmentos else 0
    hipoteses = []
    if bpm and conf >= 0.5:
        hipoteses.append(f"pulso regular perto de {bpm:.0f} BPM (música com batida)")
    elif conf < 0.3:
        hipoteses.append("sem pulso regular claro (ambiente, orquestral livre ou só voz)")
    if media_graves > 35:
        hipoteses.append("graves fortes (trilha eletrônica, percussiva ou cinematográfica pesada)")
    if media_brilho < 900:
        hipoteses.append("som escuro/abafado (suspense, ambiente)")
    elif media_brilho > 2200:
        hipoteses.append("som brilhante (pop, eletrônico, efeitos agudos)")
    if crescendos:
        hipoteses.append(f"{len(crescendos)} subidas de tensão")
    espectro = espectrograma_png(mag, _suavizar(rms_db, 9)[:: max(1, len(rms_db) // 1200)], cortes or [], duracao,
                                 pasta / "espectrograma.png")
    return {
        "tem_audio": True, "duracao_s": round(duracao, 2),
        "volume_medio_db": round(float(np.mean(rms_db)), 1), "pico_db": round(float(_db(np.abs(x).max())), 1),
        "faixa_dinamica_db": round(float(np.percentile(rms_db, 95) - np.percentile(rms_db, 10)), 1),
        "bpm": bpm, "bpm_confianca": conf, "batidas": batidas[:400], "ataques": t_onsets[:800],
        "ataques_por_s": round(len(t_onsets) / duracao, 2), "silencios": silencios, "pausas": pausas[:200],
        "mudancas_musicais_s": mudancas, "efeitos_provaveis": sfx[:120], "subidas_de_tensao_s": crescendos,
        "fala_pct": round(100 * fala_s / duracao, 1) if falas is not None else None,
        "segmentos": segmentos, "sincronia": sincronia, "hipoteses": hipoteses,
        "espectrograma": str(espectro),
        "como_ler": ("Números medidos no áudio. 'hipoteses' e 'efeitos_provaveis' são palpites: ouça/olhe o "
                     "espectrograma antes de afirmar. Instrumentos não são identificados com certeza."),
    }

