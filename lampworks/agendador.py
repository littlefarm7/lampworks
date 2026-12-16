"""Tarefa diária do app: atualizar o Painel com os números do YouTube (APScheduler).

A rotina de criar vídeos todo dia não fica aqui: é uma tarefa agendada do Hermes
(ex.: "todo dia às 7h, use a skill produzir-video no canal X"). Veja docs/hermes.md.
"""

from __future__ import annotations

import os
import threading

from lampworks import painel

_agendador = {"obj": None}
_trava = threading.Lock()


def iniciar() -> bool:
    if os.environ.get("LAMPWORKS_SEM_FILA"):
        return False
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.cron import CronTrigger

    with _trava:
        if _agendador["obj"] is None:
            sched = BackgroundScheduler()
            sched.add_job(painel.atualizar_todos, CronTrigger(hour=6, minute=10), id="painel-diario",
                          misfire_grace_time=6 * 3600, coalesce=True)
            sched.start()
            _agendador["obj"] = sched
    return True
