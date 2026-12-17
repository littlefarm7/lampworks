"""Etapas 3 e 4: voz de cada cena e tempo de cada palavra (para a legenda)."""

from __future__ import annotations

import json
import re
import wave
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from lampworks import midia
from lampworks.config import ler_chave, pasta_dados

VOZES_PIPER = {"pt": "pt_BR-faber-medium", "en": "en_US-lessac-medium", "es": "es_MX-claude-high"}


class ErroVoz(Exception):
    pass


@dataclass
class Palavra:
    texto: str
    ini: float
    fim: float


@dataclass
class Fala:
    arquivo: Path
    duracao: float
    palavras: list[Palavra] = field(default_factory=list)  # vazio: calcular depois
    provedor: str = ""
    custo_brl: float = 0.0


def _taxa(velocidade: float) -> str:
    pct = round((velocidade - 1) * 100)
    return f"{'+' if pct >= 0 else ''}{pct}%"


async def _edge(texto: str, voz: str, velocidade: float, destino: Path) -> Fala:
    import edge_tts

    com = edge_tts.Communicate(texto, voz, rate=_taxa(velocidade), boundary="WordBoundary")
    palavras: list[Palavra] = []
    with destino.open("wb") as f:
        async for parte in com.stream():
            if parte["type"] == "audio":
                f.write(parte["data"])
            elif parte["type"] == "WordBoundary":
                ini = parte["offset"] / 1e7
                palavras.append(Palavra(parte["text"], ini, ini + parte["duration"] / 1e7))
    return Fala(destino, midia.sondar_audio(destino), palavras, "edge")


def _piper(texto: str, idioma: str, velocidade: float, destino: Path) -> Fala:
    from piper_tts import PiperVoice, SynthesisConfig
    from piper_tts.download_voices import download_voice

    nome = ler_chave("LAMPWORKS_PIPER_VOZ") or VOZES_PIPER.get(idioma, VOZES_PIPER["pt"])
    from lampworks import embutidos

    pasta = pasta_dados() / "modelos" / "piper"
    embutida = embutidos.pasta_piper()
    if embutida and (embutida / f"{nome}.onnx").exists():
        pasta = embutida  # voz que já vem no app: não baixa nada
    pasta.mkdir(parents=True, exist_ok=True)
    modelo = pasta / f"{nome}.onnx"
    if not modelo.exists():
        download_voice(nome, pasta)  # 1ª vez: baixa a voz (cerca de 60 MB)
    voz = PiperVoice.load(modelo)
    wav = destino.with_suffix(".wav")
    with wave.open(str(wav), "wb") as w:
        voz.synthesize_wav(texto, w, syn_config=SynthesisConfig(length_scale=1 / max(velocidade, 0.5)))
    return Fala(wav, midia.sondar_audio(wav), [], "piper")


def _teste(texto: str, velocidade: float, destino: Path) -> Fala:
    """Voz sintética de teste (um tom por palavra). Só para testes e demonstração offline."""
    n = max(1, len(texto.split()))
    dur = round(n / 2.6 / velocidade + 0.2, 2)
    wav = destino.with_suffix(".wav")
    midia.ffmpeg("-f", "lavfi", "-i", f"sine=frequency=190:duration={dur}:sample_rate=24000",
                 "-af", "tremolo=f=5:d=0.8,volume=0.6", str(wav), tempo_limite=30)
    return Fala(wav, midia.sondar_audio(wav), [], "teste")


async def falar(texto: str, provedor: str, voz: str, idioma: str, velocidade: float,
                destino: Path, cliente: httpx.AsyncClient | None = None) -> Fala:
    """Gera a voz de UMA cena (Edge ou Piper, grátis). Se falhar, tenta o outro (o Piper vem dentro do app e
    funciona sem internet)."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    proprio = cliente is None
    cliente = cliente or httpx.AsyncClient(timeout=60)
    try:
        if provedor == "teste":
            tentativas = ["teste"]
        else:
            tentativas = [provedor] + [p for p in ("edge", "piper") if p != provedor]
        erros = []
        for p in tentativas:
            try:
                if p == "edge":
                    return await _edge(texto, voz if provedor == "edge" and voz else _voz_edge(idioma), velocidade, destino)
                if p == "piper":
                    return _piper(texto, idioma, velocidade, destino)
                if p == "teste":
                    return _teste(texto, velocidade, destino)
                raise ErroVoz(f"Provedor de voz desconhecido: {p}")
            except Exception as e:  # rede, chave, modelo que não baixou...
                erros.append(f"{p}: {e if isinstance(e, ErroVoz) else type(e).__name__}")
        raise ErroVoz("Não deu para gerar a voz (" + "; ".join(erros) + "). Confira sua internet.")
    finally:
        if proprio:
            await cliente.aclose()


def _voz_edge(idioma: str) -> str:
    from lampworks.moldes import VOZES_PADRAO

    return VOZES_PADRAO.get(idioma, VOZES_PADRAO["pt"])


# ---------- Tempos ----------

_whisper = {"modelo": None, "indisponivel": False}


def tempos_whisper(arquivo: Path) -> list[Palavra] | None:
    """Tempos pelo faster-whisper. Carrega o modelo uma vez; se não der, não tenta de novo."""
    if _whisper["indisponivel"]:
        return None
    try:
        if _whisper["modelo"] is None:
            from lampworks import embutidos

            _whisper["modelo"] = embutidos.whisper(pasta_dados() / "modelos")
        segmentos, _ = _whisper["modelo"].transcribe(midia.audio_16k(arquivo), word_timestamps=True)
        return [Palavra(w.word.strip(), w.start, w.end) for s in segmentos for w in (s.words or [])
                if w.word.strip()]
    except Exception:
        _whisper["indisponivel"] = _whisper["modelo"] is None  # falhou ao carregar/baixar
        return None


def tempos_estimados(texto: str, duracao: float) -> list[Palavra]:
    """Divide o tempo pelas palavras, proporcional ao tamanho de cada uma."""
    ws = texto.split()
    if not ws:
        return []
    pesos = [len(w) + 2 for w in ws]
    total = sum(pesos)
    util = max(0.1, duracao - 0.15)
    t, saida = 0.05, []
    for w, p in zip(ws, pesos):
        d = util * p / total
        saida.append(Palavra(w, round(t, 3), round(t + d, 3)))
        t += d
    return saida


def alinhar(texto: str, fala: Fala, usar_whisper: bool = True) -> tuple[list[Palavra], str]:
    """Tempos das palavras do ROTEIRO (o texto certo), usando a melhor fonte disponível."""
    usar_whisper = usar_whisper and fala.provedor != "teste"
    ref = fala.palavras or (tempos_whisper(fala.arquivo) if usar_whisper else None)
    ws = texto.split()
    if ref and len(ref) >= max(1, len(ws) * 0.6):
        fonte = "provedor" if fala.palavras else "whisper"
        if len(ref) == len(ws):
            return [Palavra(w, r.ini, r.fim) for w, r in zip(ws, ref)], fonte
        return _casar(ws, ref), fonte
    return tempos_estimados(texto, fala.duracao), "estimado"


def _norm(p: str) -> str:
    import unicodedata

    p = unicodedata.normalize("NFKD", p.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", p)


def _casar(ws: list[str], ref: list[Palavra]) -> list[Palavra]:
    """Casa as palavras do roteiro com as ouvidas LETRA A LETRA (difflib nos caracteres). Aguenta palavra que o
    reconhecimento separou ("2,5" → "2" ",5"), juntou ou ouviu parecida ("volta" → "revolta", "Esse" → "e se").
    Os tempos saem sempre em ordem; palavra sem letra casada fica entre as vizinhas, pelo tamanho."""
    import difflib

    letras_ref, tempos_ref = [], []
    for r in ref:
        n = _norm(r.texto)
        for i, ch in enumerate(n):
            letras_ref.append(ch)
            tempos_ref.append(r.ini + (r.fim - r.ini) * (i + 0.5) / len(n))
    letras_rot, dono = [], []
    for k, w in enumerate(ws):
        for ch in _norm(w):
            letras_rot.append(ch)
            dono.append(k)
    achados: list[list[float]] = [[] for _ in ws]
    sm = difflib.SequenceMatcher(None, "".join(letras_rot), "".join(letras_ref), autojunk=False)
    for bloco in sm.get_matching_blocks():
        if bloco.size < 2 and len(letras_rot) > 8:  # 1 letra solta casada longe engana mais do que ajuda
            continue
        for d in range(bloco.size):
            achados[dono[bloco.a + d]].append(tempos_ref[bloco.b + d])
    ini_total, fim_total = ref[0].ini, ref[-1].fim
    base: list[tuple[float, float] | None] = []
    ultimo = ini_total
    for k in range(len(ws)):
        if achados[k]:
            a, b = min(achados[k]), max(achados[k])
            if a >= ultimo - 0.02:  # só aceita se mantém a ordem
                base.append((max(a - 0.04, ultimo), b + 0.04))
                ultimo = b + 0.04
                continue
        base.append(None)
    saida: list[Palavra] = []
    k = 0
    while k < len(ws):
        if base[k] is not None:
            saida.append(Palavra(ws[k], round(base[k][0], 3), round(base[k][1], 3)))
            k += 1
            continue
        j = k
        while j < len(ws) and base[j] is None:
            j += 1
        t0 = saida[-1].fim if saida else ini_total
        t1 = base[j][0] if j < len(ws) else fim_total
        t1 = max(t1, t0 + 0.08 * (j - k))
        pesos = [len(w) + 2 for w in ws[k:j]]
        soma, t = sum(pesos), t0
        for w, pso in zip(ws[k:j], pesos):
            d = (t1 - t0) * pso / soma
            saida.append(Palavra(w, round(t, 3), round(t + d, 3)))
            t += d
        k = j
    for x, y in zip(saida, saida[1:]):  # fim de uma palavra não passa do começo da seguinte
        if x.fim > y.ini:
            x.fim = y.ini
    return saida


def salvar_tempos(caminho: Path, palavras: list[Palavra], fonte: str) -> None:
    caminho.write_text(json.dumps({"fonte": fonte, "palavras": [p.__dict__ for p in palavras]},
                                  ensure_ascii=False), encoding="utf-8")


def ler_tempos(caminho: Path) -> list[Palavra]:
    return [Palavra(**p) for p in json.loads(caminho.read_text(encoding="utf-8"))["palavras"]]
