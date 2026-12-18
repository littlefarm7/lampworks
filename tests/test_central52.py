"""5.2: caçada em frase, anotações, molde em texto, Upload (Produção / Fila / Agendados), Painel e vendas."""
import asyncio
import json
from datetime import date, timedelta
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from lampworks import anotacoes, cacada, central, moldes, painel, vendas
from lampworks.config import salvar_chave
from lampworks.db import Canal, MetricaDia, Producao, sessao
from tests.youtube_falso import YouTubeFalso


@pytest.fixture
def yt(monkeypatch):
    salvar_chave("YOUTUBE_API_KEY", "AIza-teste-123456")
    return YouTubeFalso().instalar(monkeypatch)


def test_entende_o_pedido_em_frase():
    f = cacada.entender("caça 15 ideias do nicho saúde e cuidado de gatos em inglês com outlier alto")
    assert (f["nicho"], f["quantidade"], f["idioma"], f["outlier_min"]) == ("saúde e cuidado de gatos", 15, "en", 10.0)
    f = cacada.entender("dê 10 ideias do nicho de gatos em português Brasil de canais de até 5 mil inscritos")
    assert (f["nicho"], f["quantidade"], f["idioma"], f["max_inscritos"]) == ("gatos", 10, "pt", 5000)
    f = cacada.entender("8 shorts sobre receitas fit com outlier de 20x dos últimos 3 meses")
    assert (f["nicho"], f["formato"], f["outlier_min"], f["max_dias"]) == ("receitas fit", "shorts", 20.0, 90)
    f = cacada.entender("ideias de aquarismo em espanhol de canais com mais de 100k inscritos")
    assert (f["nicho"], f["idioma"], f["min_inscritos"]) == ("aquarismo", "es", 100000)
    with pytest.raises(ValueError):
        cacada.pedir("15 ideias", em_segundo_plano=False)


def test_cacada_com_etapas_e_filtros(yt):
    c = cacada.pedir("caça 5 ideias de fatos com outlier de 10x", em_segundo_plano=False)
    p = cacada.progresso(c)
    assert c.estado == "pronta" and p["etapa"] == 5 and p["porcentagem"] == 100
    vids = cacada.videos(c)
    assert [v["id"] for v in vids] == ["a_viral"] and vids[0]["multiplicador"] == 15.0
    # canal grande demais para "até 5 mil inscritos": nada passa, e a caçada diz isso
    c2 = cacada.pedir("5 ideias de fatos de canais de até 5 mil inscritos", em_segundo_plano=False)
    assert c2.estado == "pronta" and cacada.videos(c2) == [] and "o filtro" in c2.texto
    assert [x.id for x in cacada.listar()] == [c2.id, c.id]
    cacada.excluir(c2.id)
    assert [x.id for x in cacada.listar()] == [c.id]


def test_cacada_sem_youtube_vira_erro_na_barrinha():
    c = cacada.pedir("10 ideias de gatos", em_segundo_plano=False)
    assert c.estado == "erro" and "canal" in c.erro.lower()


def test_anotacoes_divisoes_e_arrastar():
    a1 = anotacoes.adicionar("O YouTube tá desmonetizando esses nichos")
    d = anotacoes.nova_divisao("Gamedev", "#b062ff")
    a2 = anotacoes.adicionar("meu jogo RPG tá mais assustador", d.id)
    a3 = anotacoes.adicionar("criei armaduras lendárias", d.id)
    g = anotacoes.tudo()
    assert g[1]["nome"] == "Gamedev" and g[1]["cor"] == "#B062FF"
    assert [n["numero"] for x in g for n in x["notas"]] == [1, 2, 3]
    anotacoes.mover(a3.id, d.id, 0)
    assert [n["id"] for n in anotacoes.tudo()[1]["notas"]] == [a3.id, a2.id]
    anotacoes.mover(a1.id, d.id, 1)
    assert [n["id"] for n in anotacoes.tudo()[1]["notas"]] == [a3.id, a1.id, a2.id]
    anotacoes.apagar_divisao(d.id)
    assert len(anotacoes.tudo()) == 1 and len(anotacoes.tudo()[0]["notas"]) == 3
    with pytest.raises(ValueError):
        anotacoes.adicionar("   ")


def test_molde_em_texto_e_anuncio_do_produto():
    from lampworks.producao import roteiro

    m = moldes.criar(moldes.padrao("Código Miau", nicho="Cuidados com gatos"))
    moldes.atualizar_campos(m.id, {"objetivo": "Vídeos longos para vender o ebook", "estilo_thumb": "texto grande",
                                   "produto": "Ebook 17 erros", "produto_preco": "R$ 27,90",
                                   "link_afiliado": "https://exemplo.com/ebook", "anuncio_produto_s": 180,
                                   "observacoes": "Última cena = gato fofo", "icone": "🐱", "cor": "#ffb020"})
    d = moldes.dados_de(moldes.obter(m.id))
    assert d.cor == "#FFB020" and d.anuncio_produto_s == 180
    inst = roteiro.instrucoes(d, "tema")
    assert inst["molde_em_texto"]["observacoes"] == "Última cena = gato fofo"
    assert "3:00" in inst["produto"]["quando"] and "capturar_pagina_produto" in inst["produto"]["como"]
    assert moldes._minutos("3:30") == 210 and moldes._minutos("2,5") == 150 and moldes._minutos("") == 0


def _producao_pronta(tmp: Path, molde_id: int) -> int:
    pasta = tmp / "video"
    pasta.mkdir(parents=True)
    (pasta / "metadados.json").write_text(json.dumps({"titulos": ["Por que seu gato te segue até o banheiro"],
                                                      "descricao": "Descrição.", "tags": ["gato", "banheiro"]}))
    (pasta / "checagem.json").write_text(json.dumps({"ok": True}))
    for n in (1, 2):
        (pasta / f"thumb_{n}.jpg").write_bytes(b"\xff\xd8\xff\xd9")
    with sessao() as s:
        p = Producao(molde_id=molde_id, status="pronto", pasta=str(pasta), duracao_s=538)
        s.add(p)
        s.commit()
        s.refresh(p)
        return p.id


def test_upload_producao_fila_e_agendados(yt, tmp_path):
    c = cacada.pedir("5 ideias de fatos com outlier de 10x", em_segundo_plano=False)
    m1 = moldes.criar(moldes.padrao("Miau"))
    moldes.criar(moldes.padrao("Aquário"))
    it = central.adicionar("a_viral")
    assert it.estado == "escolha_molde" and central.adicionar("a_viral").id == it.id  # sem repetir
    with pytest.raises(ValueError):
        central.produzir(it.id)
    central.escolher_molde(it.id, m1.id)
    r = central.produzir_tudo()
    assert r["enviados"] == [it.id]
    pend = central.pendentes()
    assert pend[0]["video_original"].endswith("a_viral") and pend[0]["ideia_id"]
    # o Hermes produziu: o item segue a produção até a fila de upload
    pid = _producao_pronta(tmp_path, m1.id)
    central.vincular(it.id, pid)
    central.sincronizar()
    assert central.producao_lista() == []
    fila = central.fila_upload()
    assert fila[0]["id"] == pid and fila[0]["duracao"] == "8:58" and fila[0]["thumbs"] == [1, 2]
    assert fila[0]["original"].endswith("a_viral")
    meta = central.editar_meta(pid, titulo="Novo título", tags="a, b, c", thumb=2)
    assert meta["titulos"][0] == "Novo título" and meta["tags"] == ["a", "b", "c"] and meta["thumb_escolhida"] == 2
    with pytest.raises(ValueError):
        central.editar_meta(pid, titulo="   ")
    # Upload: precisa de canal vinculado; com ele, vai para Agendados
    with sessao() as s:
        s.add(Canal(nome="Código Miau", youtube_id="UCmiau", molde_id=m1.id))
        s.commit()
    pub = central.enviar(pid, 1, None)
    assert pub.titulo == "Novo título" and central.fila_upload() == []
    assert central.agendados()[0]["titulo"] == "Novo título"
    assert c.estado == "pronta"


def test_tirar_da_fila_e_contador(tmp_path, monkeypatch):
    m = moldes.criar(moldes.padrao("Miau"))
    pid = _producao_pronta(tmp_path, m.id)
    assert len(central.fila_upload()) == 1
    central.tirar_da_fila(pid)
    assert central.fila_upload() == []
    assert central.contador() == {"usados": 0, "total": 6, "zera": "zera às 0h (Pacífico)"}
    monkeypatch.setenv("LAMPWORKS_UPLOADS_DIA", "3")
    assert central.contador()["total"] == 3


def test_vendas_csv_ligadas_ao_canal_e_painel():
    m = moldes.criar(moldes.padrao("Código Miau"))
    moldes.atualizar_campos(m.id, {"produto": "Ebook 17 erros"})
    with sessao() as s:
        s.add(Canal(nome="Código Miau", youtube_id="UCmiau", molde_id=m.id, inscritos=6360))
        s.commit()
    ontem = date.today() - timedelta(days=1)
    csv = ("ID da venda;Produto;Status;Valor líquido;Data de criação\n"
           f"v1;Ebook 17 Erros (oferta);paid;R$ 27,90;{ontem.strftime('%d/%m/%Y')} 10:00\n"
           f"v2;Ebook 17 Erros;refunded;R$ 27,90;{ontem.strftime('%d/%m/%Y')} 11:00\n"
           f"v3;Outro produto;paid;R$ 10,00;{ontem.strftime('%d/%m/%Y')} 12:00\n").encode()
    assert vendas.importar_csv(csv) == {"novas": 2, "repetidas": 0, "ignoradas": 1}
    assert vendas.importar_csv(csv)["repetidas"] == 2
    with sessao() as s:
        for i in range(56):
            s.add(MetricaDia(canal_id=1, dia=date.today() - timedelta(days=1 + i), views=100 if i < 28 else 50,
                             minutos=600, inscritos_ganhos=2, receita_brl=1.0))
        s.commit()
    r = painel.periodo("28")
    assert r["t28"] == {"total": 65.9, "adsense": 28.0, "vendas": 37.9}  # o topo soma também a venda sem canal
    c = r["cartoes"][0]
    assert c["views"] == 2800 and c["horas"] == 280.0 and c["inscritos_ganhos"] == 56 and c["variacao"] == 100.0
    assert c["vendas"]["total"] == {"n": 1, "brl": 27.9} and c["receita"] == 55.9
    assert r["vendas_sem_canal"]["n"] == 1
    assert painel.periodo("7", por_canal={1: "90"})["cartoes"][0]["views"] == 2800 + 28 * 50


def test_kiwify_pela_api(monkeypatch):
    for k, v in {"KIWIFY_CLIENT_ID": "cid", "KIWIFY_CLIENT_SECRET": "seg", "KIWIFY_ACCOUNT_ID": "acc"}.items():
        salvar_chave(k, v)
    vistos = []

    def api(req: httpx.Request) -> httpx.Response:
        vistos.append(req.url.path)
        if req.url.path.endswith("/oauth/token"):
            return httpx.Response(200, json={"access_token": "tok"})
        assert req.headers["authorization"] == "Bearer tok" and req.headers["x-kiwify-account-id"] == "acc"
        if req.url.params["start_date"] != (date.today() - timedelta(days=10)).isoformat():
            return httpx.Response(200, json={"data": [], "pagination": {"count": 0}})
        return httpx.Response(200, json={"pagination": {"count": 1}, "data": [
            {"id": "k1", "status": "paid", "product": {"name": "Ebook"}, "net_amount": 2341,
             "created_at": date.today().isoformat() + "T10:00:00Z"}]})

    with httpx.Client(transport=httpx.MockTransport(api)) as cli:
        r = vendas.importar_kiwify(10, cli)
    assert r == {"novas": 1, "repetidas": 0, "ignoradas": 0}
    assert vendas.no_periodo(date.today(), date.today())[0].valor_brl == 23.41


def test_paginas_52():
    m = moldes.criar(moldes.padrao("Código Miau"))
    cli = TestClient(__import__("lampworks.web.app", fromlist=["create_app"]).create_app())
    for url in ["/ideias", f"/moldes?m={m.id}", "/upload", "/upload?aba=fila", "/upload?aba=agendados", "/painel",
                "/painel?periodo=365", "/painel?mes=2026-01", "/ideias/simples", "/moldes/classico"]:
        r = cli.get(url)
        assert r.status_code == 200, url
    assert "Caçar" in cli.get("/ideias").text and "Anotações" in cli.get("/ideias").text
    assert "Produção" in cli.get("/upload").text and "Agendados" in cli.get("/upload").text
    r = cli.post(f"/moldes/{m.id}/livre", data={"observacoes": "sem humanos", "anuncio_produto": "3:00"},
                 headers={"HX-Request": "true"})
    assert "Salvo" in r.text and moldes.dados_de(moldes.obter(m.id)).anuncio_produto_s == 180
    r = cli.post("/anotacoes", data={"texto": "ideia boa"})
    assert "ideia boa" in r.text


def test_ferramentas_mcp_52():
    from lampworks.mcp_servidor import criar_servidor

    nomes = {t.name for t in asyncio.run(criar_servidor().list_tools())}
    for n in ("cacar_em_frase", "ver_cacada", "adicionar_a_fila", "fila_de_producao", "produzir_item",
              "salvar_molde_livre", "capturar_pagina_produto", "anotacoes_ideias", "importar_vendas", "painel_canais"):
        assert n in nomes, n
