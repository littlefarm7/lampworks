"""Tela única de Números (6.0): Início, Resultados e Painel no mesmo lugar, com os mesmos totais."""

from __future__ import annotations

import re
from datetime import date

from lampworks import google_oauth, moldes, painel, pedidos, vendas
from lampworks.db import resumo_painel
from lampworks.web import graficos


def passos() -> list[dict]:
    from lampworks import hermes

    canais_ = [c for c in google_oauth.canais() if c.ativo]
    lista = moldes.listar()
    return [
        {"titulo": "Ligar o Hermes", "feito": hermes.instalado(), "url": "/hermes",
         "texto": "O Hermes (com o Claude) é quem pensa e escreve. Um clique liga ele ao LampWorks."},
        {"titulo": "Vincular o canal do YouTube", "feito": bool(canais_), "url": "/canais/vincular",
         "texto": "Um assistente guia você no Google. É grátis e leva uns 10 minutos, uma vez só."},
        {"titulo": "Criar o Molde do canal", "feito": bool(lista), "url": "/moldes/novo",
         "texto": "O Molde guarda o jeito do canal: nicho, voz, estilo, legendas e horários."},
    ]


def contexto(mes: str = "", periodo: str = "28", de: str = "", ate: str = "", por_canal: dict | None = None,
             erro: str = "", ok: str = "", atualizado: int = 0) -> dict:
    if mes and not re.fullmatch(r"\d{4}-\d{2}", mes):
        mes = ""
    res_dash = painel.resumo()
    canais_top = sorted(res_dash["canais"], key=lambda c: -c["inscritos"])[:4]
    lista = moldes.listar()
    d0 = moldes.dados_de(lista[0]) if lista else None
    p = passos()
    r_mes = painel.resumo(mes or None)
    for c in r_mes["canais"]:
        c["grafico"] = graficos.linha(c["serie"], largura=480, altura=180)
    r_per = painel.periodo(periodo, mes or None, de or None, ate or None, por_canal or {})
    for c in r_per["cartoes"]:
        c["grafico"] = graficos.linha(c["serie"], largura=420, altura=150) if any(v for _, v in c["serie"]) else None
    canais_ = google_oauth.canais()
    hoje = date.today()
    meses = [f"{(hoje.year * 12 + hoje.month - 1 - i) // 12}-{(hoje.month - 1 - i) % 12 + 1:02d}" for i in range(12)]
    return {
        "resumo": resumo_painel(), "passos": p, "primeira_vez": not all(x["feito"] for x in p),
        "painel": res_dash, "canais_top": canais_top, "g_views": graficos.linha(res_dash["serie_total"]),
        "pedidos_hermes": pedidos.gerais(d0.nome_canal if d0 else "", d0.nicho if d0 else "")[:3],
        "r_mes": r_mes, "r_per": r_per, "mes": mes, "periodo": periodo, "de": de, "ate": ate,
        "periodos": list(painel.PERIODOS), "meses": meses, "por_canal": por_canal or {},
        "kiwify": vendas.configurado(), "canais_total": len(canais_),
        "canais": canais_, "nomes": {c.id: c.nome for c in canais_},
        "manuais": painel.receitas_manuais(), "hoje": hoje.isoformat(),
        "erro": erro, "ok": ok, "atualizado": atualizado,
    }
