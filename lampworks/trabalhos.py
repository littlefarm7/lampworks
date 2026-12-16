"""Tarefas em segundo plano (produção, upload, agendador) num só processo por vez.

O app aberto e o servidor MCP podem rodar juntos. Quem pegar a trava primeiro
cuida da fila; o outro só põe pedidos na fila (o banco é o mesmo).
"""

from __future__ import annotations

import os

from lampworks.config import pasta_dados

_trava = {"arquivo": None}


def pegar_trava() -> bool:
    if _trava["arquivo"] is not None:
        return True
    caminho = pasta_dados() / ".trabalhos.lock"
    f = open(caminho, "a+")
    try:
        if os.name == "nt":
            import msvcrt

            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return False
    _trava["arquivo"] = f
    return True


def iniciar_tudo() -> bool:
    """Liga produção, upload e agendador se este processo for o dono. Devolve se ligou."""
    if os.environ.get("LAMPWORKS_SEM_FILA") or not pegar_trava():
        return False
    from lampworks import agendador, upload
    from lampworks.producao import fila

    fila.iniciar_trabalhadores()
    upload.iniciar_trabalhador()
    agendador.iniciar()
    return True
