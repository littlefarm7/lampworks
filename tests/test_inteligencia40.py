"""4.0: decomposição, áudio, estudos, capacidades, conhecimento, tendências, skills, recursos e Lab."""
import json

import pytest

from lampworks import midia


def _video_teste(pasta, com_corte=True):
    """6 s: 3 s de vermelho parado, corte seco, 3 s de azul com quadrado andando; áudio com cliques a 120 BPM."""
    v = pasta / "ref.mp4"
    filtro = ("[1:v][3:v]overlay=x='t*80':y=60[b];[0:v][b]concat=n=2:v=1[v]" if com_corte else "[0:v]null[v]")
    midia.ffmpeg("-f", "lavfi", "-i", "color=c=red:s=320x180:d=3:r=24",
                 "-f", "lavfi", "-i", "color=c=blue:s=320x180:d=3:r=24",
                 "-f", "lavfi", "-i", "aevalsrc='0.7*sin(2*PI*880*t)*exp(-30*mod(t\\,0.5))':d=6",
                 "-f", "lavfi", "-i", "color=c=white:s=40x40:d=3:r=24",
                 "-filter_complex", filtro, "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-shortest", str(v))
    return v


def test_decomposicao_acha_o_corte_e_o_movimento(tmp_path):
    from lampworks import decomposicao

    r = decomposicao.decompor(_video_teste(tmp_path), tmp_path / "dec", max_quadros=6)
    cortes = [t for t in r["transicoes"] if t["tipo"] == "corte seco"]
    assert len(cortes) == 1 and abs(cortes[0]["t"] - 3.0) < 0.2
    assert r["resumo"]["planos"] == 2
    p1, p2 = r["planos"]
    assert p2["movimento"]["movimento_interno"] > p1["movimento"]["movimento_interno"]
    assert p1["paleta"][0].startswith("#F") or p1["paleta"][0].startswith("#E")  # vermelho domina
    assert r["quadros"] and (tmp_path / "dec" / "decomposicao.json").exists()


def test_audio_mede_bpm_e_sincronia(tmp_path):
    from lampworks import audio_analise

    a = audio_analise.analisar(_video_teste(tmp_path), tmp_path / "aud", cortes=[3.0])
    assert a["tem_audio"] and 110 <= a["bpm"] <= 130 and a["bpm_confianca"] >= 0.5
    assert a["sincronia"]["cortes"] == 1
    assert (tmp_path / "aud" / "espectrograma.png").exists()


def test_estudo_completo_e_progresso_real(tmp_path, monkeypatch):
    from lampworks import estudos

    monkeypatch.setattr(estudos, "_transcrever", lambda arq: (None, None))
    eid = estudos.iniciar(_video_teste(tmp_path), "teste", em_segundo_plano=False)
    d = estudos.detalhes(eid)
    assert d["status"] == "pronto" and len(d["timeline_medida"]) == 2
    feito = {p["chave"]: p["feito"] for p in d["progresso"]}
    assert feito["decomposicao"] and feito["audiovisual"] and not feito["engenharia"] and not feito["skill"]
    estudos.registrar_timeline(eid, [{"inicio_s": 0, "fim_s": 3, "elemento": "fundo vermelho", "tecnica": "cor chapada",
                                      "evidencia": "q_000"}])
    estudos.registrar_metodologia(eid, {"resumo": "duas cores com corte seco", "tecnicas": [
        {"nome": "quadrado andando", "como_executar": "camada svg com movimento atravessar", "capacidade": "camadas_svg",
         "disponivel": True}]})
    feito = {p["chave"]: p["feito"] for p in estudos.detalhes(eid)["progresso"]}
    assert feito["engenharia"]
    perfil = estudos.perfil(eid)
    assert perfil["duracao_media_plano_s"] == pytest.approx(3.0, abs=0.3)


PLUGIN = '''
from PIL import Image, ImageDraw
def quadro(t, duracao, largura, altura, params):
    img = Image.new("RGBA", (largura, altura), (0, 0, 0, 0))
    x = int(largura * (0.1 + 0.8 * t / max(duracao, 0.1)))
    ImageDraw.Draw(img).rectangle([x, altura // 3, x + largura // 8, altura // 2], fill=params.get("cor", "#00FF66"))
    return img
'''


def test_capacidade_so_roda_depois_de_aprovada_e_entra_na_cena(tmp_path):
    from lampworks import capacidades
    from lampworks.producao import diretor, motor2d, roteiro

    capacidades.propor({"slug": "barra_teste", "titulo": "Barra de teste", "categoria": "teste",
                        "descricao": "barra verde que anda", "codigo": PLUGIN, "parametros": {"cor": "#00FF66"}})
    with pytest.raises(PermissionError):
        capacidades.testar("barra_teste")
    capacidades.aprovar("barra_teste")
    t = capacidades.testar("barra_teste", largura=160, altura=90, duracao=1.0, fps=8)
    assert t["ok"] and t["anima"] and t["visivel"]
    with pytest.raises(ValueError):
        capacidades.validar("barra_nada", True, "x")
    capacidades.validar("barra_teste", True, "vi a barra andar", ["quadro_000.png"])
    assert capacidades.disponivel_para_producao("barra_teste") is None
    cam = roteiro.Camada(tipo="capacidade", dados={"capacidade": "barra_teste", "parametros": {"cor": "#00FF66"}})
    prontas = motor2d.preparar([cam], 160, 90)
    try:
        img = motor2d.compor_quadro(prontas, 0.5, 1.0, "fixa", 160, 90)
    finally:
        for p in prontas:
            p.fechar()
    assert any(g > 200 and r < 60 for r, g, b in img.get_flattened_data())
    # código mudou: precisa aprovar de novo e o diretor recusa a cena
    capacidades.propor({"slug": "barra_teste", "titulo": "Barra de teste", "categoria": "teste",
                        "descricao": "barra verde que anda", "codigo": PLUGIN + "\n# v2\n"})
    assert "aprovada" in capacidades.disponivel_para_producao("barra_teste")


def test_plugin_perigoso_e_recusado():
    from lampworks import capacidades

    with pytest.raises(ValueError, match="proibidos"):
        capacidades.propor({"slug": "rede_nao", "titulo": "Plugin ruim", "categoria": "teste",
                            "descricao": "tenta usar a rede", "codigo": "import socket\n" + PLUGIN})
    nativas = {c.slug for c in capacidades.listar() if c.tipo == "nativa"}
    assert {"personagem_2d", "cena_3d_blender", "ambiencias"} <= nativas


def test_conhecimento_fontes_versoes_e_busca():
    from lampworks import conhecimento

    a = conhecimento.registrar({"tipo": "tecnica", "titulo": "Ken Burns em ilustração", "conteudo": "zoom lento",
                                "fontes": [{"url": "https://exemplo.org/kb", "titulo": "ref"}], "nicho": "história"})
    assert a["natureza"] == "fato"
    b = conhecimento.registrar({"tipo": "tecnica", "titulo": "Ken Burns em ilustração", "conteudo": "zoom lento 1.15x"})
    assert b["id"] == a["id"] and b["versao"] == 2 and b["natureza"] == "fato"  # fonte antiga continua valendo
    c = conhecimento.registrar({"tipo": "fato", "titulo": "Um fato sem fonte", "conteudo": "x"})
    assert c["natureza"] == "hipotese"
    achados = conhecimento.buscar("ilustracao")  # sem acento também acha
    assert achados and achados[0]["titulo"] == "Ken Burns em ilustração"
    assert conhecimento.obter(a["id"])["historico"][0]["versao"] == 1
    assert conhecimento.metodologia_do_nicho("Terror psicológico")["base_geral"]["ritmo"]


def test_tendencias_precisam_de_evidencia():
    from lampworks import conhecimento

    t = conhecimento.registrar_tendencia("Terminal ASCII", "texto de terminal animado", "tecnologia",
                                         ["https://a.org/1"], "visto")
    rel = conhecimento.relatorio_tendencias()["tendencias"][0]
    assert rel["forca_da_evidencia"] == "fraca"
    with pytest.raises(ValueError):
        conhecimento.mudar_tendencia(t["id"], "validada")
    assert conhecimento.mudar_tendencia(t["id"], "validada", demo="/tmp/demo.mp4")["status"] == "validada"


def test_skill_aprendida_testada_com_capacidade():
    from lampworks import aprendizado, capacidades

    capacidades.propor({"slug": "barra_skill", "titulo": "Barra", "categoria": "teste", "descricao": "barra que anda",
                        "codigo": PLUGIN})
    capacidades.aprovar("barra_skill")
    r = aprendizado.criar_skill({"nome": "barra-animada", "objetivo": "mostrar uma barra animada no vídeo",
                                 "descricao": "Skill de teste que usa a capacidade barra_skill",
                                 "capacidades": ["barra_skill"],
                                 "instrucoes": "1. Use a camada capacidade barra_skill.\n2. Teste antes de usar.",
                                 "exemplos": [{"narracao": "Uma barra.", "visual": "barra", "duracao_s": 3, "busca_banco": "", "texto_tela": "",
                                               "arte": {"camadas": [{"tipo": "capacidade", "dados": {
                                                   "capacidade": "barra_skill", "parametros": {}}}]}}]})
    assert r["status"] == "rascunho"
    t = aprendizado.testar_skill("barra-animada")
    assert t["status"] == "testada", t
    assert aprendizado.listar_skills()[0]["status"] == "testada"
    from lampworks.producao import roteiro

    rot = roteiro.Roteiro.model_validate({"titulo": "t", "texto_thumb": "t", "cenas": [
        {"narracao": "Uma barra.", "visual": "barra", "busca_banco": "", "texto_tela": "", "duracao_s": 3,
         "arte": {"camadas": [{"tipo": "capacidade", "dados": {"capacidade": "barra_skill", "parametros": {}}}]}}]})
    assert aprendizado.registrar_usos(rot) == ["barra-animada"]
    assert aprendizado.listar_skills()[0]["usos"] == 1
    with pytest.raises(ValueError):
        aprendizado.criar_skill({"nome": "sem-cap", "objetivo": "objetivo qualquer", "descricao": "descrição longa",
                                 "capacidades": ["nao_existe"], "instrucoes": "x" * 50})


def test_licencas_e_propostas_de_molde():
    from lampworks import aprendizado, moldes

    assert aprendizado._classificar_licenca("CC BY-NC 4.0")[0] is None
    assert aprendizado._classificar_licenca("CC BY-SA 3.0")[0] == "CC BY-SA"
    r = aprendizado.adquirir_recurso({"nome": "xis", "url": "https://exemplo.org/a.png", "pagina": "https://exemplo.org/a",
                                      "licenca": "CC BY-NC"})
    assert r["status"] == "recusado"
    m = moldes.criar(moldes.padrao("Canal", "pt"))
    p = aprendizado.propor_molde(m.id, {"nicho": "terror"}, "tendência forte", ["https://a.org"])
    assert moldes.dados_de(moldes.obter(m.id)).nicho != "terror"  # nada muda sem aprovação
    aprendizado.decidir_proposta(p["id"], True)
    assert moldes.dados_de(moldes.obter(m.id)).nicho == "terror"


def test_notas_de_perfil_e_lab_web(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from lampworks import estudos, qualidade
    from lampworks.web.app import create_app

    ref = {"duracao_media_plano_s": 3, "transicoes_pct": {"corte seco": 100}, "camera_pct": {"parada": 100},
           "paleta": ["#FF0000"], "luz": 0.5, "volume_medio_db": -20}
    igual = qualidade.notas_de_perfil(ref, ref)
    assert igual["ritmo_de_edicao"] == 100 and igual["paleta"] == 100
    outro = qualidade.notas_de_perfil(ref, {**ref, "duracao_media_plano_s": 6, "paleta": ["#0000FF"]})
    assert outro["ritmo_de_edicao"] == 50 and outro["paleta"] < 50
    monkeypatch.setattr(estudos, "_transcrever", lambda arq: (None, None))
    eid = estudos.iniciar(_video_teste(tmp_path), "web", em_segundo_plano=False)
    c = TestClient(create_app())
    r = c.get("/lab")
    assert r.status_code == 200 and "Viral Learning Lab" in r.text and "personagem_2d" in r.text
    r = c.get(f"/lab/estudo/{eid}")
    assert r.status_code == 200 and "Progresso real" in r.text and "Decomposição temporal" in r.text
    assert c.get(f"/lab/estudo/{eid}/arquivo/espectrograma.png").status_code == 200
    assert c.get(f"/lab/estudo/{eid}/arquivo/../../lampworks.db").status_code != 200
    assert c.get(f"/lab/estudo/{eid}/arquivo/%2e%2e/%2e%2e/lampworks.db").status_code != 200


def test_ferramentas_mcp_40():
    import asyncio

    from lampworks.mcp_servidor import criar_servidor

    nomes = {t.name for t in asyncio.run(criar_servidor().list_tools())}
    for n in ("estudar_referencia", "registrar_timeline", "registrar_metodologia", "propor_capacidade",
              "aprovar_capacidade", "testar_capacidade", "validar_capacidade", "criar_skill", "testar_skill",
              "adquirir_recurso", "instalar_ferramenta", "registrar_conhecimento", "buscar_conhecimento",
              "registrar_tendencia", "relatorio_tendencias", "comparar_com_referencia", "avaliar_por_dimensao",
              "metodologia_do_nicho", "propor_mudanca_molde"):
        assert n in nomes, n


def test_aprovar_capacidade_pelo_mcp_pede_confirmacao():
    import asyncio

    from lampworks import capacidades
    from lampworks.mcp_servidor import criar_servidor

    capacidades.propor({"slug": "barra_mcp", "titulo": "Barra", "categoria": "teste", "descricao": "barra que anda",
                        "codigo": PLUGIN})
    srv = criar_servidor()
    r = asyncio.run(srv.call_tool("aprovar_capacidade", {"slug": "barra_mcp"}))
    dado = json.loads(r[0].text if isinstance(r, list) else r.content[0].text) if not isinstance(r, tuple) else \
        json.loads(r[0][0].text)
    assert dado["precisa_confirmar"] and "def quadro" in dado["codigo"]
    assert not capacidades.para_dict(capacidades.obter("barra_mcp"))["aprovada_pela_pessoa"]


TEXTO_DIGITADO = '''
from PIL import Image, ImageDraw
def quadro(t, duracao, largura, altura, params):
    img = Image.new("RGBA", (largura, altura), (4, 16, 6, 255))
    ImageDraw.Draw(img).text((10, 10), "digitando"[: int(t * 8) + 1], fill=(51, 255, 102, 255))
    return img
'''


def test_texto_digitado_em_fundo_liso_conta_como_animacao():
    from lampworks import capacidades

    capacidades.propor({"slug": "texto_digitado", "titulo": "Texto digitado", "categoria": "teste",
                        "descricao": "texto pequeno digitado sobre fundo liso", "codigo": TEXTO_DIGITADO})
    capacidades.aprovar("texto_digitado")
    t = capacidades.testar("texto_digitado", largura=320, altura=180, duracao=1.0, fps=8)
    assert t["anima"] and t["ok"], t
