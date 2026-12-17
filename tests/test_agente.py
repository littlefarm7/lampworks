"""O Hermes escreve, o LampWorks só executa (o app não tem IA paga)."""
import asyncio
import json
from pathlib import Path

import pytest
from PIL import Image
from pydantic import ValidationError

from lampworks import ideias, moldes, producao, referencia
from lampworks.config import salvar_chave
from lampworks.db import CustoIA, sessao
from lampworks.producao import roteiro
from tests import arte_teste
from tests.youtube_falso import YouTubeFalso


@pytest.fixture(autouse=True)
def rapido(monkeypatch):
    monkeypatch.setenv("LAMPWORKS_VOZ_FORCADA", "teste")
    monkeypatch.setenv("LAMPWORKS_QUALIDADE", "teste")


def roteiro_do_agente(imagem: str = "", thumb: str = "") -> roteiro.Roteiro:
    cenas = [roteiro.CenaRoteiro(narracao=f"Frase número {k} sobre os polvos.", visual="polvo", busca_banco="octopus",
                                 texto_tela=f"Parte {k}", duracao_s=3, imagem=imagem if k == 1 else "",
                                 arte=None if (imagem and k == 1) else roteiro.Arte.model_validate(arte_teste.arte(k)))
             for k in range(3)]
    return roteiro.Roteiro(titulo="Roteiro do Hermes", texto_thumb="POLVOS INCRÍVEIS", cenas=cenas, imagem_thumb=thumb)


def test_app_nao_tem_ia_paga():
    import importlib.util

    assert importlib.util.find_spec("lampworks.provedores.texto") is None
    assert importlib.util.find_spec("lampworks.piloto") is None
    assert not hasattr(roteiro, "gerar") and not hasattr(ideias, "gerar_angulos")


def test_sem_roteiro_do_agente_explica_o_que_fazer():
    m = moldes.criar(moldes.padrao("Canal", duracao_alvo_s=15))
    p = producao.criar(m.id, tema="Polvos")
    p = producao.executar(p.id, usar_whisper=False)
    assert p.status == "erro" and "Hermes" in p.erro


def test_molde_antigo_com_voz_paga_vira_edge():
    d = moldes.MoldeDados.model_validate({**moldes.padrao("C").model_dump(),
                                          "voz": {"provedor": "elevenlabs", "voz": "abc", "velocidade": 1.1}})
    assert d.voz.provedor == "edge" and d.voz.velocidade == 1.1


def test_instrucoes_para_o_agente():
    m = moldes.padrao("Canal", nicho="curiosidades", palavras_proibidas=["morte"])
    i = roteiro.instrucoes(m, "Polvos", "Você sabia?")
    assert "morte" in i["regras"] and i["plano"]["cenas"] > 0
    assert "cenas" in json.dumps(i["formato_roteiro"]) and "titulos" in json.dumps(i["formato_metadados"])


def test_produz_com_roteiro_e_metadados_do_agente(tmp_path):
    img = tmp_path / "cena.png"
    from PIL import ImageDraw
    foto = Image.new("RGB", (900, 1600), (200, 40, 160))
    ImageDraw.Draw(foto).ellipse((150, 400, 750, 1000), fill=(250, 220, 40))  # imagem com conteúdo
    foto.save(img)
    m = moldes.criar(moldes.padrao("Canal", duracao_alvo_s=15))
    meta = roteiro.Metadados(titulos=["T1 do Hermes", "T2", "T3"], descricao="Descrição do Hermes.",
                             tags=["polvo"], hashtags=["#curiosidades"], texto_thumb="POLVOS")
    p = producao.criar(m.id, roteiro_pronto=roteiro_do_agente(str(img), str(img)), metadados_prontos=meta)
    assert p.titulo == "Roteiro do Hermes"
    p = producao.executar(p.id, usar_whisper=False)
    assert p.status == "pronto", p.erro
    arq = producao.arquivos(p)
    assert arq["metadados"]["titulos"][0] == "T1 do Hermes" and "Descrição do Hermes" in arq["metadados"]["descricao"]
    assert arq["metadados"]["midia_sintetica"] is True  # imagem do agente pode ser de IA
    creditos = json.loads((Path(p.pasta) / "visuais" / "creditos.json").read_text())
    assert creditos["1"]["fonte"] == "agente" and creditos["0"]["fonte"] == "arte_2d"
    assert p.custo_brl == 0
    with sessao() as s:
        assert s.exec(__import__("sqlmodel").select(CustoIA)).all() == []


def test_sem_metadados_usa_o_basico():
    m = moldes.criar(moldes.padrao("Canal", nicho="curiosidades animais", duracao_alvo_s=15))
    p = producao.executar(producao.criar(m.id, roteiro_pronto=roteiro_do_agente()).id, usar_whisper=False)
    assert p.status == "pronto", p.erro
    meta = producao.arquivos(p)["metadados"]
    assert meta["titulos"] == ["Roteiro do Hermes"] and "#shorts" in meta["hashtags"]


def test_roteiro_ruim_e_recusado_na_entrada(tmp_path):
    m = moldes.criar(moldes.padrao("Canal", palavras_proibidas=["polvos"]))
    with pytest.raises(ValueError, match="polvos"):
        producao.criar(m.id, roteiro_pronto=roteiro_do_agente())
    m2 = moldes.criar(moldes.padrao("Outro"))
    with pytest.raises(ValueError, match="não abre"):
        producao.criar(m2.id, roteiro_pronto=roteiro_do_agente(str(tmp_path / "nao_existe.png")))
    assert producao.listar() == []


def test_angulos_escritos_pelo_agente(monkeypatch):
    salvar_chave("YOUTUBE_API_KEY", "AIza-teste-123456")
    YouTubeFalso().instalar(monkeypatch)
    asyncio.run(ideias.cacar("gatos"))
    inst = ideias.instrucoes_angulos("a_viral")
    assert inst["video"]["multiplicador"] == 15.0 and "ESTRUTURA DE EDIÇÃO" in inst["papel"] and "SEMPRE NOVO" in inst["papel"]
    novos = ideias.salvar_angulos("a_viral", [{"titulo": "Ideia do Hermes", "gancho": "G", "porque": "P"}])
    assert novos[0].titulo == "Ideia do Hermes"
    with pytest.raises(ValidationError):
        ideias.salvar_angulos("a_viral", [{"titulo": "sem gancho"}])
    with pytest.raises(ValueError):
        ideias.salvar_angulos("nao_existe", [{"titulo": "x", "gancho": "g", "porque": "p"}])


def test_atualizar_campos_do_molde():
    m = moldes.criar(moldes.padrao("Canal"))
    moldes.atualizar_campos(m.id, {"nicho": "espaço", "voz": {"velocidade": 1.2}, "estilo_edicao": "neon"})
    d = moldes.dados_de(moldes.obter(m.id))
    assert (d.nicho, d.voz.velocidade, d.estilo_edicao, d.voz.provedor) == ("espaço", 1.2, "neon", "edge")
    with pytest.raises(ValidationError):
        moldes.atualizar_campos(m.id, {"estilo_edicao": "nada"})


def test_analise_para_o_agente(tmp_path, monkeypatch):
    import subprocess
    monkeypatch.setattr(referencia, "transcrever", lambda c: {"texto": "", "idioma": None})
    video = tmp_path / "ref.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=red:s=180x320:d=1.5:r=30",
                    "-f", "lavfi", "-i", "color=c=blue:s=180x320:d=1.5:r=30", "-filter_complex",
                    "[0:v][1:v]concat=n=2:v=1:a=0[v]", "-map", "[v]", "-c:v", "mpeg4", str(video)], check=True)
    aid = referencia.iniciar(video, em_segundo_plano=False)
    r = referencia.para_agente(aid)
    assert r["status"] == "pronta" and len(r["quadros"]) == 2 and Path(r["quadros"][0]).exists()
    assert "neon" in r["estilos_disponiveis"] and r["molde_sugerido"]["formato"] == "short"
