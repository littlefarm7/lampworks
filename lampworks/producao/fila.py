"""Produção em massa: uma fila de vídeos, rodando um por vez (ou 2 em PC forte)."""

from __future__ import annotations

import threading
import time

from sqlmodel import col, select

from lampworks.config import ler_chave
from lampworks.db import Producao, agora, sessao
from lampworks.producao import executar

_trava = threading.Lock()
_trabalhadores: list[threading.Thread] = []
_parar = threading.Event()


def paralelo() -> int:
    try:
        return max(1, min(2, int(ler_chave("LAMPWORKS_PARALELO") or 1)))
    except ValueError:
        return 1


def pegar_proxima() -> int | None:
    """Reserva o próximo vídeo da fila (sem dois trabalhadores pegarem o mesmo)."""
    from sqlalchemy import update

    with _trava, sessao() as s:
        for p in s.exec(select(Producao).where(Producao.status == "na_fila").order_by(col(Producao.id))):
            # só pega se ninguém (outra thread ou outro processo) pegou antes
            r = s.execute(update(Producao).where(Producao.id == p.id, Producao.status == "na_fila")
                          .values(status="produzindo", atualizado_em=agora()))
            s.commit()
            if r.rowcount == 1:
                return p.id
        return None


def rodar_ate_esvaziar(qualidade: str | None = None) -> list[int]:
    feitos = []
    while (pid := pegar_proxima()) is not None:
        executar(pid, qualidade)
        feitos.append(pid)
    return feitos


def _laco() -> None:
    while not _parar.is_set():
        pid = pegar_proxima()
        if pid is None:
            _parar.wait(3)
            continue
        executar(pid)


def recuperar_travados() -> int:
    """Vídeos que estavam 'produzindo' quando o app fechou voltam para a fila."""
    with sessao() as s:
        travados = list(s.exec(select(Producao).where(Producao.status == "produzindo")))
        for p in travados:
            p.status = "na_fila"
            s.add(p)
        s.commit()
    return len(travados)


def iniciar_trabalhadores() -> int:
    """Liga os trabalhadores em segundo plano (chamado ao abrir o app)."""
    import os

    if os.environ.get("LAMPWORKS_SEM_FILA"):
        return 0
    vivos = [t for t in _trabalhadores if t.is_alive()]
    if vivos:
        return len(vivos)
    recuperar_travados()
    _parar.clear()
    _trabalhadores.clear()
    for n in range(paralelo()):
        t = threading.Thread(target=_laco, name=f"lampworks-producao-{n}", daemon=True)
        t.start()
        _trabalhadores.append(t)
    return len(_trabalhadores)


def parar_trabalhadores() -> None:
    _parar.set()


def cancelar(pid: int) -> bool:
    with sessao() as s:
        p = s.get(Producao, pid)
        if p is None or p.status not in ("na_fila", "erro"):
            return False
        p.status = "cancelado"
        s.add(p)
        s.commit()
        return True


def resumo() -> dict:
    with sessao() as s:
        todos = list(s.exec(select(Producao.status)))
    contagem = {k: todos.count(k) for k in ("na_fila", "produzindo", "pronto", "erro", "cancelado")}
    return {**contagem, "trabalhadores": sum(t.is_alive() for t in _trabalhadores)}
