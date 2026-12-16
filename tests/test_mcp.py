import asyncio
import json
import os
import sys
import time

import pytest

from lampworks import moldes
from lampworks.mcp_servidor import criar_servidor
from tests import arte_teste


def chamar(nome, **args):
    srv = criar_servidor()
    r = asyncio.run(srv.call_tool(nome, args))
    assert not r.is_error, r.content
    return json.loads(r.content[0].text) if r.content else None


def test_ferramentas_em_portugues():
    tools = asyncio.run(criar_servidor().list_tools())
    nomes = {t.name for t in tools}
    for n in ["cacar_ideias", "instrucoes_angulos", "salvar_angulos", "ver_angulos", "criar_molde",
              "instrucoes_roteiro", "produzir_com_roteiro", "video_demonstracao", "ver_video", "agendar_video",
              "listar_publicacoes", "painel", "status_do_app"]:
        assert n in nomes
    assert not nomes & {"gerar_angulos", "produzir_videos", "estimar_custo", "configurar_piloto",
                        "rodar_piloto_agora", "listar_pilotos"}  # nada de IA paga nem piloto
    agendar = next(t for t in tools if t.name == "agendar_video")
    assert "AÇÃO PÚBLICA" in agendar.description and agendar.annotations.destructive_hint
    assert next(t for t in tools if t.name == "painel").annotations.read_only_hint


def test_erros_viram_mensagem():
    assert "Vídeo não encontrado" in chamar("ver_video", video_id=999)["erro"]
    assert "estilo" in chamar("criar_molde", nome_canal="X", estilo_edicao="nada")["erro"]
    assert "Vincule um canal" in chamar("cacar_ideias", nicho="gatos")["erro"]


def test_painel_e_receita_pelo_mcp():
    from lampworks.db import Canal, sessao
    with sessao() as s:
        c = Canal(nome="Fatos", youtube_id="UC1")
        s.add(c)
        s.commit()
        s.refresh(c)
    r = chamar("registrar_receita", canal_id=c.id, tipo="parceria", valor_brl=300.0, descricao="marca")
    assert r["valor_brl"] == 300.0
    p = chamar("painel")
    assert p["parcerias_brl"] == 300.0 and p["canais"][0]["nome"] == "Fatos"


# ---------- Ponta a ponta: um agente produz e agenda só pelo MCP ----------

def test_agente_produz_e_agenda_so_pelo_mcp(tmp_path):
    from mcp import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client

    dados = os.environ["LAMPWORKS_DADOS"]
    env = {**os.environ, "LAMPWORKS_DADOS": dados, "LAMPWORKS_VOZ_FORCADA": "teste",
           "LAMPWORKS_QUALIDADE": "teste", "LAMPWORKS_COTA_UPLOADS": "0"}
    env.pop("LAMPWORKS_SEM_FILA", None)  # o servidor MCP produz em segundo plano
    params = StdioServerParameters(command=sys.executable, args=["-m", "lampworks.mcp_servidor"], env=env)

    async def roteiro_do_agente():
        async with stdio_client(params) as (leitura, escrita):
            async with ClientSession(leitura, escrita) as sessao:
                await sessao.initialize()

                async def usar(nome, **args):
                    r = await sessao.call_tool(nome, args)
                    assert not r.is_error, r.content
                    return json.loads(r.content[0].text)

                m = await usar("criar_molde", nome_canal="Fatos Incríveis", nicho="curiosidades", duracao_alvo_s=20)
                status = await usar("status_do_app")
                assert "não usa IA paga" in status["quem_escreve"]
                inst = await usar("instrucoes_roteiro", molde_id=m["id"], tema="Polvos têm três corações")
                assert "cenas" in json.dumps(inst["formato_roteiro"])
                # o agente (Hermes) escreve o roteiro e os metadados
                roteiro = {"titulo": "Polvos têm três corações", "texto_thumb": "3 CORAÇÕES",
                           "cenas": [{"narracao": f"Fato número {k} sobre o polvo.", "visual": "polvo",
                                      "busca_banco": "octopus", "texto_tela": f"Fato {k}", "duracao_s": 3,
                                      "arte": arte_teste.arte(k, 1080, 1920)}
                                     for k in range(3)]}
                metadados = {"titulos": ["Polvos têm três corações", "B", "C"], "descricao": "Escrito pelo Hermes.",
                             "tags": ["polvo"], "hashtags": ["#curiosidades"], "texto_thumb": "3 CORAÇÕES"}
                ruim = await usar("produzir_com_roteiro", molde_id=m["id"], roteiro={"titulo": "x"})
                assert "Formato inválido" in ruim["erro"]
                v = (await usar("produzir_com_roteiro", molde_id=m["id"], roteiro=roteiro, metadados=metadados))["video"]
                fim = time.time() + 180
                while time.time() < fim:
                    estado = await usar("ver_video", video_id=v["id"])
                    if estado["status"] in ("pronto", "erro"):
                        break
                    await asyncio.sleep(1)
                assert estado["status"] == "pronto", estado
                assert estado["checagem"]["ok"] and estado["arquivo_video"].endswith("video.mp4")
                assert estado["custo_brl"] == 0 and "Escrito pelo Hermes" in estado["metadados"]["descricao"]

                # canal conectado (o login do Google é feito pela pessoa no app)
                from lampworks.db import Canal, sessao as sessao_db
                with sessao_db() as s:
                    s.add(Canal(nome="Fatos Incríveis", youtube_id="UCx", molde_id=m["id"], idioma="pt"))
                    s.commit()
                pedido = await usar("agendar_video", video_id=v["id"], quando="2031-01-10 18:00")
                assert pedido["precisa_confirmar"] and pedido["canal"] == "Fatos Incríveis"
                pub = await usar("agendar_video", video_id=v["id"], quando="2031-01-10 18:00", confirmado=True)
                assert pub["status"] in ("na_fila", "enviando") and pub["agendado_para_utc"].startswith("2031-01-10T21:00")
                fila = await usar("listar_publicacoes")
                assert fila["publicacoes"][0]["titulo"] == "Polvos têm três corações"

    asyncio.run(roteiro_do_agente())


def test_ferramentas_do_agente():
    m = chamar("criar_molde", nome_canal="Canal", nicho="curiosidades")
    assert chamar("ver_angulos", video_id="x") == {"angulos": []}
    demo = chamar("video_demonstracao", molde_id=m["id"])
    assert demo["video"]["status"] == "na_fila"
    r = chamar("atualizar_molde", molde_id=m["id"], campos={"nicho": "espaço", "voz": {"velocidade": 1.1}})
    assert r["nicho"] == "espaço" and r["voz"]["velocidade"] == 1.1
    assert "estilo" in chamar("atualizar_molde", molde_id=m["id"], campos={"estilo_edicao": "x"})["erro"]
    i = chamar("instrucoes_roteiro", molde_id=m["id"], tema="Polvos")
    assert i["plano"]["cenas"] > 0 and "regras" in i
