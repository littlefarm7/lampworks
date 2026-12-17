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


PERFIS = {  # perfil de exportação -> (fps, descrição)
    "padrao": (30, "1080p, 30 qps, H.264 + AAC"),
    "cinematico": (24, "1080p, 24 qps, cor tratada, áudio mixado"),
    "alta": (30, "1440p ou 2160p, 30 qps"),
}


def resolucao(formato: str, qualidade: str = "final", perfil: str = "padrao", alta: int = 1440) -> tuple[int, int]:
    base = (1080, 1920) if formato == "short" else (1920, 1080)
    if perfil == "alta":
        lados = {1440: (2560, 1440), 2160: (3840, 2160)}[alta]
        base = (lados[1], lados[0]) if formato == "short" else lados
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
                indice: int, destino: Path, fps: int = FPS) -> Path:
    cadeia = estilos.cadeia_cena(estilo, largura, altura, duracao, fps, indice)
    midia.ffmpeg("-i", str(imagem), "-vf", cadeia, "-frames:v", str(max(1, round(duracao * fps))),
                 "-r", str(fps), *midia.codec_h264(rapido=True), "-an", str(destino), tempo_limite=900)
    return destino


LOOKS = {
    "neutro": "",
    "quente": "colorbalance=rs=.06:gs=.02:bs=-.07,eq=saturation=1.06",
    "frio": "colorbalance=rs=-.05:gs=.0:bs=.08,eq=saturation=0.95",
    "preto_e_branco": "hue=s=0,eq=contrast=1.12",
    "sepia": "colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131",
    "alto_contraste": "eq=contrast=1.22:saturation=1.1",
    "desbotado": "eq=contrast=0.88:saturation=0.78:brightness=0.03",
    "noturno": "colorbalance=rs=-.05:bs=.12,eq=brightness=-0.05:saturation=0.8",
}


def cadeia_acabamento(prod, formato: str, largura: int, altura: int, cor_medida: str = "") -> str:
    """Tratamento de cor e acabamento do Molde (look, granulação, vinheta, barras de cinema, marca d'água).

    cor_medida: filtro calculado por lampworks.cor (look 'medido'), vai antes do resto.
    """
    if prod is None:
        return cor_medida
    filtros = [f for f in (cor_medida, LOOKS.get(prod.look, "")) if f]
    if prod.perfil == "cinematico" and prod.look == "neutro":
        filtros.append("eq=contrast=1.06:saturation=0.94,colorbalance=rs=.02:bs=-.02")
    if prod.vinheta or prod.perfil == "cinematico":
        filtros.append("vignette=PI/5")
    if prod.granulacao > 0:
        filtros.append(f"noise=alls={max(1, int(prod.granulacao * 22))}:allf=t")
    if prod.barras_cinema and formato == "longo":
        faixa = int(altura * 0.105)
        filtros.append(f"drawbox=x=0:y=0:w=iw:h={faixa}:color=black:t=fill,"
                       f"drawbox=x=0:y=ih-{faixa}:w=iw:h={faixa}:color=black:t=fill")
    if prod.marca_dagua:
        fonte = str(fontes.PASTA / "Montserrat-ExtraBold.ttf").replace("\\", "/").replace(":", "\\:")
        texto = prod.marca_dagua.replace("\\", "").replace("'", "").replace(":", "\\:").replace("%", "")
        filtros.append(f"drawtext=fontfile='{fonte}':text='{texto}':fontcolor=white@0.55:"
                       f"fontsize={max(12, altura // 40)}:x=w-tw-{largura // 40}:y={altura // 30}")
    return ",".join(filtros)


def juntar_video(clipes: list[Path], duracoes: list[float], estilo: EstiloPacote, td: float,
                 legenda_ass: Path | None, destino: Path, fps: int = FPS, acabamento: str = "",
                 usar_gpu: bool = True) -> Path:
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
    if acabamento:
        partes.append(f"{atual}{acabamento}[acab]")
        atual = final = "[acab]"
    if legenda_ass is not None:
        pasta_fontes = str(fontes.PASTA).replace("\\", "/").replace(":", "\\:")
        arq = str(legenda_ass).replace("\\", "/").replace(":", "\\:")
        partes.append(f"{atual}ass=filename='{arq}':fontsdir='{pasta_fontes}'[leg]")
        final = "[leg]"
    gpu = midia.codificador_gpu() if usar_gpu else None
    codec = midia.codec_h264()
    pre = []
    if gpu:  # placa de vídeo: a subida para a GPU (VAAPI) entra no fim do grafo de filtros
        codec = list(gpu)
        if "-vf" in codec:
            i = codec.index("-vf")
            partes.append(f"{final}format=yuv420p,{codec[i + 1]}[v]")
            del codec[i:i + 2]
        else:
            partes.append(f"{final}format=yuv420p[v]")
        if "-vaapi_device" in codec:
            i = codec.index("-vaapi_device")
            pre = codec[i:i + 2]
            del codec[i:i + 2]
    else:
        partes.append(f"{final}format=yuv420p[v]")
    try:
        midia.ffmpeg(*pre, *entradas, "-filter_complex", ";".join(partes), "-map", "[v]", "-r", str(fps),
                     *codec, "-an", str(destino), tempo_limite=7200)
    except midia.ErroMidia:
        if not gpu:
            raise
        return juntar_video(clipes, duracoes, estilo, td, legenda_ass, destino, fps, acabamento, usar_gpu=False)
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
           eventos_sfx: list[tuple[float, str]], destino: Path,
           ambiencias: list[tuple[float, float, str]] | None = None,
           tensao: tuple[Path, str] | None = None) -> Path:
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
        # limpeza leve da narração: corta ronco grave e chiado, comprime um pouco
        partes.append(f"[{k}:a]aresample=48000,highpass=f=70,afftdn=nf=-28,"
                      f"acompressor=threshold=0.15:ratio=2.5:attack=8:release=120,"
                      f"aformat=channel_layouts=stereo,adelay={ms}|{ms}[v{k}]")
    n = len(vozes)
    partes.append("".join(f"[v{k}]" for k in range(n)) + f"amix=inputs={n}:normalize=0:duration=longest,"
                  f"apad=whole_dur={total:.3f},atrim=0:{total:.3f}[voz]")
    atual = "[voz]"
    idx = n
    if eventos:
        sfx = []
        vezes: dict[str, int] = {}
        for j, (t, nome) in enumerate(eventos):
            vez = vezes.get(nome, 0)
            vezes[nome] = vez + 1
            entradas += ["-i", str(audio.efeito_para(nome, vez))]  # take real alternado (ou o sintetizado)
            ms = max(0, int((t - (0.15 if nome in ("whoosh", "swoosh") else 0.0)) * 1000))
            partes.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={ms}|{ms},"
                          f"volume={audio.volume_efeito(nome)}[sx{j}]")
            sfx.append(f"[sx{j}]")
            idx += 1
        partes.append(f"{atual}{''.join(sfx)}amix=inputs={len(sfx) + 1}:normalize=0:duration=first[comsfx]")
        atual = "[comsfx]"
    from lampworks.producao import audio as mod_audio

    if ambiencias:
        amb = []
        for j, (ini, dur, nome) in enumerate(ambiencias):
            entradas += ["-i", str(mod_audio.ambiencia(nome, dur))]
            ms = max(0, int(ini * 1000))
            partes.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{dur:.3f},"
                          f"afade=t=in:d=0.6,afade=t=out:st={max(0.0, dur - 0.8):.3f}:d=0.8,volume=0.32,"
                          f"adelay={ms}|{ms}[am{j}]")
            amb.append(f"[am{j}]")
            idx += 1
        partes.append(f"{atual}{''.join(amb)}amix=inputs={len(amb) + 1}:normalize=0:duration=first[comamb]")
        atual = "[comamb]"
    if musica is not None and tensao is not None:  # trilha base + camada de tensão que segue o arco das cenas
        entradas += ["-stream_loop", "-1", "-i", str(musica), "-stream_loop", "-1", "-i", str(tensao[0])]
        partes.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{total:.3f}[base]")
        partes.append(f"[{idx + 1}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{total:.3f},"
                      f"volume='{tensao[1]}':eval=frame[ten]")
        partes.append("[base][ten]amix=inputs=2:normalize=0[musmix]")
        partes.append(f"[musmix]volume=0.22,afade=t=in:d=1,afade=t=out:st={max(0.0, total - 2):.3f}:d=2[mus]")
        partes.append(f"{atual}asplit[principal][chave]")
        partes.append("[mus][chave]sidechaincompress=threshold=0.02:ratio=10:attack=15:release=350[abaixada]")
        partes.append("[principal][abaixada]amix=inputs=2:normalize=0:duration=first[commusica]")
        atual = "[commusica]"
        musica = None
    if musica is not None:
        entradas += ["-stream_loop", "-1", "-i", str(musica)]
        partes.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{total:.3f},"
                      f"volume=0.22,afade=t=in:d=1,afade=t=out:st={max(0.0, total - 2):.3f}:d=2[mus]")
        partes.append(f"{atual}asplit[principal][chave]")
        partes.append("[mus][chave]sidechaincompress=threshold=0.02:ratio=10:attack=15:release=350[abaixada]")
        partes.append("[principal][abaixada]amix=inputs=2:normalize=0:duration=first[commusica]")
        atual = "[commusica]"
    # 1ª passada: mixagem em WAV (sem perdas), já perto do alvo
    bruto = destino.with_suffix(".mix.wav")
    partes.append(f"{atual}loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,"
                  f"afade=t=out:st={max(0.0, total - 0.4):.3f}:d=0.4[a]")
    midia.ffmpeg(*entradas, "-filter_complex", ";".join(partes), "-map", "[a]",
                 "-c:a", "pcm_s16le", "-t", f"{total:.3f}", str(bruto), tempo_limite=3600)
    # 2ª passada: mede o volume integrado de verdade, corrige o ganho para -14 LUFS e limita o pico em -1 dB
    # (sem "auto level", que empurra o som contra o teto)
    medido = midia.loudness(bruto)
    ganho = 0.0 if medido is None or medido < -60 else max(-12.0, min(12.0, -14.0 - medido))
    midia.ffmpeg("-i", str(bruto), "-af", f"volume={ganho:.2f}dB,alimiter=limit=0.89:level=false:attack=3:release=60",
                 "-c:a", "aac", "-b:a", "192k", str(destino), tempo_limite=1800)
    bruto.unlink(missing_ok=True)
    return destino


def juntar_audio_video(video: Path, audio: Path, destino: Path) -> Path:
    midia.ffmpeg("-i", str(video), "-i", str(audio), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                 "-c:a", "copy", "-shortest", "-movflags", "+faststart", str(destino), tempo_limite=600)
    return destino
