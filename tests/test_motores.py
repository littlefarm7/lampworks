"""Motores de produção da 2.0: arte 2D, 3D no Blender, direção, áudio, checagem visual e inspetor."""
import json
from pathlib import Path

import pytest
from PIL import Image

from lampworks import midia, moldes, producao
from lampworks.producao import audio, checagem, diretor, motor2d, motor3d, relatorio, roteiro
from tests import arte_teste


def arte(**k) -> roteiro.Arte:
    return roteiro.Arte.model_validate(arte_teste.arte(0, 320, 180) | k)


def test_motor2d_renderiza_animacao_e_quadro_chave(tmp_path):
    r = motor2d.renderizar(arte(), 160, 90, 1.0, tmp_path / "c.mp4")
    info = midia.sondar(r.arquivo)
    assert (info["largura"], info["altura"]) == (160, 90) and r.quadros == 30
    assert r.quadro_chave.exists() and r.camadas[0]["entrada"] == "surgir"


def test_motor2d_respeita_a_entrada_atrasada():
    fundo = roteiro.Camada(svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 18">'
                               '<rect width="32" height="18" fill="#ffffff"/></svg>', profundidade=0)
    bola = roteiro.Camada(svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 18">'
                              '<circle cx="16" cy="9" r="6" fill="#ff0000"/></svg>', profundidade=1,
                          entrada="surgir", atraso_s=1.0)
    prontas = motor2d.preparar([fundo, bola], 160, 90)
    antes = motor2d.compor_quadro(prontas, 0.5, 3, "fixa", 160, 90).getpixel((80, 45))
    depois = motor2d.compor_quadro(prontas, 2.5, 3, "fixa", 160, 90).getpixel((80, 45))
    assert antes == (255, 255, 255) and depois[0] > 200 and depois[1] < 60


def test_svg_quebrado_e_recusado_no_plano():
    with pytest.raises(Exception):
        roteiro.Camada(svg="isso não é svg nenhum")
    m = moldes.padrao("Canal")
    cena = roteiro.CenaRoteiro(narracao="Oi.", visual="v", busca_banco="b", texto_tela="", duracao_s=3,
                               arte=roteiro.Arte(camadas=[roteiro.Camada(svg="<svg><rect width=</svg>")]))
    plano = diretor.planejar(m, roteiro.Roteiro(titulo="t", texto_thumb="t", cenas=[cena]), False)
    assert not plano["valido"] and "camada 1" in plano["problemas"][0]


def test_plano_recusa_cena_generica_e_3d_sem_blender(monkeypatch):
    m = moldes.padrao("Canal")
    sem_arte = roteiro.CenaRoteiro(narracao="Oi.", visual="v", busca_banco="b", texto_tela="", duracao_s=3)
    so_3d = roteiro.CenaRoteiro(narracao="Oi.", visual="v", busca_banco="b", texto_tela="", duracao_s=3,
                                arte=roteiro.Arte(tecnica="3d", cena_3d=roteiro.Cena3D(
                                    objetos=[roteiro.Objeto3D(tipo="cubo")])))
    monkeypatch.setattr(motor3d, "blender", lambda: None)
    plano = diretor.planejar(m, roteiro.Roteiro(titulo="t", texto_thumb="t", cenas=[sem_arte, so_3d]), False)
    assert len(plano["problemas"]) == 2 and "genérico" in plano["problemas"][0] and "Blender" in plano["problemas"][1]
    assert diretor.planejar(m, roteiro.Roteiro(titulo="t", texto_thumb="t", cenas=[sem_arte]), True)["valido"]


def test_arte_3d_exige_cena_e_2d_exige_camada():
    with pytest.raises(Exception):
        roteiro.Arte(tecnica="3d")
    with pytest.raises(Exception):
        roteiro.Arte(tecnica="ilustracao")


@pytest.mark.skipif(not motor3d.disponivel()["disponivel"], reason="Blender não instalado")
def test_motor3d_renderiza_no_blender(tmp_path, monkeypatch):
    monkeypatch.setenv("LAMPWORKS_3D_AMOSTRAS", "4")
    monkeypatch.setenv("LAMPWORKS_3D_FPS", "8")
    c = roteiro.Cena3D(objetos=[roteiro.Objeto3D(tipo="engrenagem", dentes=10, girar_eixo="z", girar_voltas=0.25)])
    r = motor3d.renderizar(c, 128, 72, 0.5, tmp_path / "3d")
    assert len(r.quadros) == 4 and Image.open(r.quadros[0]).size == (112, 64)
    assert json.loads((tmp_path / "3d" / "render_3d.json").read_text())["quadros"] == 4


def test_audio_original():
    for nome in audio.EFEITOS:
        assert audio.efeito(nome).stat().st_size > 1000
    arq, desc = audio.trilha_original("história épica", 6)
    assert arq.exists() and "épica" in desc and midia.sondar_audio(arq) >= 6
    assert audio.clima_de("suspense") == "tenso" and audio.clima_de("") == "animado"


def test_checagem_visual_reprova_generica_e_vazia(tmp_path):
    lisa = tmp_path / "lisa.jpg"
    Image.new("RGB", (64, 36), (20, 20, 20)).save(lisa)
    boa = tmp_path / "boa.jpg"
    img = Image.new("RGB", (64, 36), (240, 240, 240))
    img.paste((10, 10, 10), (10, 5, 40, 30))
    img.save(boa)
    itens, cenas = checagem.checar_cenas([{"indice": 0, "fonte": "codigo", "quadro": str(boa)},
                                          {"indice": 1, "fonte": "arte_2d", "quadro": str(lisa)},
                                          {"indice": 2, "fonte": "arte_2d", "quadro": str(boa)}])
    assert not itens[0]["ok"] and "1" in itens[0]["detalhe"]
    assert not itens[1]["ok"] and "2" in itens[1]["detalhe"]
    assert [c["ok"] for c in cenas] == [False, False, True]


def test_relatorio_registra_etapa_e_erro(tmp_path):
    with relatorio.Etapa(tmp_path, "Voz", "edge") as et:
        et.detalhe = "3 s"
    with pytest.raises(ValueError):
        with relatorio.Etapa(tmp_path, "Render", "ffmpeg"):
            raise ValueError("quebrou")
    r = relatorio.ler(tmp_path)
    assert [e["status"] for e in r["etapas"]] == ["ok", "erro"] and r["erros"][0]["erro"] == "quebrou"


def test_producao_com_arte_inspetor_e_corrigir_cena(monkeypatch):
    monkeypatch.setenv("LAMPWORKS_VOZ_FORCADA", "teste")
    m = moldes.criar(moldes.padrao("Canal", formato="longo", duracao_alvo_s=15))
    cenas = [roteiro.CenaRoteiro(narracao=f"Frase {k} sobre máquinas.", visual="v", busca_banco="b", texto_tela="",
                                 duracao_s=3, arte=roteiro.Arte.model_validate(arte_teste.arte(k)))
             for k in range(3)]
    p = producao.criar(m.id, roteiro_pronto=roteiro.Roteiro(titulo="Máquinas", texto_thumb="UAU", cenas=cenas))
    p = producao.executar(p.id, qualidade="teste", usar_whisper=False)
    assert p.status == "pronto", p.erro
    insp = producao.inspecionar(p.id)
    assert insp["estado"] == "concluída" and {e["etapa"] for e in insp["etapas"]} >= {"Direção", "Visuais", "Checagem"}
    assert all(c["visual_fonte"] == "arte_2d" and c["qc"]["ok"] and c["render"]["motor"] == "motor 2D"
               for c in insp["cenas"])
    assert any(e["efeito"] == "whoosh" for e in insp["trilha"]["efeitos"]) and "sintetizada" in insp["trilha"]["musica"]
    pasta = Path(p.pasta)
    clipe1 = (pasta / "cenas" / "cena_00.mp4").stat().st_mtime
    producao.corrigir_cena(p.id, 2, {"arte": arte_teste.arte(5)})
    assert not (pasta / "cenas" / "cena_01.mp4").exists() and (pasta / "cenas" / "cena_00.mp4").exists()
    assert producao.obter(p.id).status == "na_fila"
    p = producao.executar(p.id, qualidade="teste", usar_whisper=False)
    assert p.status == "pronto" and (pasta / "cenas" / "cena_00.mp4").stat().st_mtime == clipe1
    assert producao.inspecionar(p.id)["correcoes"] == 1
    with pytest.raises(ValueError):
        producao.corrigir_cena(p.id, 9, {"arte": arte_teste.arte(1)})
