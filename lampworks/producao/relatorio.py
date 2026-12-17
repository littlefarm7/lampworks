"""Production Inspector: o relatório real de cada vídeo (relatorio.json na pasta do vídeo).

Só registra o que aconteceu de fato: etapa, ferramenta usada, tempo, arquivos, erros.
"""

from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

_trava = threading.Lock()

# Quem responde por cada etapa (os agentes do Hermes; o LampWorks executa)
AGENTES = {"Edição": "Editor-chefe (roteiro de edição)", "QA do vídeo": "Diretor de qualidade",
           "Roteiro": "Script Agent", "Revisão": "Script Agent", "Direção": "Creative Director / Storyboard Agent",
           "Voz": "Audio Director", "Tempos": "Audio Director", "Visuais": "2D Animation / 3D Artist Agent",
           "Montagem": "Motion Graphics / Video Editor Agent", "Render": "Video Editor Agent",
           "Thumbnail": "Publishing Agent", "Metadados": "Publishing Agent", "Checagem": "Quality Control Agent"}


def _arq(pasta: Path) -> Path:
    return Path(pasta) / "relatorio.json"


def ler(pasta: Path) -> dict:
    a = _arq(pasta)
    if a.exists():
        try:
            return json.loads(a.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {"etapas": [], "cenas": {}, "erros": [], "rodadas": 0}


def _gravar(pasta: Path, dados: dict) -> None:
    a = _arq(pasta)
    tmp = a.with_suffix(".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(a)


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def nova_rodada(pasta: Path) -> None:
    with _trava:
        d = ler(pasta)
        d["rodadas"] = d.get("rodadas", 0) + 1
        d["ultima_rodada"] = _agora()
        _gravar(pasta, d)


class Etapa:
    """with Etapa(pasta, "Voz", "Edge TTS"): ...  -> registra início, fim, tempo e erro."""

    def __init__(self, pasta: Path, nome: str, ferramenta: str = "", reaproveitada: bool = False,
                 por_cena: bool = False):
        self.pasta, self.nome, self.ferramenta, self.reaproveitada = Path(pasta), nome, ferramenta, reaproveitada
        self.marcar_gerados = por_cena  # etapa feita cena a cena: sem nada novo = reaproveitada
        self.detalhe: str = ""
        self.arquivos: list[str] = []
        self.gerados: int | None = None  # etapas por cena: quantos itens foram feitos nesta rodada

    def __enter__(self):
        self.inicio = time.monotonic()
        self.gerados = 0
        return self

    def _nada_novo(self) -> bool:
        return self.marcar_gerados and self.gerados == 0

    def __exit__(self, tipo, erro, _tb):
        registro = {"etapa": self.nome, "agente": AGENTES.get(self.nome, ""), "ferramenta": self.ferramenta,
                    "quando": _agora(),
                    "segundos": round(time.monotonic() - self.inicio, 2),
                    "status": "erro" if erro else ("reaproveitada" if self.reaproveitada or self._nada_novo() else "ok"),
                    "detalhe": (str(erro)[:500] if erro else self.detalhe), "arquivos": self.arquivos[:50]}
        with _trava:
            d = ler(self.pasta)
            d["etapas"] = [e for e in d["etapas"] if e["etapa"] != self.nome] + [registro]
            if erro:
                d["erros"].append({"etapa": self.nome, "quando": registro["quando"], "erro": str(erro)[:500]})
            _gravar(self.pasta, d)
        return False


def cena(pasta: Path, indice: int, **campos) -> None:
    with _trava:
        d = ler(pasta)
        atual = d["cenas"].get(str(indice), {})
        atual.update(campos)
        d["cenas"][str(indice)] = atual
        _gravar(pasta, d)


def geral(pasta: Path, **campos) -> None:
    with _trava:
        d = ler(pasta)
        d.update(campos)
        _gravar(pasta, d)


def limpar_cena(pasta: Path, indice: int) -> None:
    with _trava:
        d = ler(pasta)
        d["cenas"].pop(str(indice), None)
        _gravar(pasta, d)
