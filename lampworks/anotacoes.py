"""5.2 — Anotações: ideias soltas em divisões com nome e cor (painel ao lado da aba Ideias)."""

from __future__ import annotations

import re

from sqlmodel import col, select

from lampworks.db import Anotacao, Divisao, sessao

CORES = ["#FF3B5C", "#B062FF", "#3DDC97", "#FFB020", "#3BA7FF", "#FF7A45", "#E5E7EB"]


def _cor(c: str) -> str:
    return c.upper() if re.fullmatch(r"#[0-9A-Fa-f]{6}", c or "") else CORES[0]


def tudo() -> list[dict]:
    """Divisões na ordem, cada uma com as ideias; as sem divisão vêm primeiro."""
    with sessao() as s:
        divs = list(s.exec(select(Divisao).order_by(col(Divisao.ordem), col(Divisao.id))))
        notas = list(s.exec(select(Anotacao).order_by(col(Anotacao.ordem), col(Anotacao.id))))
    ids = {d.id for d in divs}
    grupos = [{"id": None, "nome": "", "cor": "", "notas": [n for n in notas if n.divisao_id not in ids]}]
    for d in divs:
        grupos.append({"id": d.id, "nome": d.nome, "cor": d.cor, "notas": [n for n in notas if n.divisao_id == d.id]})
    n = 0
    for g in grupos:
        lista = []
        for nota in g["notas"]:
            n += 1  # numeração corrida, como na lista da referência
            lista.append({"id": nota.id, "texto": nota.texto, "numero": n})
        g["notas"] = lista
    return grupos


def adicionar(texto: str, divisao_id: int | None = None) -> Anotacao:
    texto = " ".join((texto or "").split())[:300]
    if not texto:
        raise ValueError("Escreva a ideia.")
    with sessao() as s:
        if divisao_id is not None and s.get(Divisao, divisao_id) is None:
            divisao_id = None
        ultima = s.exec(select(Anotacao).where(Anotacao.divisao_id == divisao_id)
                        .order_by(col(Anotacao.ordem).desc())).first()
        a = Anotacao(texto=texto, divisao_id=divisao_id, ordem=(ultima.ordem + 1) if ultima else 0)
        s.add(a)
        s.commit()
        s.refresh(a)
        return a


def nova_divisao(nome: str, cor: str = "") -> Divisao:
    nome = " ".join((nome or "").split())[:40]
    if not nome:
        raise ValueError("Dê um nome para a divisão.")
    with sessao() as s:
        ultima = s.exec(select(Divisao).order_by(col(Divisao.ordem).desc())).first()
        total = len(list(s.exec(select(Divisao.id))))
        d = Divisao(nome=nome, cor=_cor(cor) if cor else CORES[total % len(CORES)],
                    ordem=(ultima.ordem + 1) if ultima else 0)
        s.add(d)
        s.commit()
        s.refresh(d)
        return d


def editar_divisao(divisao_id: int, nome: str | None = None, cor: str | None = None) -> None:
    with sessao() as s:
        d = s.get(Divisao, divisao_id)
        if d is None:
            raise ValueError("Divisão não encontrada.")
        if nome:
            d.nome = " ".join(nome.split())[:40]
        if cor:
            d.cor = _cor(cor)
        s.add(d)
        s.commit()


def apagar_divisao(divisao_id: int) -> None:
    """As ideias da divisão não somem: voltam para o topo, sem divisão."""
    with sessao() as s:
        for a in s.exec(select(Anotacao).where(Anotacao.divisao_id == divisao_id)):
            a.divisao_id = None
            s.add(a)
        d = s.get(Divisao, divisao_id)
        if d:
            s.delete(d)
        s.commit()


def mover(anotacao_id: int, divisao_id: int | None, posicao: int) -> None:
    """Arrastar e soltar: põe a ideia na divisão, na posição pedida (0 = topo)."""
    with sessao() as s:
        a = s.get(Anotacao, anotacao_id)
        if a is None:
            raise ValueError("Ideia não encontrada.")
        if divisao_id is not None and s.get(Divisao, divisao_id) is None:
            divisao_id = None
        irmas = [n for n in s.exec(select(Anotacao).where(Anotacao.divisao_id == divisao_id)
                                   .order_by(col(Anotacao.ordem), col(Anotacao.id))) if n.id != a.id]
        irmas.insert(max(0, min(posicao, len(irmas))), a)
        a.divisao_id = divisao_id
        for i, n in enumerate(irmas):
            n.ordem = i
            s.add(n)
        s.commit()


def apagar(anotacao_id: int) -> None:
    with sessao() as s:
        a = s.get(Anotacao, anotacao_id)
        if a:
            s.delete(a)
            s.commit()
