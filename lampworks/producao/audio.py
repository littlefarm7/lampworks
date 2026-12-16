"""Produção de áudio original: efeitos sonoros e trilha sintetizados (sem direitos autorais).

Os efeitos e a trilha são gerados pelo FFmpeg a partir de ondas simples, então são
originais do LampWorks e podem ser usados em qualquer vídeo. Músicas da pasta musicas/
(livres de direitos, colocadas pela pessoa) têm prioridade sobre a trilha sintetizada.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from lampworks import midia
from lampworks.config import pasta_dados

# efeito -> (fonte lavfi, filtros, volume relativo na mixagem)
EFEITOS = {
    "whoosh": ("anoisesrc=d=0.45:c=pink:r=48000:a=0.6",
               "highpass=f=500,lowpass=f=5000,afade=t=in:d=0.2,afade=t=out:st=0.2:d=0.25,volume=0.5", 0.35),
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


def efeito(nome: str) -> Path:
    if nome not in EFEITOS:
        raise ValueError(f"Efeito desconhecido: {nome}")
    destino = pasta_dados() / "cache" / "sfx" / f"{nome}.wav"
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
