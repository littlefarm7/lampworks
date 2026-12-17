"""Produção de áudio original: efeitos sonoros e trilha sintetizados (sem direitos autorais).

Os efeitos e a trilha são gerados pelo FFmpeg a partir de ondas simples, então são
originais do LampWorks e podem ser usados em qualquer vídeo. Músicas da pasta musicas/
(livres de direitos, colocadas pela pessoa) têm prioridade sobre a trilha sintetizada.
"""

from __future__ import annotations

import json

import hashlib
from pathlib import Path

from lampworks import midia
from lampworks.config import ler_chave, pasta_dados

# efeito -> (fonte lavfi, filtros, volume relativo na mixagem)
EFEITOS = {
    "whoosh": ("anoisesrc=d=0.45:c=pink:r=48000:a=0.6",
               "highpass=f=500,lowpass=f=5000,afade=t=in:d=0.2,afade=t=out:st=0.2:d=0.25,volume=1.8", 0.35),
    "impacto": ("aevalsrc='0.9*sin(2*PI*(55+80*exp(-t*18))*t)*exp(-t*6)':d=0.8:s=48000",
                "lowpass=f=900,volume=1.2", 0.55),
    "clique": ("aevalsrc='sin(2*PI*2200*t)*exp(-t*140)':d=0.08:s=48000", "highpass=f=800,volume=0.8", 0.3),
    "mecanico": ("aevalsrc='sin(2*PI*1400*t)*exp(-mod(t,0.11)*90)*lt(t,0.9)':d=1.0:s=48000",
                 "highpass=f=400,lowpass=f=6000,volume=0.7", 0.3),
    "sino": ("aevalsrc='(0.6*sin(2*PI*880*t)+0.3*sin(2*PI*1760*t)+0.15*sin(2*PI*2640*t))*exp(-t*2.2)':d=2.2:s=48000",
             "volume=0.7", 0.3),
    "vapor": ("anoisesrc=d=1.4:c=white:r=48000:a=0.5",
              "highpass=f=1800,lowpass=f=9000,afade=t=in:d=0.15,afade=t=out:st=0.6:d=0.8,volume=0.45", 0.3),
    "subida": ("aevalsrc='0.5*sin(2*PI*(200+900*t*t)*t)*min(1,t*2)':d=1.2:s=48000",
               "afade=t=out:st=1.0:d=0.2,volume=0.5", 0.25),
    # 5.0: variações para não repetir o mesmo som em todo corte (o "tell" mais comum de vídeo feito por template)
    "swoosh": ("anoisesrc=d=0.62:c=pink:r=48000:a=0.7",
               "highpass=f=260,lowpass=f=7000,flanger=delay=2:depth=6:speed=1.6,"
               "afade=t=in:st=0:d=0.36:curve=exp,afade=t=out:st=0.36:d=0.26,volume=2.0", 0.33),
    "pop": ("aevalsrc='0.9*sin(2*PI*(520+1100*exp(-t*45))*t)*exp(-t*30)':d=0.22:s=48000",
            "highpass=f=180,lowpass=f=5000,volume=0.9", 0.4),
    "riser": ("aevalsrc='(0.32*sin(2*PI*(170+520*t*t)*t)+0.18*(random(0)-0.5))*pow(t/1.6,1.6)':d=1.6:s=48000",
              "highpass=f=160,lowpass=f=9000,afade=t=out:st=1.52:d=0.08,volume=0.75", 0.3),
    "brilho": ("aevalsrc='0.4*sin(2*PI*2637*t)*exp(-t*9)+0.3*sin(2*PI*3520*(t-0.07))*exp(-max(0,t-0.07)*9)*gte(t,0.07)':d=0.7:s=48000",
               "volume=0.6", 0.25),
}

# clima -> (notas da progressão em Hz (raiz de cada acorde), menor?, batidas por minuto, nome)
CLIMAS = {
    "epico": ([110.0, 87.31, 130.81, 98.0], True, 72, "épica"),
    "tenso": ([73.42, 77.78, 73.42, 69.3], True, 60, "tensa"),
    "misterio": ([98.0, 92.5, 87.31, 82.41], True, 56, "misteriosa"),
    "animado": ([130.81, 98.0, 110.0, 87.31], False, 104, "animada"),
    "calmo": ([130.81, 110.0, 87.31, 98.0], False, 70, "calma"),
}
PALAVRAS_CLIMA = {
    "epico": ("épic", "epic", "histór", "histor", "grand", "heroic", "heróic", "industrial", "guerra", "militar"),
    "tenso": ("tens", "suspense", "drama", "perig", "medo"),
    "misterio": ("mist", "sombr", "escur", "enigm", "terror"),
    "animado": ("anim", "alegr", "curios", "divert", "energ", "rápid", "pop"),
    "calmo": ("calm", "suav", "relax", "tranq", "leve"),
}


# 5.1: efeitos REAIS (gravações CC0 do Freesound pelo Openverse) no lugar dos sintetizados, quando há internet.
BUSCA_REAL = {  # efeito -> (buscas, duração máxima em s, o título precisa ter uma destas, proibidas no título)
    "whoosh": (["whoosh", "whoosh transition"], 0.9, ("whoosh", "swoosh", "swish", "woosh"), ()),
    "swoosh": (["swoosh", "swish transition"], 0.9, ("swoosh", "swish", "swosh", "whoosh", "whip"), ()),
    "impacto": (["cinematic impact", "boom impact trailer"], 1.8, ("impact", "boom", "hit", "slam"),
                ("punch", "boxing", "body", "kick")),
    "pop": (["ui pop", "bubble pop"], 0.45, ("pop",), ("mouth", "music", "song")),
    "riser": (["riser", "tension riser"], 1.8, ("riser", "rise", "swell", "build"), ("inhale", "breath", "voice")),
    "clique": (["ui click", "button click"], 0.3, ("click",), ("mouth", "tongue")),
    "subida": (["swell riser"], 1.6, ("swell", "rise", "riser"), ("voice",)),
    "brilho": (["shimmer", "sparkle chime"], 1.0, ("shimmer", "sparkle", "chime"), ()),
    "sino": (["bell ding"], 1.8, ("bell", "ding"), ()),
    "mecanico": (["mechanical clank"], 1.2, ("mechan", "clank", "gear"), ()),
    "vapor": (["steam hiss"], 1.4, ("steam", "hiss"), ()),
}
RUIM_SEMPRE = ("voice", "vocal", "speech", "scream", "fart", "burp", "mouth", "kiss", "music loop", "song")
TAKES_REAIS = 3


def _preparar_real(origem: Path, destino: Path, maximo: float) -> Path | None:
    """Corta o silêncio do começo, limita a duração, dá fade no fim e acerta o pico em -3 dB."""
    try:
        bruto = destino.with_suffix(".tmp.wav")
        midia.ffmpeg("-i", str(origem), "-af", f"silenceremove=start_periods=1:start_threshold=-45dB,"
                     f"atrim=0:{maximo:.2f},afade=t=out:st={max(0.05, maximo - 0.12):.2f}:d=0.12,"
                     "aresample=48000,aformat=channel_layouts=stereo", str(bruto), tempo_limite=60)
        proc = midia.rodar([midia._binario("ffmpeg"), "-hide_banner", "-i", str(bruto), "-af", "volumedetect",
                            "-f", "null", "-"], tempo_limite=60)
        pico = next((float(l.split("max_volume:")[1].split("dB")[0]) for l in proc.stderr.splitlines()
                     if "max_volume" in l), None)
        if pico is None or pico < -60:
            bruto.unlink(missing_ok=True)
            return None
        midia.ffmpeg("-i", str(bruto), "-af", f"volume={-3 - pico:.2f}dB", str(destino), tempo_limite=60)
        bruto.unlink(missing_ok=True)
        return destino
    except Exception:
        return None


def efeitos_reais(nome: str) -> list[Path]:
    """Takes reais já baixados (e baixa até 3 na primeira vez). Lista vazia = usa o sintetizado."""
    if nome not in BUSCA_REAL or ler_chave("LAMPWORKS_SFX_REAIS") == "0":
        return []
    pasta = pasta_dados() / "cache" / "sfx_reais" / nome
    prontos = sorted(pasta.glob("take_*.wav"))
    if prontos or (pasta / ".tentou").exists():
        return prontos
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / ".tentou").write_text("1", encoding="utf-8")
    try:
        from lampworks import midia_busca

        buscas, maximo, precisa, proibidas = BUSCA_REAL[nome]
        candidatos, vistos = [], set()
        for busca in buscas:
            for item in midia_busca.buscar(busca, "audio", fontes=["openverse"], por_fonte=20)["resultados"]:
                if item["id"] not in vistos:
                    vistos.add(item["id"])
                    candidatos.append(item)
        k = 0
        for item in candidatos:
            titulo = (item.get("titulo") or "").lower()
            if item["licenca"] != "cc0" or not item.get("duracao_s") or item["duracao_s"] > 12:
                continue  # só CC0 (sem obrigação de crédito) e sons curtos
            if not any(p in titulo for p in precisa) or any(p in titulo for p in proibidas + RUIM_SEMPRE):
                continue  # o nome tem que dizer o que é (o agente não ouve: o título é a pista)
            try:
                arq = midia_busca.baixar(item)
            except Exception:
                continue
            feito = _preparar_real(Path(arq["arquivo"]), pasta / f"take_{k}.wav", maximo)
            if feito:
                (pasta / f"take_{k}.json").write_text(json.dumps(arq, ensure_ascii=False), encoding="utf-8")
                k += 1
            if k >= TAKES_REAIS:
                break
    except Exception:
        pass
    return sorted(pasta.glob("take_*.wav"))


def efeito_para(nome: str, vez: int = 0) -> Path:
    """O som do efeito para a vez N no vídeo: gravação real (alternando takes) ou o sintetizado."""
    reais = efeitos_reais(nome)
    if reais:
        return reais[vez % len(reais)]
    if nome in ("swoosh",) and "swoosh" not in EFEITOS:
        nome = "whoosh"
    return efeito(nome)


def efeito(nome: str) -> Path:
    if nome not in EFEITOS:
        raise ValueError(f"Efeito desconhecido: {nome}")
    destino = pasta_dados() / "cache" / "sfx" / f"{nome}-v5.wav"  # v5: níveis refeitos na 5.0
    if not destino.exists():
        destino.parent.mkdir(parents=True, exist_ok=True)
        fonte, filtros, _ = EFEITOS[nome]
        midia.ffmpeg("-f", "lavfi", "-i", fonte, "-af", f"{filtros},aformat=channel_layouts=stereo",
                     "-ar", "48000", str(destino), tempo_limite=60)
    return destino


def volume_efeito(nome: str) -> float:
    return EFEITOS.get(nome, ("", "", 0.3))[2]


def clima_de(texto: str) -> str:
    t = (texto or "").lower()
    for clima, palavras in PALAVRAS_CLIMA.items():
        if any(p in t for p in palavras):
            return clima
    return "animado"


def _expressao(clima: str) -> str:
    """Expressão do aevalsrc: pad de acordes + baixo + pulso leve, mudando de acorde a cada compasso."""
    raizes, menor, bpm, _ = CLIMAS[clima]
    compasso = 4 * 60 / bpm
    terca = 1.1892 if menor else 1.2599  # 3ª menor ou maior
    quinta = 1.4983

    def nota(mult: float) -> str:
        r0, r1, r2, r3 = raizes
        return (f"if(lt(mod(t,{4 * compasso:.4f}),{compasso:.4f}),{r0 * mult:.3f},"
                f"if(lt(mod(t,{4 * compasso:.4f}),{2 * compasso:.4f}),{r1 * mult:.3f},"
                f"if(lt(mod(t,{4 * compasso:.4f}),{3 * compasso:.4f}),{r2 * mult:.3f},{r3 * mult:.3f})))")

    batida = 60 / bpm
    pad = (f"0.16*sin(2*PI*{nota(2)}*t)+0.12*sin(2*PI*{nota(2 * terca)}*t)"
           f"+0.12*sin(2*PI*{nota(2 * quinta)}*t)+0.06*sin(2*PI*{nota(4.004)}*t)")
    baixo = f"0.22*sin(2*PI*{nota(1)}*t)*(0.6+0.4*exp(-mod(t,{batida:.4f})*5))"
    pulso = f"0.10*sin(2*PI*55*t)*exp(-mod(t,{2 * batida:.4f})*14)"
    return f"({pad})*(0.75+0.25*sin(2*PI*t/{compasso:.4f}))+{baixo}+{pulso}"


def trilha_original(clima_texto: str, duracao: float, semente: str = "") -> tuple[Path, str]:
    """Gera (ou reaproveita) a trilha sintetizada do clima. Devolve (arquivo, descrição)."""
    clima = clima_de(clima_texto)
    dur = max(4.0, round(duracao + 1, 1))
    chave = hashlib.sha1(f"{clima}-{dur}".encode()).hexdigest()[:12]
    destino = pasta_dados() / "cache" / "trilhas" / f"{clima}-{chave}.m4a"
    if not destino.exists():
        destino.parent.mkdir(parents=True, exist_ok=True)
        midia.ffmpeg("-f", "lavfi", "-i", f"aevalsrc='{_expressao(clima)}':s=48000:d={dur}",
                     "-af", "lowpass=f=3200,aecho=0.8:0.6:120|240:0.25|0.15,"
                            "afade=t=in:d=1.5,aformat=channel_layouts=stereo,volume=0.8",
                     "-c:a", "aac", "-b:a", "160k", str(destino), tempo_limite=600)
    return destino, f"trilha original sintetizada ({CLIMAS[clima][3]})"


# ---------------------------------------------------------------- ambiências (fundo sonoro contínuo da cena)

AMBIENCIAS = {
    "vento": "anoisesrc=c=brown:r=48000:a=0.5,lowpass=f=500,tremolo=f=0.15:d=0.6,volume=1.4",
    "chuva": "anoisesrc=c=white:r=48000:a=0.35,highpass=f=1200,lowpass=f=7000,tremolo=f=11:d=0.15",
    "fabrica": "anoisesrc=c=brown:r=48000:a=0.5,lowpass=f=220,volume=1.6[a];"
               "aevalsrc='0.25*sin(2*PI*55*t)*(0.5+0.5*sin(2*PI*1.6*t))+0.12*sin(2*PI*1200*t)*exp(-mod(t,0.62)*40)':s=48000[b];"
               "[a][b]amix=inputs=2:normalize=0",
    "noite": "aevalsrc='0.05*sin(2*PI*4200*t)*(0.5+0.5*sin(2*PI*14*t))*gt(sin(2*PI*0.7*t),0.3)':s=48000,"
             "highpass=f=2500[a];anoisesrc=c=pink:r=48000:a=0.06,lowpass=f=900[b];[a][b]amix=inputs=2:normalize=0",
    "oceano": "anoisesrc=c=pink:r=48000:a=0.5,lowpass=f=1400,tremolo=f=0.12:d=0.85",
    "cidade": "anoisesrc=c=brown:r=48000:a=0.45,lowpass=f=700,volume=1.2[a];"
              "aevalsrc='0.04*sin(2*PI*420*t)*gt(sin(2*PI*0.09*t),0.97)':s=48000[b];[a][b]amix=inputs=2:normalize=0",
    "fogo": "anoisesrc=c=pink:r=48000:a=0.3,bandpass=f=600:w=500,tremolo=f=7:d=0.5",
    "caverna": "anoisesrc=c=brown:r=48000:a=0.25,lowpass=f=300,aecho=0.8:0.7:400|900:0.4|0.25",
}


def ambiencia(nome: str, duracao: float) -> Path:
    if nome not in AMBIENCIAS:
        raise ValueError(f"Ambiência desconhecida: {nome} (use {', '.join(AMBIENCIAS)})")
    dur = max(2.0, round(duracao + 0.5, 1))
    destino = pasta_dados() / "cache" / "ambiencias" / f"{nome}-{dur}.wav"
    if not destino.exists():
        destino.parent.mkdir(parents=True, exist_ok=True)
        grafo = AMBIENCIAS[nome]
        if ";" in grafo:  # grafo com duas fontes
            primeiro, resto = grafo.split("[a];", 1)
            grafo = f"{primeiro},atrim=0:{dur}[a];" + resto.replace("[b];", f",atrim=0:{dur}[b];")
            midia.ffmpeg("-filter_complex", f"{grafo},atrim=0:{dur},aformat=channel_layouts=stereo[s]", "-map", "[s]",
                         "-ar", "48000", str(destino), tempo_limite=300)
        else:
            midia.ffmpeg("-f", "lavfi", "-i", f"{grafo},atrim=0:{dur}", "-af", "aformat=channel_layouts=stereo",
                         "-ar", "48000", str(destino), tempo_limite=300)
    return destino


# ---------------------------------------------------------------- trilha com arco de tensão

def camada_tensao(clima_texto: str, duracao: float) -> Path:
    """Percussão e graves que entram quando a cena fica tensa (o volume é controlado pelo arco)."""
    clima = clima_de(clima_texto)
    _, _, bpm, _ = CLIMAS[clima]
    batida = 60 / bpm
    dur = max(4.0, round(duracao + 1, 1))
    destino = pasta_dados() / "cache" / "trilhas" / f"tensao-{clima}-{dur}.m4a"
    if not destino.exists():
        destino.parent.mkdir(parents=True, exist_ok=True)
        expr = (f"0.55*sin(2*PI*(48+60*exp(-mod(t,{batida:.4f})*22))*t)*exp(-mod(t,{batida:.4f})*7)"
                f"+0.18*sin(2*PI*{CLIMAS[clima][0][0]:.2f}*t)*(0.6+0.4*sin(2*PI*t/{batida * 2:.4f}))"
                f"+0.08*sin(2*PI*{CLIMAS[clima][0][0] * 4:.2f}*t)*exp(-mod(t+{batida / 2:.4f},{batida:.4f})*18)")
        midia.ffmpeg("-f", "lavfi", "-i", f"aevalsrc='{expr}':s=48000:d={dur}",
                     "-af", "lowpass=f=2500,aformat=channel_layouts=stereo,volume=0.9",
                     "-c:a", "aac", "-b:a", "160k", str(destino), tempo_limite=600)
    return destino


def envelope(pontos: list[tuple[float, float]]) -> str:
    """Expressão de volume do FFmpeg que liga os pontos (tempo, nível) por retas."""
    pontos = sorted(pontos)
    if not pontos:
        return "0"
    expr = f"{pontos[-1][1]:.3f}"
    for (t0, v0), (t1, v1) in reversed(list(zip(pontos, pontos[1:]))):
        if t1 - t0 < 1e-3:
            continue
        expr = f"if(lt(t,{t1:.3f}),{v0:.3f}+({v1 - v0:.3f})*(t-{t0:.3f})/{t1 - t0:.3f},{expr})"
    return f"if(lt(t,{pontos[0][0]:.3f}),{pontos[0][1]:.3f},{expr})"
