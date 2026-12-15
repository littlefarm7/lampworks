from datetime import date, timedelta
from urllib.parse import parse_qs

import httpx
import pytest

from lampworks import google_oauth, painel
from lampworks.db import Canal, CustoIA, Producao, Publicacao, sessao


@pytest.fixture(autouse=True)
def token(monkeypatch):
    monkeypatch.setattr(google_oauth, "token_de_acesso", lambda yid: "tok")


def canal(monetizado=True, molde_id=None):
    with sessao() as s:
        c = Canal(nome="Fatos", youtube_id="UC1", monetizado=monetizado, inscritos=1000, molde_id=molde_id)
        s.add(c)
        s.commit()
        s.refresh(c)
        return c


def analytics_falso(com_receita_permitida=True, pedidos=None):
    def resposta(req):
        q = {k: v[0] for k, v in parse_qs(req.url.query.decode()).items()}
        if req.url.host == "youtubeanalytics.googleapis.com":
            (pedidos if pedidos is not None else []).append(q["metrics"])
            assert q["ids"] == "channel==MINE" and q["dimensions"] == "day" and q["currency"] == "BRL"
            receita = "estimatedRevenue" in q["metrics"]
            if receita and not com_receita_permitida:
                return httpx.Response(403, json={"error": "forbidden"})
            cab = ["day", "views", "estimatedMinutesWatched", "subscribersGained", "subscribersLost"]
            if receita:
                cab.append("estimatedRevenue")
            linhas = []
            for k in range(1, 61):
                d = (date.today() - timedelta(days=k)).isoformat()
                linha = [d, 1000 if k <= 30 else 500, 300.5, 12, 2]
                if receita:
                    linha.append(1.5)
                linhas.append(linha)
            return httpx.Response(200, json={"columnHeaders": [{"name": n} for n in cab], "rows": linhas})
        if req.url.path.endswith("/channels"):
            return httpx.Response(200, json={"items": [{"statistics": {"subscriberCount": "1500"}}]})
        return httpx.Response(404)
    return httpx.Client(transport=httpx.MockTransport(resposta))


def test_atualizar_e_resumo():
    c = canal()
    r = painel.atualizar_canal(c, analytics_falso())
    assert r["dias"] == 60 and not r["aviso"]
    painel.atualizar_canal(c, analytics_falso())  # de novo: não duplica dias
    res = painel.resumo()
    bloco = res["canais"][0]
    assert bloco["inscritos"] == 1500 and bloco["views_30"] == 30_000
    assert bloco["variacao_views"] == 100.0 and bloco["inscritos_30"] == 300
    assert len(bloco["serie"]) == 30
    hoje = date.today()
    dias_no_mes = min(hoje.day - 1, 60)
    assert res["adsense_brl"] == pytest.approx(1.5 * dias_no_mes)


def test_sem_permissao_de_receita_avisa():
    pedidos = []
    c = canal(monetizado=True)
    r = painel.atualizar_canal(c, analytics_falso(com_receita_permitida=False, pedidos=pedidos))
    assert "Reconecte" in r["aviso"] and r["dias"] == 60
    assert "estimatedRevenue" in pedidos[0] and "estimatedRevenue" not in pedidos[1]


def test_canal_nao_monetizado_nao_pede_receita():
    pedidos = []
    painel.atualizar_canal(canal(monetizado=False), analytics_falso(pedidos=pedidos))
    assert "estimatedRevenue" not in pedidos[0]


def test_receitas_manuais_custos_e_lucro():
    from lampworks import moldes
    m = moldes.criar(moldes.padrao("Fatos"))
    c = canal(molde_id=m.id)
    painel.registrar_receita(c.id, "venda", 100.0, "e-book")
    painel.registrar_receita(c.id, "parceria", 250.0, "marca X")
    with pytest.raises(painel.ErroPainel):
        painel.registrar_receita(c.id, "doacao", 10)
    with pytest.raises(painel.ErroPainel):
        painel.registrar_receita(c.id, "venda", 0)
    with sessao() as s:
        p1 = Producao(molde_id=m.id, titulo="Vídeo 1", status="pronto")
        p2 = Producao(molde_id=m.id, titulo="Vídeo 2", status="pronto")
        s.add(p1)
        s.add(p2)
        s.commit()
        s.refresh(p1)
        s.refresh(p2)
        s.add(Publicacao(producao_id=p1.id, canal_id=c.id))
        s.add(CustoIA(producao_id=p1.id, provedor="anthropic", tarefa="texto:roteiro", valor_brl=0.40))
        s.add(CustoIA(producao_id=p2.id, provedor="anthropic", tarefa="texto:roteiro", valor_brl=0.35))
        s.add(CustoIA(provedor="anthropic", tarefa="texto:angulos", valor_brl=0.01))
        s.commit()
    res = painel.resumo()
    bloco = res["canais"][0]
    assert bloco["vendas_brl"] == 100 and bloco["parcerias_brl"] == 250
    assert bloco["custo_brl"] == pytest.approx(0.75)  # p2 vai pelo Molde do canal
    assert bloco["lucro_brl"] == pytest.approx(349.25)
    assert res["custo_ia_brl"] == pytest.approx(0.76) and res["sem_canal_brl"] == pytest.approx(0.01)
    assert res["lucro_brl"] == pytest.approx(349.24)
    assert [v["titulo"] for v in res["custo_por_video"]] == ["Vídeo 2", "Vídeo 1"]
    assert res["custo_por_tarefa"]["texto"] == pytest.approx(0.76)


def test_atualizar_todos_junta_erros():
    canal()

    def ruim(req):
        return httpx.Response(500, text="erro do Google")

    r = painel.atualizar_todos(httpx.Client(transport=httpx.MockTransport(ruim)))
    assert r[0]["erro"] and "500" in r[0]["erro"]


def test_mes_escolhido():
    res = painel.resumo("2026-02")
    assert (res["inicio"], res["fim"]) == ("2026-02-01", "2026-02-28")
