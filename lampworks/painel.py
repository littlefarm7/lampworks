"""Módulo 5 — Painel: views, inscritos, receita, vendas, parcerias, custo de IA e lucro.

Os números dos canais vêm da YouTube Analytics API, uma vez por dia. A receita
estimada só aparece em canal monetizado (escopo de receita pedido no login).
"""

from __future__ import annotations

from datetime import date, timedelta

import httpx
from sqlmodel import col, func, select

from lampworks import cota, google_oauth
from lampworks.db import Canal, CustoIA, MetricaDia, Producao, Publicacao, ReceitaManual, agora, sessao

ANALYTICS = "https://youtubeanalytics.googleapis.com/v2/reports"
DIAS = 65  # 30 dias + 30 anteriores (para a variação) + atraso do Analytics


class ErroPainel(Exception):
    pass


# ---------- Atualizar do YouTube ----------

def _relatorio(token: str, inicio: date, fim: date, com_receita: bool, cliente: httpx.Client) -> httpx.Response:
    metricas = "views,estimatedMinutesWatched,subscribersGained,subscribersLost"
    if com_receita:
        metricas += ",estimatedRevenue"
    return cliente.get(ANALYTICS, headers={"Authorization": f"Bearer {token}"}, params={
        "ids": "channel==MINE", "startDate": inicio.isoformat(), "endDate": fim.isoformat(),
        "metrics": metricas, "dimensions": "day", "sort": "day", "currency": "BRL"})


def atualizar_canal(canal: Canal, cliente: httpx.Client, dias: int = DIAS) -> dict:
    """Puxa os últimos dias do canal e grava (substitui os dias que já existiam)."""
    token = google_oauth.token_de_acesso(canal.youtube_id)
    fim = date.today() - timedelta(days=1)
    inicio = fim - timedelta(days=dias - 1)
    aviso = ""
    resp = _relatorio(token, inicio, fim, canal.monetizado, cliente)
    if resp.status_code == 403 and canal.monetizado:
        aviso = "Sem permissão para ler a receita. Reconecte o canal marcando 'monetizado'."
        resp = _relatorio(token, inicio, fim, False, cliente)
    if resp.status_code == 401:
        raise google_oauth.ErroLogin("O login do canal venceu. Conecte o canal de novo em Upload.")
    if resp.status_code != 200:
        raise ErroPainel(f"A YouTube Analytics API respondeu com erro {resp.status_code}: {resp.text[:200]}")
    dados = resp.json()
    nomes = [c["name"] for c in dados.get("columnHeaders", [])]
    linhas = [dict(zip(nomes, r)) for r in dados.get("rows", []) or []]

    # inscritos totais (1 unidade da Data API)
    cota.gastar("channels")
    r2 = cliente.get("https://www.googleapis.com/youtube/v3/channels", params={"part": "statistics", "mine": "true"},
                     headers={"Authorization": f"Bearer {token}"})
    with sessao() as s:
        c = s.get(Canal, canal.id)
        if r2.status_code == 200 and r2.json().get("items"):
            st = r2.json()["items"][0]["statistics"]
            if not st.get("hiddenSubscriberCount"):
                c.inscritos = int(st.get("subscriberCount", c.inscritos))
            s.add(c)
        existentes = {m.dia: m for m in s.exec(select(MetricaDia).where(
            MetricaDia.canal_id == canal.id, MetricaDia.dia >= inicio))}
        for linha in linhas:
            dia = date.fromisoformat(linha["day"])
            m = existentes.get(dia) or MetricaDia(canal_id=canal.id, dia=dia)
            m.views = int(linha.get("views", 0))
            m.minutos = float(linha.get("estimatedMinutesWatched", 0))
            m.inscritos_ganhos = int(linha.get("subscribersGained", 0))
            m.inscritos_perdidos = int(linha.get("subscribersLost", 0))
            m.receita_brl = float(linha["estimatedRevenue"]) if "estimatedRevenue" in linha else None
            m.atualizado_em = agora()
            s.add(m)
        s.commit()
    return {"canal": canal.nome, "dias": len(linhas), "aviso": aviso}


def atualizar_todos(cliente: httpx.Client | None = None) -> list[dict]:
    with sessao() as s:
        canais = list(s.exec(select(Canal).where(Canal.ativo == True, Canal.youtube_id != None)))  # noqa: E711,E712
    proprio = cliente is None
    cliente = cliente or httpx.Client(timeout=60)
    resultados = []
    try:
        for c in canais:
            try:
                resultados.append(atualizar_canal(c, cliente))
            except (ErroPainel, google_oauth.ErroLogin, cota.CotaEsgotada, httpx.HTTPError) as e:
                resultados.append({"canal": c.nome, "dias": 0, "erro": str(e) or type(e).__name__})
    finally:
        if proprio:
            cliente.close()
    return resultados


# ---------- Receitas manuais ----------

def registrar_receita(canal_id: int, tipo: str, valor: float, descricao: str = "",
                      dia: date | None = None) -> ReceitaManual:
    if tipo not in ("venda", "parceria"):
        raise ErroPainel("Tipo precisa ser 'venda' ou 'parceria'.")
    if valor <= 0:
        raise ErroPainel("O valor precisa ser maior que zero.")
    with sessao() as s:
        if s.get(Canal, canal_id) is None:
            raise ErroPainel("Canal não encontrado.")
        r = ReceitaManual(canal_id=canal_id, tipo=tipo, valor_brl=round(valor, 2),
                          descricao=descricao[:200], dia=dia or date.today())
        s.add(r)
        s.commit()
        s.refresh(r)
        return r


def apagar_receita(receita_id: int) -> None:
    with sessao() as s:
        r = s.get(ReceitaManual, receita_id)
        if r:
            s.delete(r)
            s.commit()


def receitas_manuais(limite: int = 50) -> list[ReceitaManual]:
    with sessao() as s:
        return list(s.exec(select(ReceitaManual).order_by(col(ReceitaManual.dia).desc()).limit(limite)))


# ---------- Custos ----------

def _canal_da_producao(s, p: Producao) -> int | None:
    pub = s.exec(select(Publicacao).where(Publicacao.producao_id == p.id)).first()
    if pub:
        return pub.canal_id
    canais = list(s.exec(select(Canal).where(Canal.molde_id == p.molde_id))) if p.molde_id else []
    escolhido = next((c for c in canais if c.idioma == p.idioma), canais[0] if canais else None)
    return escolhido.id if escolhido else None


def custos(inicio: date, fim: date) -> dict:
    """Custo de IA no período: total, por canal e por vídeo."""
    with sessao() as s:
        linhas = list(s.exec(select(CustoIA).where(func.date(CustoIA.criado_em) >= inicio.isoformat(),
                                                   func.date(CustoIA.criado_em) <= fim.isoformat())))
        prods = {p.id: p for p in s.exec(select(Producao))}
        canal_de = {pid: _canal_da_producao(s, p) for pid, p in prods.items()}
        por_canal: dict = {}
        por_video: dict = {}
        por_tarefa: dict = {}
        for c in linhas:
            cid = canal_de.get(c.producao_id) if c.producao_id else None
            por_canal[cid] = por_canal.get(cid, 0.0) + c.valor_brl
            tarefa = c.tarefa.split(":")[0]
            por_tarefa[tarefa] = por_tarefa.get(tarefa, 0.0) + c.valor_brl
            if c.producao_id:
                por_video[c.producao_id] = por_video.get(c.producao_id, 0.0) + c.valor_brl
    videos = sorted(({"id": pid, "titulo": prods[pid].titulo or prods[pid].tema, "canal_id": canal_de.get(pid),
                      "custo_brl": round(v, 4), "status": prods[pid].status} for pid, v in por_video.items()
                     if pid in prods), key=lambda x: -x["id"])
    return {"total_brl": round(sum(por_canal.values()), 4), "por_canal": por_canal, "por_tarefa": por_tarefa,
            "videos": videos}


# ---------- Resumo ----------

def _mes(mes: str | None) -> tuple[date, date]:
    if mes:
        ano, m = map(int, mes.split("-"))
    else:
        ano, m = date.today().year, date.today().month
    inicio = date(ano, m, 1)
    fim = (date(ano + (m == 12), m % 12 + 1, 1) - timedelta(days=1))
    return inicio, fim


def _variacao(atual: float, anterior: float) -> float | None:
    if anterior <= 0:
        return None
    return round((atual - anterior) / anterior * 100, 1)


def resumo(mes: str | None = None) -> dict:
    """Topo: receita do mês de todos os canais. Abaixo: um bloco por canal com 30 dias."""
    inicio, fim = _mes(mes)
    hoje = date.today()
    ult30 = hoje - timedelta(days=31)  # ontem e os 29 dias antes (o dia de hoje ainda não fechou)
    ant30 = hoje - timedelta(days=61)
    with sessao() as s:
        canais = list(s.exec(select(Canal).where(Canal.youtube_id != None).order_by(Canal.nome)))  # noqa: E711
        metricas = list(s.exec(select(MetricaDia).where(MetricaDia.dia >= min(ant30, inicio))))
        manuais = list(s.exec(select(ReceitaManual).where(ReceitaManual.dia >= inicio, ReceitaManual.dia <= fim)))
    cst = custos(inicio, fim)
    blocos = []
    tot = {"adsense": 0.0, "vendas": 0.0, "parcerias": 0.0, "custo": 0.0, "views_30": 0, "views_ant": 0}
    serie_total: dict = {}
    for c in canais:
        ms = [m for m in metricas if m.canal_id == c.id]
        mes_ms = [m for m in ms if inicio <= m.dia <= fim]
        adsense = sum(m.receita_brl or 0 for m in mes_ms)
        vendas = sum(r.valor_brl for r in manuais if r.canal_id == c.id and r.tipo == "venda")
        parcerias = sum(r.valor_brl for r in manuais if r.canal_id == c.id and r.tipo == "parceria")
        custo = cst["por_canal"].get(c.id, 0.0)
        v30 = sum(m.views for m in ms if m.dia > ult30)
        vant = sum(m.views for m in ms if ant30 < m.dia <= ult30)
        serie = [(m.dia.isoformat(), m.views) for m in sorted(ms, key=lambda m: m.dia) if m.dia > ult30]
        for d, v in serie:
            serie_total[d] = serie_total.get(d, 0) + v
        ganhos = sum(m.inscritos_ganhos - m.inscritos_perdidos for m in ms if m.dia > ult30)
        receita = adsense + vendas + parcerias
        blocos.append({
            "id": c.id, "nome": c.nome, "thumbnail": c.thumbnail, "inscritos": c.inscritos, "ativo": c.ativo,
            "monetizado": c.monetizado, "views_30": v30, "variacao_views": _variacao(v30, vant),
            "inscritos_30": ganhos, "crescimento_inscritos": round(ganhos / max(1, c.inscritos - ganhos) * 100, 1)
            if c.inscritos else None,
            "minutos_30": round(sum(m.minutos for m in ms if m.dia > ult30)),
            "adsense_brl": round(adsense, 2), "vendas_brl": round(vendas, 2), "parcerias_brl": round(parcerias, 2),
            "receita_brl": round(receita, 2), "custo_brl": round(custo, 4), "lucro_brl": round(receita - custo, 2),
            "serie": serie, "atualizado": max((m.atualizado_em for m in ms), default=None),
        })
        tot["adsense"] += adsense
        tot["vendas"] += vendas
        tot["parcerias"] += parcerias
        tot["views_30"] += v30
        tot["views_ant"] += vant
    tot["custo"] = cst["total_brl"]
    receita = tot["adsense"] + tot["vendas"] + tot["parcerias"]
    return {
        "mes": inicio.strftime("%Y-%m"), "inicio": inicio.isoformat(), "fim": fim.isoformat(),
        "receita_brl": round(receita, 2), "adsense_brl": round(tot["adsense"], 2),
        "vendas_brl": round(tot["vendas"], 2), "parcerias_brl": round(tot["parcerias"], 2),
        "custo_ia_brl": round(tot["custo"], 4), "lucro_brl": round(receita - tot["custo"], 2),
        "views_30": tot["views_30"], "variacao_views": _variacao(tot["views_30"], tot["views_ant"]),
        "canais": blocos, "serie_total": sorted(serie_total.items()),
        "custo_por_video": cst["videos"], "custo_por_tarefa": {k: round(v, 4) for k, v in cst["por_tarefa"].items()},
        "sem_canal_brl": round(cst["por_canal"].get(None, 0.0), 4),
    }
