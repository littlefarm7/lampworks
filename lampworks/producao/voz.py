"""Etapas 3 e 4: voz de cada cena e tempo de cada palavra (para a legenda)."""

from __future__ import annotations

import json
import wave
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from lampworks import midia
from lampworks.config import ler_chave, pasta_dados
from lampworks.provedores.texto import cotacao_dolar

# Preço aproximado em dólar por 1.000 caracteres (estimativa; confira o seu plano).
PRECO_USD_1K = {"elevenlabs": 0.22, "openai": 0.015}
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
    pasta = pasta_dados() / "modelos" / "piper"
    pasta.mkdir(parents=True, exist_ok=True)
    modelo = pasta / f"{nome}.onnx"
    if not modelo.exists():
        download_voice(nome, pasta)  # 1ª vez: baixa a voz (cerca de 60 MB)
    voz = PiperVoice.load(modelo)
    wav = destino.with_suffix(".wav")
    with wave.open(str(wav), "wb") as w:
        voz.synthesize_wav(texto, w, syn_config=SynthesisConfig(length_scale=1 / max(velocidade, 0.5)))
    return Fala(wav, midia.sondar_audio(wav), [], "piper")


async def _elevenlabs(texto: str, voz: str, velocidade: float, destino: Path,
                      cliente: httpx.AsyncClient) -> Fala:
    chave = ler_chave("ELEVENLABS_API_KEY")
    if not chave:
        raise ErroVoz("Falta a chave da ElevenLabs.")
    resp = await cliente.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voz}",
        headers={"xi-api-key": chave, "accept": "audio/mpeg"},
        json={"text": texto, "model_id": ler_chave("LAMPWORKS_ELEVENLABS_MODELO") or "eleven_multilingual_v2",
              "voice_settings": {"speed": max(0.7, min(velocidade, 1.2))}})
    if resp.status_code != 200:
        raise ErroVoz(f"A ElevenLabs respondeu com erro {resp.status_code}.")
    destino.write_bytes(resp.content)
    custo = len(texto) / 1000 * PRECO_USD_1K["elevenlabs"] * cotacao_dolar()
    return Fala(destino, midia.sondar_audio(destino), [], "elevenlabs", custo)


async def _openai(texto: str, voz: str, velocidade: float, destino: Path,
                  cliente: httpx.AsyncClient) -> Fala:
    chave = ler_chave("OPENAI_API_KEY")
    if not chave:
        raise ErroVoz("Falta a chave da OpenAI.")
    resp = await cliente.post(
        "https://api.openai.com/v1/audio/speech", headers={"Authorization": f"Bearer {chave}"},
        json={"model": ler_chave("LAMPWORKS_OPENAI_TTS_MODELO") or "gpt-4o-mini-tts",
              "voice": voz or "alloy", "input": texto, "speed": velocidade, "response_format": "mp3"})
    if resp.status_code != 200:
        raise ErroVoz(f"A OpenAI respondeu com erro {resp.status_code}.")
    destino.write_bytes(resp.content)
    custo = len(texto) / 1000 * PRECO_USD_1K["openai"] * cotacao_dolar()
    return Fala(destino, midia.sondar_audio(destino), [], "openai", custo)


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
    """Gera a voz de UMA cena. Se o provedor escolhido falhar, tenta o Edge (grátis)."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    proprio = cliente is None
    cliente = cliente or httpx.AsyncClient(timeout=60)
    try:
        tentativas = [provedor] + ([] if provedor in ("edge", "teste") else ["edge"])
        erros = []
        for p in tentativas:
            try:
                if p == "edge":
                    return await _edge(texto, voz if provedor == "edge" else _voz_edge(idioma), velocidade, destino)
                if p == "piper":
                    return _piper(texto, idioma, velocidade, destino)
                if p == "elevenlabs":
                    return await _elevenlabs(texto, voz, velocidade, destino, cliente)
                if p == "openai":
                    return await _openai(texto, voz, velocidade, destino, cliente)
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
            from faster_whisper import WhisperModel

            _whisper["modelo"] = WhisperModel(ler_chave("LAMPWORKS_WHISPER_MODELO") or "base", device="cpu",
                                              compute_type="int8", download_root=str(pasta_dados() / "modelos"))
        segmentos, _ = _whisper["modelo"].transcribe(str(arquivo), word_timestamps=True)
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
        # números diferentes de palavras: distribui pelo tempo real da fala
        ini, fim = ref[0].ini, ref[-1].fim
        est = tempos_estimados(texto, fim - ini + 0.15)
        return [Palavra(p.texto, p.ini + ini - 0.05, p.fim + ini - 0.05) for p in est], fonte
    return tempos_estimados(texto, fala.duracao), "estimado"


def salvar_tempos(caminho: Path, palavras: list[Palavra], fonte: str) -> None:
    caminho.write_text(json.dumps({"fonte": fonte, "palavras": [p.__dict__ for p in palavras]},
                                  ensure_ascii=False), encoding="utf-8")


def ler_tempos(caminho: Path) -> list[Palavra]:
    return [Palavra(**p) for p in json.loads(caminho.read_text(encoding="utf-8"))["palavras"]]
