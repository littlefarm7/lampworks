import json
import subprocess

import pytest

from lampworks import estilos, moldes, referencia
from lampworks.config import salvar_chave
from lampworks.db import CustoIA, sessao
from lampworks.provedores import texto


@pytest.fixture(scope="session")
def video_ref(tmp_path_factory):
    """6 s, vertical 270x480, 3 cenas (vermelho, verde, azul) com corte seco e áudio."""
    caminho = tmp_path_factory.mktemp("ref") / "Canal Exemplo.mp4"
    subprocess.run([
        "ffmpeg", "-hide_banner", "-y", "-loglevel", "error",
        "-f", "lavfi", "-i", "color=c=0xD02020:s=270x480:d=2:r=30",
        "-f", "lavfi", "-i", "color=c=0x20B040:s=270x480:d=2:r=30",
        "-f", "lavfi", "-i", "color=c=0x2040D0:s=270x480:d=2:r=30",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
        "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]",
        "-map", "[v]", "-map", "3:a", "-c:v", "mpeg4", "-q:v", "3", "-c:a", "aac", "-shortest",
        str(caminho)], check=True)
    return caminho


@pytest.fixture(autouse=True)
def sem_whisper(monkeypatch):
    monkeypatch.setattr(referencia, "transcrever",
                        lambda c: {"texto": "Você sabia que os polvos têm três corações? " * 3, "idioma": "pt"})


def test_analise_sem_ia(video_ref, tmp_path):
    r = referencia.analisar(video_ref, tmp_path / "q")
    m = r["metricas"]
    assert m["cenas"] == 3 and m["formato"] == "short"
    assert m["duracao_media_cena_s"] == pytest.approx(2.0, abs=0.2)
    assert m["cortes_por_minuto"] == pytest.approx(30, abs=3)
    assert m["volume_lufs"] is not None and m["palavras_por_minuto"] == 240
    assert len(r["quadros"]) == 3 and (tmp_path / "q" / "quadro_00.jpg").exists()
    assert any("estimada pelos números" in a for a in r["avisos"])
    molde = moldes.MoldeDados.model_validate(r["molde"])  # Molde válido
    assert molde.formato == "short" and molde.duracao_alvo_s == 10  # mínimo é 10 s
    assert molde.nome_canal == "Canal Exemplo" and molde.estilo_edicao == "dinamico"
    assert len(molde.paleta) >= 3
    estilo = estilos.EstiloPacote.model_validate(r["estilo"])
    assert estilo.duracao_cena[0] == pytest.approx(1.4, abs=0.15) and estilo.personalizado


@pytest.mark.usefixtures("modo_api")
def test_analise_com_ia(video_ref, tmp_path, monkeypatch):
    salvar_chave("ANTHROPIC_API_KEY", "sk-ant-teste-123456")
    pedidos = {}

    async def falso(sistema, pedido, formato, nivel="barato", esforco="low", imagens=None):
        pedidos.update(imagens=imagens, pedido=pedido)
        sug = formato(
            descricao={"tipo_imagem": "Fotos de animais", "movimento_camera": "Zoom lento",
                       "legendas": "Amarelas no centro", "cores": "Fortes", "transicoes": "Cortes secos",
                       "narracao": "Rápida e animada"},
            nome_canal_sugerido="Bichos Curiosos", nicho="curiosidades sobre animais",
            publico="jovens de 13 a 25 anos", tom_voz="animado", estilo_edicao="neon", blocos=4,
            final="loop", clima_musica="eletrônica leve", legenda_posicao="centro",
            legenda_caixa_alta=True, movimento="zoom_in", transicoes=["fade", "explosao"],
            thumb_elemento="rosto")
        return texto.RespostaIA(sug, "anthropic", "claude-haiku-5-5", 3000, 600, 0.003)

    monkeypatch.setattr(texto, "gerar_estruturado", falso)
    r = referencia.analisar(video_ref, tmp_path / "q")
    assert len(pedidos["imagens"]) == 3 and pedidos["imagens"][0][:2] == b"\xff\xd8"  # JPEG
    assert "polvos" in pedidos["pedido"] and "neon:" in pedidos["pedido"]
    assert r["descricao"]["tipo_imagem"] == "Fotos de animais"
    assert r["molde"]["nome_canal"] == "Bichos Curiosos" and r["molde"]["estilo_edicao"] == "neon"
    assert r["estilo"]["transicoes"] == ["fade"]  # "explosao" não existe e saiu
    assert r["estilo"]["movimento"]["tipo"] == "zoom_in"
    with sessao() as s:
        assert s.exec(__import__("sqlmodel").select(CustoIA)).one().tarefa == "visao:referencia"


def test_tarefa_e_salvar_com_estilo_aprendido(video_ref):
    aid = referencia.iniciar(video_ref, em_segundo_plano=False)
    a = referencia.obter(aid)
    assert a.status == "pronta", a.erro
    res = referencia.resultado(aid)
    dados = moldes.MoldeDados.model_validate(res["molde"])
    m = referencia.salvar_molde(aid, dados, usar_estilo_aprendido=True)
    salvo = moldes.dados_de(m)
    assert salvo.estilo_edicao.startswith("canal-exemplo-ref")
    assert estilos.obter(salvo.estilo_edicao).personalizado


def test_arquivo_que_nao_e_video(tmp_path):
    falso = tmp_path / "nao_e_video.mp4"
    falso.write_text("oi")
    aid = referencia.iniciar(falso, em_segundo_plano=False)
    assert referencia.obter(aid).status == "erro"
    with pytest.raises(ValueError):
        referencia.iniciar(tmp_path / "foto.png")


def test_cortes_pelo_ffmpeg_sem_opencv(video_ref):
    cenas = referencia.cenas_ffmpeg(video_ref, 6.0)
    assert len(cenas) == 3
    assert cenas[1][0] == pytest.approx(2.0, abs=0.1) and cenas[-1][1] == 6.0


def test_sondar_sem_ffprobe(video_ref, monkeypatch):
    from lampworks import midia
    monkeypatch.setattr(midia.shutil, "which", lambda nome: None if nome == "ffprobe" else "/usr/bin/" + nome)
    info = midia.sondar(video_ref)
    assert (info["largura"], info["altura"], info["tem_audio"]) == (270, 480, True)
    assert info["duracao_s"] == pytest.approx(6.0, abs=0.1)
