"""Etapas 6 e 7: montagem (cenas, transições, legendas, voz, música) e render final."""

from __future__ import annotations

import hashlib
from pathlib import Path

from lampworks import estilos, fontes, midia
from lampworks.config import pasta_dados
from lampworks.estilos import EstiloPacote

FPS = 30
PAUSA = 0.3  # silêncio entre cenas
ENTRADA = 0.1  # a voz começa um pouquinho depois do corte
EXT_MUSICA = {".mp3", ".wav", ".ogg", ".m4a", ".flac", ".aac", ".opus"}


def resolucao(formato: str, qualidade: str = "final") -> tuple[int, int]:
    base = (1080, 1920) if formato == "short" else (1920, 1080)
    if qualidade == "rapida":
        return base[0] // 2, base[1] // 2
    if qualidade == "teste":
        return base[0] // 4, base[1] // 4
    return base


def linha_do_tempo(duracoes_voz: list[float], td: float) -> tuple[list[float], list[float], float]:
    """Duração de cada cena, início de cada cena no vídeo e duração total."""
    n = len(duracoes_voz)
    durs = [v + PAUSA + ENTRADA + (td if k < n - 1 else 0.5) for k, v in enumerate(duracoes_voz)]
    inicios, t = [], 0.0
    for d in durs:
        inicios.append(round(t, 3))
        t += d - td
    total = inicios[-1] + durs[-1] if durs else 0.0
    return [round(d, 3) for d in durs], inicios, round(total, 3)


def render_cena(imagem: Path, estilo: EstiloPacote, largura: int, altura: int, duracao: float,
                indice: int, destino: Path) -> Path:
    cadeia = estilos.cadeia_cena(estilo, largura, altura, duracao, FPS, indice)
    midia.ffmpeg("-i", str(imagem), "-vf", cadeia, "-frames:v", str(max(1, round(duracao * FPS))),
                 "-r", str(FPS), *midia.codec_h264(rapido=True), "-an", str(destino), tempo_limite=900)
    return destino


def juntar_video(clipes: list[Path], duracoes: list[float], estilo: EstiloPacote, td: float,
                 legenda_ass: Path | None, destino: Path) -> Path:
    entradas: list[str] = []
    for c in clipes:
        entradas += ["-i", str(c)]
    partes, atual, deslocamento = [], "[0:v]", 0.0
    for k in range(1, len(clipes)):
        deslocamento += duracoes[k - 1] - td
        saida = f"[x{k}]"
        partes.append(f"{atual}[{k}:v]xfade=transition={estilos.transicao(estilo, k - 1)}:"
                      f"duration={td}:offset={deslocamento:.3f}{saida}")
        atual = saida
    final = atual
    if legenda_ass is not None:
        pasta_fontes = str(fontes.PASTA).replace("\\", "/").replace(":", "\\:")
        arq = str(legenda_ass).replace("\\", "/").replace(":", "\\:")
        partes.append(f"{atual}ass=filename='{arq}':fontsdir='{pasta_fontes}'[leg]")
        final = "[leg]"
    partes.append(f"{final}format=yuv420p[v]")
    midia.ffmpeg(*entradas, "-filter_complex", ";".join(partes), "-map", "[v]", "-r", str(FPS),
                 *midia.codec_h264(), "-an", str(destino), tempo_limite=7200)
    return destino


def efeito_whoosh() -> Path:
    from lampworks.producao import audio

    return audio.efeito("whoosh")


def escolher_musica(clima: str, semente: str) -> Path | None:
    """Uma faixa da pasta musicas/ (só faixas livres de direitos). Prefere nome parecido com o clima."""
    pasta = pasta_dados() / "musicas"
    faixas = sorted(p for p in pasta.glob("**/*") if p.suffix.lower() in EXT_MUSICA)
    if not faixas:
        return None
    palavras = [w for w in clima.lower().split() if len(w) > 3]
    combinam = [f for f in faixas if any(w in f.stem.lower() for w in palavras)] or faixas
    return combinam[int(hashlib.sha1(semente.encode()).hexdigest(), 16) % len(combinam)]


def trilha(vozes: list[Path], inicios: list[float], total: float, musica: Path | None,
           eventos_sfx: list[tuple[float, str]], destino: Path) -> Path:
    """Voz + música com ducking (abaixa quando há voz) + efeitos nos eventos da cena. Final em -14 LUFS.

    eventos_sfx: [(segundo no vídeo, nome do efeito)]; aceita também só segundos (vira whoosh).
    """
    from lampworks.producao import audio

    eventos = [(e, "whoosh") if isinstance(e, (int, float)) else e for e in eventos_sfx]
    entradas: list[str] = []
    partes: list[str] = []
    for k, (v, ini) in enumerate(zip(vozes, inicios)):
        entradas += ["-i", str(v)]
        ms = int((ini + ENTRADA) * 1000)
        partes.append(f"[{k}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={ms}|{ms}[v{k}]")
    n = len(vozes)
    partes.append("".join(f"[v{k}]" for k in range(n)) + f"amix=inputs={n}:normalize=0:duration=longest,"
                  f"apad=whole_dur={total:.3f},atrim=0:{total:.3f}[voz]")
    atual = "[voz]"
    idx = n
    if eventos:
        sfx = []
        for j, (t, nome) in enumerate(eventos):
            entradas += ["-i", str(audio.efeito(nome))]
            ms = max(0, int((t - (0.15 if nome == "whoosh" else 0.0)) * 1000))
            partes.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={ms}|{ms},"
                          f"volume={audio.volume_efeito(nome)}[sx{j}]")
            sfx.append(f"[sx{j}]")
            idx += 1
        partes.append(f"{atual}{''.join(sfx)}amix=inputs={len(sfx) + 1}:normalize=0:duration=first[comsfx]")
        atual = "[comsfx]"
    if musica is not None:
        entradas += ["-stream_loop", "-1", "-i", str(musica)]
        partes.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{total:.3f},"
                      f"volume=0.22,afade=t=in:d=1,afade=t=out:st={max(0.0, total - 2):.3f}:d=2[mus]")
        partes.append(f"{atual}asplit[principal][chave]")
        partes.append("[mus][chave]sidechaincompress=threshold=0.02:ratio=10:attack=15:release=350[abaixada]")
        partes.append("[principal][abaixada]amix=inputs=2:normalize=0:duration=first[commusica]")
        atual = "[commusica]"
    partes.append(f"{atual}loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,"
                  f"afade=t=out:st={max(0.0, total - 0.4):.3f}:d=0.4[a]")
    midia.ffmpeg(*entradas, "-filter_complex", ";".join(partes), "-map", "[a]",
                 "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}", str(destino), tempo_limite=3600)
    return destino


def juntar_audio_video(video: Path, audio: Path, destino: Path) -> Path:
    midia.ffmpeg("-i", str(video), "-i", str(audio), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                 "-c:a", "copy", "-shortest", "-movflags", "+faststart", str(destino), tempo_limite=600)
    return destino
