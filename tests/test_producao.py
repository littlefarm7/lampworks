import asyncio
import json
import subprocess
from pathlib import Path

import httpx
import pytest
from sqlmodel import select

from lampworks import estilos, midia, moldes, producao
from lampworks.config import salvar_chave
from tests import arte_teste
from lampworks.db import CustoIA, Ideia, sessao
from lampworks.producao import checagem, fila, legendas, montagem, roteiro, visuais, voz


@pytest.fixture(autouse=True)
def voz_de_teste(monkeypatch):
    monkeypatch.setenv("LAMPWORKS_VOZ_FORCADA", "teste")
    monkeypatch.setenv("LAMPWORKS_QUALIDADE", "teste")


def novo_molde(**extra):
    return moldes.criar(moldes.padrao("Canal Teste", **{"duracao_alvo_s": 25, **extra}))


def rodar(p, **kw):
    return producao.executar(p.id, usar_whisper=False, **kw)


# ---------- Peças ----------

def test_linha_do_tempo():
    durs, inicios, total = montagem.linha_do_tempo([2.0, 3.0, 1.0], td=0.3)
    assert durs == [2.7, 3.7, 1.9]
    assert inicios == [0.0, 2.4, 5.8]
    assert total == pytest.approx(7.7)


def test_plano_de_roteiro():
    p = roteiro.plano(moldes.padrao("x", formato="longo", duracao_alvo_s=480, estilo_edicao="documentario"))
    assert 70 <= p["cenas"] <= 90 and p["palavras"] == 1248


def test_capitulos():
    cenas = [roteiro.CenaRoteiro(narracao="a", visual="", busca_banco="", texto_tela="", duracao_s=1,
                                 capitulo=c) for c in ["Intro", "", "Parte 1", "", "Parte 2"]]
    assert roteiro.capitulos(cenas, [0, 5, 12, 20, 65]) == "0:00 Intro\n0:12 Parte 1\n1:05 Parte 2"
    assert roteiro.capitulos(cenas, [0, 5, 8, 9, 15]) == ""  # menos de 3 capítulos com 10 s


def test_legendas_ass():
    estilo = estilos.obter("dinamico")
    cfg = legendas.config(estilo, moldes.padrao("x"), 1920, 1080)
    palavras = [voz.Palavra("você", 0.0, 0.3), voz.Palavra("sabia", 0.3, 0.7), voz.Palavra("disso?", 0.7, 1.1)]
    destino = Path(pytest.importorskip("tempfile").mkdtemp()) / "l.ass"
    info = legendas.gerar_ass([(1.0, palavras)], cfg, 1080, 1920, destino)
    texto_ass = destino.read_text()
    assert "PlayResX: 1080" in texto_ass and "Montserrat ExtraBold" in texto_ass
    assert "0:00:01.00" in texto_ass and "VOCÊ" in texto_ass  # caixa alta e deslocamento da cena
    assert "\\c&H0000D4FF" in texto_ass  # palavra falada em destaque
    assert info["cabe_na_tela"] and info["eventos"] == 3
    longa = [voz.Palavra("anticonstitucionalissimamente", 0, 1)]
    info2 = legendas.gerar_ass([(0, longa)], cfg, 1080, 1920, destino)
    assert "\\fs" in destino.read_text() and info2["cabe_na_tela"]


def test_tamanho_ass_compensa_metricas():
    assert legendas.tamanho_ass("Montserrat ExtraBold", 100) > 100


def test_alinhar_tempos():
    f = voz.Fala(Path("x"), 2.0, [voz.Palavra("Ola", 0.1, 0.5), voz.Palavra("mundo", 0.5, 1.0)])
    p, fonte = voz.alinhar("Olá mundo", f, usar_whisper=False)
    assert fonte == "provedor" and [x.texto for x in p] == ["Olá", "mundo"] and p[1].ini == 0.5
    p, fonte = voz.alinhar("uma frase diferente aqui", voz.Fala(Path("x"), 2.0), usar_whisper=False)
    assert fonte == "estimado" and len(p) == 4 and p[-1].fim <= 2.0


def test_voz_edge_com_tempos(monkeypatch, tmp_path):
    som = tmp_path / "som.mp3"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=d=1", str(som)], check=True)

    class Falso:
        def __init__(self, texto_, voz_, rate, boundary):
            assert boundary == "WordBoundary" and rate == "+10%" and voz_ == "pt-BR-AntonioNeural"

        async def stream(self):
            yield {"type": "WordBoundary", "offset": 1_000_000, "duration": 3_000_000, "text": "Olá"}
            yield {"type": "audio", "data": som.read_bytes()}

    import edge_tts
    monkeypatch.setattr(edge_tts, "Communicate", Falso)
    f = asyncio.run(voz.falar("Olá", "edge", "pt-BR-AntonioNeural", "pt", 1.1, tmp_path / "c.mp3"))
    assert f.provedor == "edge" and f.palavras[0].ini == pytest.approx(0.1) and f.duracao > 0.9


def test_voz_sem_internet_avisa(monkeypatch, tmp_path):
    import edge_tts

    class SemRede:
        def __init__(self, *a, **k):
            raise ConnectionError("sem internet")

    monkeypatch.setattr(edge_tts, "Communicate", SemRede)

    def sem_piper(*a, **k):
        raise ConnectionError("voz não baixou")

    monkeypatch.setattr(voz, "_piper", sem_piper)
    with pytest.raises(voz.ErroVoz) as e:
        asyncio.run(voz.falar("oi", "edge", "", "pt", 1.0, tmp_path / "c.mp3"))
    assert "edge" in str(e.value) and "piper" in str(e.value) and "internet" in str(e.value)


def test_voz_sem_internet_usa_o_piper(monkeypatch, tmp_path):
    import edge_tts

    def sem_rede(*a, **k):
        raise ConnectionError("sem internet")

    monkeypatch.setattr(edge_tts, "Communicate", sem_rede)
    monkeypatch.setattr(voz, "_piper", lambda texto, idioma, vel, destino: voz.Fala(destino, 1.0, [], "piper"))
    f = asyncio.run(voz.falar("oi", "edge", "", "pt", 1.0, tmp_path / "c.mp3"))
    assert f.provedor == "piper"


def test_visual_do_pexels_e_cache(tmp_path):
    from PIL import Image
    import io
    buf = io.BytesIO()
    Image.new("RGB", (400, 700), (200, 30, 30)).save(buf, "JPEG")
    salvar_chave("PEXELS_API_KEY", "pexels-teste-123")

    def resposta(req):
        if req.url.host == "api.pexels.com":
            assert req.url.params["orientation"] == "portrait"
            return httpx.Response(200, json={"photos": [
                {"id": 1, "photographer": "Ana", "src": {"large2x": "https://images.pexels.com/1.jpg"}},
                {"id": 2, "photographer": "Bia", "src": {"large2x": "https://images.pexels.com/2.jpg"}}]})
        return httpx.Response(200, content=buf.getvalue())

    cena = roteiro.roteiro_demo(moldes.padrao("x")).cenas[0]
    usados = set()

    async def pegar(k):
        async with httpx.AsyncClient(transport=httpx.MockTransport(resposta)) as c:
            return await visuais.obter(cena, estilos.obter("dinamico"), 540, 960, k, tmp_path / f"{k}.jpg", usados, c)

    a, b = asyncio.run(pegar(0)), asyncio.run(pegar(1))
    assert (a.fonte, a.credito) == ("pexels", "Foto de Ana no Pexels")
    assert b.credito == "Foto de Bia no Pexels"  # não repete a mesma foto


def test_visual_por_codigo_sem_chaves(tmp_path):
    cena = roteiro.roteiro_demo(moldes.padrao("x")).cenas[0]

    async def pegar():
        async with httpx.AsyncClient() as c:
            return await visuais.obter(cena, estilos.obter("keynote"), 540, 960, 0, tmp_path / "k.jpg", set(), c)

    v = asyncio.run(pegar())
    assert v.fonte == "codigo" and v.arquivo.exists()


def test_checagem_acha_silencio_e_tela_preta(tmp_path):
    ruim = tmp_path / "ruim.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "color=black:s=270x480:d=4",
                    "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "4", "-c:v", "mpeg4",
                    "-c:a", "aac", str(ruim)], check=True)
    r = checagem.checar(ruim, 4, "short", True)
    falhas = {i["nome"] for i in r["itens"] if not i["ok"]}
    assert not r["ok"] and {"Sem tela preta", "Sem silêncio longo"} <= falhas


# ---------- Vídeo completo ----------

def test_short_demo_completo():
    m = novo_molde(estilo_edicao="neon")
    p = rodar(producao.criar(m.id, demo=True))
    assert p.status == "pronto", p.erro
    info = midia.sondar(Path(p.pasta) / "video.mp4")
    assert (info["largura"], info["altura"]) == (270, 480) and info["tem_audio"]
    arq = producao.arquivos(p)
    assert arq["thumbs"] == ["thumb_1.jpg", "thumb_2.jpg"] and arq["checagem"]["ok"]
    assert len(arq["metadados"]["titulos"]) == 3 and "#shorts" in arq["metadados"]["hashtags"]
    assert p.custo_brl == 0 and p.titulo == "Polvos têm três corações"


def roteiro_longo() -> tuple:
    cenas = [roteiro.CenaRoteiro(
        narracao=" ".join(["palavra"] * 28) + f" cena {k}.", visual="v", busca_banco="ocean",
        texto_tela=f"Parte {k}", duracao_s=4, capitulo=f"Capítulo {k}",
        arte=roteiro.Arte.model_validate(arte_teste.arte(k))) for k in range(4)]
    rot = roteiro.Roteiro(titulo="Título do Hermes", texto_thumb="olha isso agora mesmo", cenas=cenas)
    meta = roteiro.Metadados(titulos=["A", "B", "C"], descricao="Descrição.", tags=["t"],
                             hashtags=["curiosidades"], texto_thumb="olha")
    return rot, meta


def test_longo_do_agente_com_capitulos_ideia_e_retomar():
    m = novo_molde(formato="longo", duracao_alvo_s=45, estilo_edicao="documentario",
                   produto="Meu curso", link_afiliado="https://exemplo.com")
    with sessao() as s:
        ideia = Ideia(titulo="Os oceanos", gancho="Você nunca viu isso")
        s.add(ideia)
        s.commit()
        s.refresh(ideia)
    rot, meta = roteiro_longo()
    p = producao.criar(m.id, ideia_id=ideia.id, roteiro_pronto=rot, metadados_prontos=meta)
    assert (Path(p.pasta) / "gancho.txt").read_text() == "Você nunca viu isso"
    p = rodar(p)
    assert p.status == "pronto", p.erro
    meta_final = producao.arquivos(p)["metadados"]
    assert "0:00 Capítulo 0" in meta_final["descricao"] and "https://exemplo.com" in meta_final["descricao"]
    assert p.custo_brl == 0 and p.titulo == "Título do Hermes"
    info = midia.sondar(Path(p.pasta) / "video.mp4")
    assert info["largura"] == 480 and info["altura"] == 270
    with sessao() as s:
        assert s.get(Ideia, ideia.id).status == "produzida"
        assert s.exec(select(CustoIA)).all() == []

    # Retomar: refazer só a montagem mantém o roteiro e os metadados do agente.
    producao.refazer(p.id, "montagem")
    assert rodar(p).status == "pronto"
    producao.escolher(p.id, titulo=2, thumb=2)
    assert producao.obter(p.id).titulo == "C"


def test_palavra_proibida_para_a_producao(monkeypatch):
    m = novo_molde(palavras_proibidas=["corações"])
    p = rodar(producao.criar(m.id, demo=True))
    assert p.status == "erro" and "corações" in p.erro


def test_checagem_reprovada_nao_libera(monkeypatch):
    monkeypatch.setattr(checagem, "checar", lambda *a, **k: {"ok": False, "duracao_s": 1, "itens": [
        {"nome": "Sem silêncio longo", "ok": False, "detalhe": "silêncio em 3 s", "grave": True}]})
    p = rodar(producao.criar(novo_molde().id, demo=True))
    assert p.status == "erro" and "silêncio em 3 s" in p.erro


def test_canal_irmao_vira_outro_video():
    m = novo_molde(canais_irmaos=[{"idioma": "en", "nome_canal": "Amazing Facts"}])
    principal = producao.criar(m.id, demo=True)
    feitos = fila.rodar_ate_esvaziar()
    assert len(feitos) == 2
    irmao = [p for p in producao.listar() if p.origem_id == principal.id][0]
    assert irmao.idioma == "en" and irmao.status == "pronto"
    assert irmao.titulo == "Octopuses have three hearts"


def test_fila_cancelar():
    m = novo_molde()
    a = producao.criar(m.id, demo=True)
    b = producao.criar(m.id, demo=True)
    assert fila.cancelar(b.id)
    assert fila.rodar_ate_esvaziar() == [a.id]
    r = fila.resumo()
    assert r["pronto"] == 1 and r["cancelado"] == 1


def test_criar_sem_tema_nem_ideia():
    with pytest.raises(ValueError):
        producao.criar(novo_molde().id, tema="  ")


def test_sem_roteiro_do_agente_nao_vira_demo_escondido():
    p = rodar(producao.criar(novo_molde().id, tema="Por que o céu é azul?"))
    assert p.status == "erro" and "Hermes" in p.erro


def test_quadro_branco_muda_o_desenho_a_cada_cena(tmp_path):
    from lampworks import estilos
    from lampworks.producao import visuais

    e = estilos.obter("quadro-branco")
    tipos, bytes_ = set(), set()
    for k in range(len(visuais.RABISCOS)):
        c = roteiro.CenaRoteiro(narracao="mesma frase", visual="v", busca_banco="b", texto_tela="Mesmo texto", duracao_s=3)
        arq = visuais.desenhar(c, e, 270, 480, k, tmp_path / f"c{k}.jpg")
        bytes_.add(arq.read_bytes())
        tipos.add(visuais.RABISCOS[k % len(visuais.RABISCOS)])
    assert len(tipos) == len(visuais.RABISCOS) == 8 and len(bytes_) == 8  # nenhuma cena repete o desenho
