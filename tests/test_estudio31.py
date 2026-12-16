"""LampWorks 3.1: primitivas animadas, planos, perfis, aprendizado, pesquisa sem API, estúdio e revisão."""
import asyncio
import json
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from lampworks import estruturas, midia, moldes, pesquisa, producao
from lampworks.producao import audio, checagem, motor2d, primitivas, roteiro
from tests import arte_teste


@pytest.fixture(autouse=True)
def rapido(monkeypatch):
    monkeypatch.setenv("LAMPWORKS_VOZ_FORCADA", "teste")


def test_primitivas_mexem_quadro_a_quadro():
    for tipo, dados in [("personagem", {"acao": "andar", "andar_ate": 0.8, "x": 0.2}),
                        ("grafico_barras", {"itens": [{"rotulo": "a", "valor": 3}, {"rotulo": "b", "valor": 9}]}),
                        ("contador", {"ate": 1000}), ("texto_cinetico", {"texto": "o vapor mudou tudo"}),
                        ("mapa_rota", {"pontos": [[0.1, 0.5], [0.5, 0.3], [0.9, 0.6]]}),
                        ("linha_do_tempo", {"eventos": [["1712", "a"], ["1769", "b"], ["1829", "c"]]}),
                        ("particulas", {"tipo": "fumaca"}), ("hud", {"estilo": "radar"})]:
        m = primitivas.validar(tipo, dados)
        a = motor2d.rasterizar(primitivas.svg_quadro(tipo, m, 0.2, 4, 320, 180), 320, 180)
        b = motor2d.rasterizar(primitivas.svg_quadro(tipo, m, 2.5, 4, 320, 180), 320, 180)
        assert np.abs(np.asarray(a, dtype=float) - np.asarray(b, dtype=float)).mean() > 0.05, tipo
    with pytest.raises(Exception):
        primitivas.validar("personagem", {"acao": "voar"})
    with pytest.raises(Exception):
        roteiro.Camada(tipo="contador", dados={})  # falta "ate"


def test_planos_cortam_e_aproximam():
    fundo = roteiro.Camada(svg=arte_teste.svg(0, 320, 180), profundidade=0)
    arte = roteiro.Arte(camadas=[fundo], planos=[roteiro.Plano(enquadramento="geral"),
                                                 roteiro.Plano(enquadramento="close", foco=[0.3, 0.5])])
    prontas = motor2d.preparar(arte.camadas, 320, 180)
    geral = np.asarray(motor2d.compor_quadro(prontas, 0.5, 4, "fixa", 320, 180, None, arte.planos), dtype=float)
    close = np.asarray(motor2d.compor_quadro(prontas, 3.5, 4, "fixa", 320, 180, None, arte.planos), dtype=float)
    assert np.abs(geral - close).mean() > 5
    assert motor2d.plano_em(arte.planos, 3.5, 4)[2] == 1


def test_perfil_cinematico_24qps_com_look():
    m = moldes.criar(moldes.padrao("Cine", formato="longo", duracao_alvo_s=15,
                                   producao={"perfil": "cinematico", "look": "sepia", "barras_cinema": True,
                                             "marca_dagua": "Cine"}))
    cenas = [roteiro.CenaRoteiro(narracao=f"Frase {k} do filme.", visual="v", busca_banco="b", texto_tela="", duracao_s=3,
                                 arte=roteiro.Arte.model_validate(arte_teste.arte(k))) for k in range(2)]
    p = producao.criar(m.id, roteiro_pronto=roteiro.Roteiro(titulo="Cine", texto_thumb="CINE", cenas=cenas))
    p = producao.executar(p.id, qualidade="teste", usar_whisper=False)
    assert p.status == "pronto", p.erro
    info = midia.sondar(Path(p.pasta) / "video.mp4")
    assert info["fps"] == 24
    insp = producao.inspecionar(p.id)
    assert insp["perfil"] == "cinematico" and "colorchannelmixer" in insp["acabamento"] and "drawbox" in insp["acabamento"]
    nomes = {i["nome"] for i in insp["checagem"]["itens"]}
    assert {"Arquivo íntegro", "Sem clipping", "Cenas com movimento", "Ritmo da montagem"} <= nomes
    assert all(e.get("agente") for e in insp["etapas"])
    amostra = checagem.amostrar_quadros(Path(p.pasta) / "video.mp4", Path(p.pasta) / "amostras", 4)
    assert Path(amostra["folha_de_contato"]).exists() and len(amostra["quadros"]) == 4
    av = producao.avaliar(p.id, 7, True, ["cena 2 escura"], ["3.2s"])
    assert producao.inspecionar(p.id)["avaliacoes"][-1]["nota"] == av["nota"] == 7
    producao.revisar_cena(p.id, 2, "rejeitada", "mais luz")
    assert producao.pedidos_de_alteracao() == [{"video_id": p.id, "titulo": "Cine", "cena": 2, "nota": "mais luz",
                                                 "quando": producao.pedidos_de_alteracao()[0]["quando"]}]


def test_ambiencia_e_arco_de_tensao():
    assert audio.ambiencia("fabrica", 3).exists() and audio.camada_tensao("épico", 4).exists()
    expr = audio.envelope([(0, 0.1), (5, 1.0)])
    assert "if(lt(t,5.000)" in expr
    with pytest.raises(ValueError):
        audio.ambiencia("espaco", 2)


def test_moldes_versionados_e_combinados():
    a = moldes.criar(moldes.padrao("Conteúdo", nicho="história"))
    b = moldes.criar(moldes.padrao("Visual", estilo_edicao="neon", producao={"look": "frio"}))
    moldes.atualizar_campos(a.id, {"nicho": "engenharia"})
    vs = moldes.versoes(a.id)
    assert [v.versao for v in vs] == [2, 1] and "nicho" in vs[0].motivo
    moldes.restaurar_versao(a.id, 1)
    assert moldes.dados_de(moldes.obter(a.id)).nicho == "história" and moldes.versoes(a.id)[0].versao == 3
    c = moldes.dados_de(moldes.combinar(a.id, b.id))
    assert c.nicho == "história" and c.estilo_edicao == "neon" and c.producao.look == "frio"


def test_estrutura_narrativa():
    trechos = [{"ini": 0, "fim": 4, "texto": "Você sabia que o vapor mudou o mundo?"},
               {"ini": 4, "fim": 20, "texto": "As minas viviam alagadas e ninguém sabia o que fazer."},
               {"ini": 20, "fim": 30, "texto": "Mas um engenheiro teve uma ideia."},
               {"ini": 30, "fim": 50, "texto": "Na verdade, o segredo era separar o condensador."},
               {"ini": 50, "fim": 60, "texto": "Inscreva-se para mais histórias."}]
    bat = estruturas.sugerir_batidas(trechos, 60)
    nomes = [b["nome"] for b in bat]
    assert nomes[0] == "gancho" and "virada" in nomes and "revelação" in nomes and nomes[-1] == "fechamento"
    assert bat[0]["tecnica"] == "pergunta aberta"
    e = estruturas.salvar("Curiosidade histórica", bat, fontes=["teste"])
    regras = estruturas.como_regras(estruturas.obter(e.id), 120)
    assert "gancho (0–" in regras and "original" in regras
    with pytest.raises(ValueError):
        estruturas.salvar("ruim", [{"nome": "x", "inicio_pct": 10, "fim_pct": 100}])


def test_pesquisa_sem_api_do_youtube():
    """Teste H: sem chave da YouTube Data API, a pesquisa vem do agente e o LampWorks calcula os outliers."""
    videos = [{"titulo": f"Vídeo {i}", "url": f"https://www.youtube.com/watch?v=abcdefghij{i}", "canal": "Fatos",
               "views": v, "publicado": "2026-12-01"} for i, v in enumerate([1000, 1200, 900, 15000])]
    videos.append({"titulo": "Outro", "canal": "Pequeno", "views": 500})
    r = pesquisa.registrar("Curiosidades", videos, "busca web teste")
    assert r["novos"] == 5 and r["canais_sem_mediana"] == ["Pequeno"]
    assert pesquisa.registrar("curiosidades", videos[:1], "busca web teste")["atualizados"] == 1  # sem duplicar
    rel = pesquisa.relatorio_viral("curiosidades")
    assert rel["outliers"][0]["titulo"] == "Vídeo 3" and rel["outliers"][0]["multiplicador"] > 10
    assert rel["limitacoes"] and rel["fontes"] == ["busca web teste"]


def test_storyboard_previa(tmp_path):
    m = moldes.criar(moldes.padrao("Canal", formato="longo"))
    arte = roteiro.Arte.model_validate({**arte_teste.arte(0), "planos": [{"enquadramento": "geral"},
                                                                          {"enquadramento": "close"}]})
    rot = roteiro.Roteiro(titulo="t", texto_thumb="t", cenas=[
        roteiro.CenaRoteiro(narracao="a", visual="v", busca_banco="b", texto_tela="", duracao_s=4, arte=arte)])
    sb = producao.storyboard(m.id, rot, tmp_path)
    assert len(sb["quadros"]) == 2 and Path(sb["folha"]).exists()


def test_paginas_do_estudio():
    cliente = TestClient(__import__("lampworks.web.app", fromlist=["x"]).create_app())
    m = moldes.criar(moldes.padrao("Estúdio", duracao_alvo_s=15))
    p = producao.executar(producao.criar(m.id, demo=True).id, qualidade="teste", usar_whisper=False)
    assert p.status == "pronto", p.erro
    assert "Estúdio" in cliente.get("/estudio").text
    r = cliente.get(f"/producao/{p.id}/estudio")
    assert r.status_code == 200 and "Linha do tempo" in r.text and r.text.count('class="sb-cena') == 6
    assert cliente.get(f"/producao/{p.id}/cena/0.mp4").headers["content-type"] == "video/mp4"
    r = cliente.post(f"/producao/{p.id}/cena/3/revisar", data={"decisao": "rejeitada", "nota": "mais polvo"},
                     follow_redirects=True)
    assert "Cena 3 rejeitada" in r.text and "mais polvo" in r.text
    assert "Voltar para esta" not in cliente.get(f"/moldes/{m.id}/versoes").text
    pesquisa.registrar("gatos", [{"titulo": "x", "canal": "c", "views": 1}], "busca web")
    assert "Pesquisas do Hermes" in cliente.get("/ideias").text
    assert "Limites dos dados" in cliente.get("/ideias/pesquisa?nicho=gatos").text


def test_ferramentas_mcp_novas():
    from lampworks.mcp_servidor import criar_servidor

    nomes = {t.name for t in asyncio.run(criar_servidor().list_tools())}
    assert {"storyboard_previa", "amostrar_quadros", "avaliar_video", "revisar_cena", "pedidos_de_alteracao",
            "versoes_molde", "restaurar_versao_molde", "combinar_moldes", "estrutura_de_referencia",
            "salvar_estrutura", "listar_estruturas", "registrar_pesquisa", "relatorio_viral"} <= nomes
    srv = criar_servidor()
    r = asyncio.run(srv.call_tool("registrar_pesquisa", {"nicho": "x", "videos": [{"titulo": "t", "canal": "c",
                                                                                     "views": 3}], "fonte": "web"}))
    assert json.loads(r.content[0].text)["novos"] == 1


def test_batidas_continuas_e_video_sem_fala():
    from lampworks import estruturas

    assert estruturas.sugerir_batidas([{"ini": 0, "fim": 24, "texto": "Music"}], 24.8) == []
    assert estruturas.sugerir_batidas([{"ini": 0, "fim": 2, "texto": "You"}], 24.8) == []
    trechos = [{"ini": 0, "fim": 4.2, "texto": "No começo, as minas viviam inundadas."},
               {"ini": 4.2, "fim": 9.7, "texto": "Mas a máquina gastava muito carvão."},
               {"ini": 9.7, "fim": 30, "texto": "Watt separou o condensador."},
               {"ini": 30, "fim": 43, "texto": "E foi assim que tudo mudou."}]
    batidas = estruturas.sugerir_batidas(trechos, 43.8)
    assert batidas[0]["inicio_pct"] == 0 and batidas[-1]["fim_pct"] == 100
    for a, b in zip(batidas, batidas[1:]):
        assert a["fim_pct"] == b["inicio_pct"]
    assert all(b["fim_pct"] > b["inicio_pct"] for b in batidas)


def test_audio_para_whisper_sem_pyav(tmp_path):
    from lampworks import midia

    wav = tmp_path / "tom.wav"
    midia.ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=1", str(wav))
    amostras = midia.audio_16k(wav)
    assert amostras.dtype.name == "float32" and 15000 < len(amostras) < 17000


def test_camada_na_tela_nao_sofre_close():
    from lampworks.producao import motor2d, roteiro

    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 180">'
           '<rect x="10" y="10" width="60" height="20" fill="#ff0000"/></svg>')
    planos = [roteiro.Plano(enquadramento="close", foco=[0.8, 0.8])]
    for na_tela, esperado in ((True, True), (False, False)):
        cam = roteiro.Camada(svg=svg, nome="título", na_tela=na_tela)
        img = motor2d.compor_quadro(motor2d.preparar([cam], 320, 180), 0.5, 2.0, "fixa", 320, 180, None, planos)
        r, g, b = img.getpixel((40, 20))
        assert (r > 200 and g < 60) is esperado
