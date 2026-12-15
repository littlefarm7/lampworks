"""Piloto automático e tarefas diárias (APScheduler).

Com o app aberto: atualiza o Painel todo dia e, para cada Molde com piloto ligado,
no horário escolhido: caça ideias -> escolhe um vídeo viral ainda não usado ->
cria um ângulo novo -> produz -> agenda nos horários do Molde.
"""

from __future__ import annotations

import asyncio
import os
import re
import threading

from sqlmodel import col, select

from lampworks import ideias, moldes, painel, trabalhos
from lampworks.db import Ideia, Piloto, agora, sessao
from lampworks.producao import criar as criar_producao
from lampworks.producao import fila
from lampworks.provedores import texto


class ErroPiloto(Exception):
    pass


def obter(molde_id: int) -> Piloto:
    with sessao() as s:
        p = s.exec(select(Piloto).where(Piloto.molde_id == molde_id)).first()
        if p is None:
            p = Piloto(molde_id=molde_id)
            s.add(p)
            s.commit()
            s.refresh(p)
        return p


def listar() -> list[Piloto]:
    with sessao() as s:
        return list(s.exec(select(Piloto).order_by(col(Piloto.molde_id))))


def configurar(molde_id: int, ativo: bool | None = None, hora: str | None = None, nicho: str | None = None,
               videos_por_dia: int | None = None) -> Piloto:
    if moldes.obter(molde_id) is None:
        raise ErroPiloto("Molde não encontrado.")
    if hora is not None and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", hora):
        raise ErroPiloto("Use o horário no formato HH:MM.")
    if videos_por_dia is not None and not 1 <= videos_por_dia <= 10:
        raise ErroPiloto("Entre 1 e 10 vídeos por dia.")
    p = obter(molde_id)
    with sessao() as s:
        p = s.get(Piloto, p.id)
        for k, v in (("ativo", ativo), ("hora", hora), ("nicho", nicho), ("videos_por_dia", videos_por_dia)):
            if v is not None:
                setattr(p, k, v.strip()[:120] if isinstance(v, str) and k == "nicho" else v)
        if p.ativo:
            dados = moldes.dados_de(moldes.obter(molde_id))
            if not (p.nicho or dados.nicho):
                raise ErroPiloto("Defina o nicho (no piloto ou no Molde) antes de ligar.")
            if texto.modo_ia() == "agente":
                raise ErroPiloto("No modo agente, a rotina diária é uma tarefa agendada do Hermes "
                                 "(ex.: 'todo dia às 7h, use a skill produzir-video no canal X'). Veja docs/hermes.md.")
            if texto.provedor_disponivel() is None:
                raise ErroPiloto("O piloto precisa da chave do Claude.")
        s.add(p)
        s.commit()
        s.refresh(p)
    recarregar()
    return p


def custo_por_dia(molde_id: int) -> float:
    p = obter(molde_id)
    est = fila.estimar_custo(p.videos_por_dia, molde_id)
    return round(est["total_brl"] + 0.01 * p.videos_por_dia, 2)  # + ângulos


def _usados() -> set[str]:
    with sessao() as s:
        return {i.video_origem for i in s.exec(select(Ideia)) if i.video_origem}


def rodar(molde_id: int, qualidade: str | None = None) -> dict:
    """Uma rodada do piloto. Gasta dinheiro de IA: só roda se o piloto estiver configurado."""
    p = obter(molde_id)
    m = moldes.obter(molde_id)
    if m is None:
        raise ErroPiloto("Molde não encontrado.")
    dados = moldes.dados_de(m)
    nicho = p.nicho or dados.nicho
    if not nicho:
        raise ErroPiloto("Defina o nicho do piloto ou do Molde.")
    formato = "shorts" if dados.formato == "short" else "longos"
    r = asyncio.run(ideias.cacar(nicho, dados.idioma if dados.idioma in ideias.IDIOMAS else "pt", formato))
    usados = _usados()
    candidatos = [v for v in r.videos if v["id"] not in usados]
    criados = []
    for video in candidatos[: p.videos_por_dia]:
        angulos = ideias.angulos_salvos(video["id"]) or asyncio.run(ideias.gerar_angulos(video["id"]))
        if not angulos:
            continue
        ideia = ideias.guardar_ideia(angulos[0].id)
        moldes.ligar_ideia(ideia.id, molde_id)
        prod = criar_producao(molde_id, ideia_id=ideia.id, auto_agendar=True)
        criados.append({"producao_id": prod.id, "tema": prod.tema, "inspirado_em": video["titulo"]})
    resultado = {"molde_id": molde_id, "nicho": nicho, "outliers": len(r.videos), "criados": criados,
                 "aviso": "" if criados else "Nenhum vídeo viral novo neste nicho hoje."}
    with sessao() as s:
        pp = s.get(Piloto, p.id)
        pp.ultimo_em = agora()
        pp.ultimo_resultado = (f"{len(criados)} vídeo(s) na fila" if criados else resultado["aviso"])[:300]
        s.add(pp)
        s.commit()
    trabalhos.iniciar_tudo()
    return resultado


def _rodar_seguro(molde_id: int) -> None:
    try:
        rodar(molde_id)
    except Exception as e:  # registra e segue; o agendador não pode cair
        with sessao() as s:
            pp = s.exec(select(Piloto).where(Piloto.molde_id == molde_id)).first()
            if pp:
                pp.ultimo_em, pp.ultimo_resultado = agora(), f"Erro: {e}"[:300]
                s.add(pp)
                s.commit()


# ---------- Agendador ----------

_agendador = {"obj": None}
_trava = threading.Lock()


def iniciar() -> bool:
    if os.environ.get("LAMPWORKS_SEM_FILA"):
        return False
    from apscheduler.schedulers.background import BackgroundScheduler

    with _trava:
        if _agendador["obj"] is None:
            _agendador["obj"] = BackgroundScheduler()
            _agendador["obj"].start()
    recarregar()
    return True


def recarregar() -> None:
    """Refaz os horários (chamado quando um piloto muda)."""
    from apscheduler.triggers.cron import CronTrigger

    sched = _agendador["obj"]
    if sched is None:
        return
    for job in sched.get_jobs():
        job.remove()
    sched.add_job(painel.atualizar_todos, CronTrigger(hour=6, minute=10), id="painel-diario",
                  misfire_grace_time=6 * 3600, coalesce=True)
    for p in listar():
        if not p.ativo or moldes.obter(p.molde_id) is None:
            continue
        fuso = moldes.dados_de(moldes.obter(p.molde_id)).postagem.fuso
        h, mi = map(int, p.hora.split(":"))
        try:
            gatilho = CronTrigger(hour=h, minute=mi, timezone=fuso)
        except Exception:
            gatilho = CronTrigger(hour=h, minute=mi)
        sched.add_job(_rodar_seguro, gatilho, args=[p.molde_id], id=f"piloto-{p.molde_id}",
                      misfire_grace_time=3 * 3600, coalesce=True)


def proximas_execucoes() -> list[dict]:
    sched = _agendador["obj"]
    if sched is None:
        return []
    return [{"id": j.id, "quando": j.next_run_time.isoformat() if j.next_run_time else None}
            for j in sched.get_jobs()]
