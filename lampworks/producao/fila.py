"""Produção em massa: uma fila de vídeos, rodando um por vez (ou 2 em PC forte)."""

from __future__ import annotations

import threading
import time

from sqlmodel import col, select

from lampworks import moldes
from lampworks.config import ler_chave
from lampworks.db import Producao, agora, sessao
from lampworks.producao import executar, roteiro
from lampworks.provedores import texto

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


# ---------- Estimativa de custo ----------

def estimar_custo(quantidade: int, molde_id: int | None = None) -> dict:
    """'Este lote de N vídeos deve custar cerca de R$ X'. Usa o custo real dos últimos vídeos."""
    with sessao() as s:
        consulta = select(Producao).where(Producao.status == "pronto", Producao.demo == False)  # noqa: E712
        if molde_id is not None:
            consulta = consulta.where(Producao.molde_id == molde_id)
        recentes = list(s.exec(consulta.order_by(col(Producao.id).desc()).limit(10)))
    if len(recentes) >= 3:
        por_video = sum(p.custo_brl for p in recentes) / len(recentes)
        base = f"média real dos últimos {len(recentes)} vídeos"
    else:
        por_video = _estimativa_teorica(molde_id)
        base = "estimativa pelos preços (ainda não há vídeos suficientes para a média real)"
    return {"quantidade": quantidade, "por_video_brl": round(por_video, 4),
            "total_brl": round(por_video * quantidade, 2), "base": base,
            "modo": (ler_chave("LAMPWORKS_MODO") or "completo")}


def _estimativa_teorica(molde_id: int | None) -> float:
    if texto.provedor_disponivel() is None:
        return 0.0
    dados = moldes.dados_de(moldes.obter(molde_id)) if molde_id and moldes.obter(molde_id) else moldes.padrao("x")
    plano = roteiro.plano(dados)
    saida_roteiro = plano["palavras"] * 1.7 + 2500  # texto + JSON + raciocínio
    total = texto.custo_brl(texto.modelo_roteiro(), 3000, int(saida_roteiro))
    total += texto.custo_brl(texto.modelo("barato"), 4000 + plano["palavras"] * 2, int(plano["palavras"] * 1.7 + 800))
    total += texto.custo_brl(texto.modelo("barato"), 3000, 900)
    from lampworks.producao.voz import PRECO_USD_1K

    if dados.voz.provedor in PRECO_USD_1K:
        total += plano["palavras"] * 6 / 1000 * PRECO_USD_1K[dados.voz.provedor] * texto.cotacao_dolar()
    if (ler_chave("LAMPWORKS_IMAGEM_IA") or "").lower() == "openai":
        total += plano["cenas"] * float(ler_chave("LAMPWORKS_CUSTO_IMAGEM_USD") or 0.016) * texto.cotacao_dolar()
    return total
