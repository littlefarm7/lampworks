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
    """Casa as palavras do roteiro com as ouvidas (difflib); as que não casam ficam entre as vizinhas casadas.
    Assim o corte e o texto caem na palavra certa mesmo quando o reconhecimento junta ou separa palavras."""
    import difflib

    a, b = [_norm(w) for w in ws], [_norm(r.texto) for r in ref]
    tempos: list[tuple[float, float] | None] = [None] * len(ws)
    for bloco in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for d in range(bloco.size):
            r = ref[bloco.b + d]
            tempos[bloco.a + d] = (r.ini, r.fim)
    ini_total, fim_total = ref[0].ini, ref[-1].fim
    saida = []
    i = 0
    while i < len(ws):
        if tempos[i] is not None:
            saida.append(Palavra(ws[i], *tempos[i]))
            i += 1
            continue
        j = i
        while j < len(ws) and tempos[j] is None:
            j += 1
        t0 = saida[-1].fim if saida else ini_total
        t1 = tempos[j][0] if j < len(ws) else fim_total
        t1 = max(t1, t0 + 0.08 * (j - i))
        pesos = [len(w) + 2 for w in ws[i:j]]
        soma, t = sum(pesos), t0
        for w, p in zip(ws[i:j], pesos):
            d = (t1 - t0) * p / soma
            saida.append(Palavra(w, round(t, 3), round(t + d, 3)))
            t += d
        i = j
    return saida


def salvar_tempos(caminho: Path, palavras: list[Palavra], fonte: str) -> None:
    caminho.write_text(json.dumps({"fonte": fonte, "palavras": [p.__dict__ for p in palavras]},
                                  ensure_ascii=False), encoding="utf-8")


def ler_tempos(caminho: Path) -> list[Palavra]:
    return [Palavra(**p) for p in json.loads(caminho.read_text(encoding="utf-8"))["palavras"]]
