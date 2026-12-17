"""4.2: curvas de movimento, cor medida, recorte/chroma, camadas de imagem e vídeo, receitas e estilo próprio."""
import numpy as np
import pytest

from lampworks import midia


def test_curva_de_movimento_classifica_aceleracao():
    from lampworks.decomposicao import curva_de_movimento

    t = np.linspace(0, 1, 31)
    pos = {"linear": t, "suave": t * t * (3 - 2 * t), "entrada": t ** 3, "saida": 1 - (1 - t) ** 3}
    for nome, p in pos.items():
        dx = list(np.diff(p) * 300)
        assert curva_de_movimento(dx, [0.0] * len(dx), [1.0] * len(dx), 192)[0] == nome
    parado = [0.0] * 30
    assert curva_de_movimento(parado, parado, [1.0] * 30, 192) == ("parada", 1.0)
    vai_e_volta = [8.0 if k % 2 else -8.0 for k in range(30)]
    assert curva_de_movimento(vai_e_volta, parado, [1.0] * 30, 192)[1] < 0.2


def test_curva_do_motor2d():
    from lampworks.producao.motor2d import curva

    for nome in ("suave", "linear", "entrada", "saida"):
        vals = [curva(q / 10, nome) for q in range(11)]
        assert vals[0] == 0 and abs(vals[-1] - 1) < 1e-9 and vals == sorted(vals)
    assert curva(0.2, "entrada") < curva(0.2, "linear") < curva(0.2, "saida")


def _clipe(pasta, nome, cor_="0x808080", extra=""):
    v = pasta / nome
    midia.ffmpeg("-f", "lavfi", "-i", f"testsrc2=s=320x180:d=1:r=12", "-vf",
                 f"eq=brightness=-0.15:saturation=0.5{extra}", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(v))
    return v


def test_cor_medida_aproxima_do_alvo(tmp_path):
    from lampworks import cor

    v = _clipe(tmp_path, "a.mp4")
    medido = cor.medir_videos([v])
    alvo = {"luz": medido["luz"] + 0.1, "saturacao": medido["saturacao"] * 0.8,
            "contraste": medido["contraste"] * 1.1, "temperatura": medido["temperatura"] + 0.04}
    filtro = cor.filtro_para(medido, alvo)
    assert filtro and "eq=" in filtro
    saida = tmp_path / "b.mp4"
    midia.ffmpeg("-i", str(v), "-vf", filtro, "-c:v", "libx264", "-pix_fmt", "yuv420p", str(saida))
    depois = cor.medir_videos([saida])
    assert cor.distancia(depois, cor.alvo_valido(alvo)) < cor.distancia(medido, cor.alvo_valido(alvo)) * 0.7  # corrige com suavidade
    assert cor.filtro_para(medido, {}) == ""


def test_look_medido_no_molde_e_no_acabamento():
    from lampworks import moldes
    from lampworks.producao import montagem

    m = moldes.padrao("Canal", producao={"look": "medido", "cor_medida": {"luz": 0.5}, "curva_movimento": "saida"})
    assert m.producao.curva_movimento == "saida"
    cadeia = montagem.cadeia_acabamento(m.producao, "short", 1080, 1920, "eq=brightness=0.050")
    assert cadeia.startswith("eq=brightness=0.050")


def test_chroma_e_camadas_de_imagem_e_video(tmp_path):
    from PIL import Image

    from lampworks import recorte
    from lampworks.producao import motor2d, roteiro

    verde = tmp_path / "verde.mp4"
    midia.ffmpeg("-f", "lavfi", "-i", "color=c=0x00FF00:s=160x120:d=1:r=12", "-f", "lavfi", "-i",
                 "color=c=red:s=40x40:d=1:r=12", "-filter_complex", "[0][1]overlay=60:40", "-c:v", "libx264",
                 "-pix_fmt", "yuv420p", str(verde))
    webm = recorte.chroma(verde, tmp_path / "sem_fundo.webm")["arquivo"]
    with pytest.raises(recorte.ErroRecorte):
        recorte.chroma(verde, tmp_path / "x.webm", cor="verde")
    png = tmp_path / "bola.png"
    img = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
    img.paste((255, 255, 0, 255), (30, 30, 70, 70))
    img.save(png)
    arte = roteiro.Arte.model_validate({"camera": "fixa", "camadas": [
        {"svg": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 180"><rect width="320" height="180" '
                'fill="#102030"/></svg>'},
        {"tipo": "video", "dados": {"arquivo": webm, "x": 0.3, "y": 0.5, "largura": 0.4}},
        {"tipo": "imagem", "dados": {"arquivo": str(png), "x": 0.8, "y": 0.5, "largura": 0.3}}]})
    prontas = motor2d.preparar(arte.camadas, 320, 180)
    try:
        q = np.asarray(motor2d.compor_quadro(prontas, 0.5, 1.0, "fixa", 320, 180).convert("RGB")).astype(int)
    finally:
        for p in prontas:
            p.fechar()
    vermelho = (q[..., 0] > 180) & (q[..., 1] < 80)
    verde_px = (q[..., 1] > 180) & (q[..., 0] < 80)
    amarelo = (q[..., 0] > 200) & (q[..., 1] > 200) & (q[..., 2] < 80)
    assert vermelho.sum() > 50 and verde_px.sum() < 20 and amarelo.sum() > 100
    with pytest.raises(ValueError):
        roteiro.Arte.model_validate({"camadas": [{"tipo": "imagem", "dados": {}}]})


@pytest.mark.skipif(not __import__("lampworks.embutidos", fromlist=["x"]).modelo_recorte(),
                    reason="modelo de recorte não embutido nesta máquina")
def test_recorte_de_imagem_com_modelo(tmp_path):
    from PIL import Image, ImageDraw

    from lampworks import recorte

    img = Image.new("RGB", (320, 240), (200, 220, 240))
    ImageDraw.Draw(img).ellipse((110, 60, 210, 200), fill=(180, 40, 40))
    img.save(tmp_path / "a.jpg")
    r = recorte.recortar_imagem(tmp_path / "a.jpg")
    alpha = np.asarray(Image.open(r["arquivo"]))[..., 3]
    assert alpha[130, 160] > 200 and alpha[5, 5] < 30


PERFIL = {"duracao_media_plano_s": 2.4, "planos_por_minuto": 25, "transicoes_pct": {"corte seco": 90, "fade": 10},
          "camera_pct": {"parada": 60, "zoom in": 40}, "curva_pct": {"suave": 70, "linear": 30}, "suavidade": 0.7,
          "luz": 0.45, "contraste": 0.17, "saturacao": 0.4, "temperatura": 0.05,
          "paleta": ["#203040", "#E0B030", "#FFFFFF"], "texto_na_tela_pct": 60, "legenda_queimada": True,
          "caixa_alta_pct": 80, "bpm": 120, "volume_medio_db": -16, "faixa_dinamica_db": 9, "sincronia": "cortes na batida"}


def _receita(nome):
    from lampworks import receitas

    passos, campos = receitas._passos_de_perfil(PERFIL, {"tecnicas": [
        {"nome": "texto cinético", "onde": "0-5 s", "como_executar": "HyperFrames + GSAP"}]}, ["hyperframes_html"], [])
    return receitas._salvar({"versao": 1, "tipo": "aprendida", "nome": nome, "slug": nome, "criada_em": "x",
                             "passos": passos, "campos": campos})


def test_receita_e_estilo_proprio():
    from lampworks import moldes, receitas

    r = _receita("ref-a")
    assert r["campos"]["producao.curva_movimento"] == "suave"
    assert r["campos"]["producao.look"] == "medido"
    assert any(p["o_que"].startswith("Técnica") for p in r["passos"])
    assert [x["slug"] for x in receitas.listar()] == ["ref-a"]
    md = open(r["arquivos"][1], encoding="utf-8").read()
    assert "Ritmo de corte" in md and "Cor medida" in md

    e1 = receitas.estilo_proprio(["ref-a"], nome="Meu estilo", semente=42)
    e2 = receitas.estilo_proprio(["ref-a"], nome="Meu estilo 2", semente=42)
    assert e1["campos"] == e2["campos"]  # mesma semente, mesmo estilo
    assert min(e1["distancias"].values()) >= 0.18
    assert e1["campos"]["paleta"] != PERFIL["paleta"][:5]
    assert e1["passos"][-1]["o_que"] == "Distância das referências"

    m = receitas.molde_de_receita(e1["slug"], "Canal novo")
    dados = moldes.dados_de(moldes.obter(m["molde_id"]))
    assert dados.producao.receita == e1["slug"] and dados.producao.aprovado is False
    assert dados.producao.look == "medido" and dados.paleta == e1["campos"]["paleta"]
    with pytest.raises(ValueError):
        receitas.obter("nao-existe")


def test_pauta_sorteada_e_avaliacao_do_roteiro():
    from lampworks import receitas

    assert receitas.sortear_pauta(5) == receitas.sortear_pauta(5)
    assert receitas.sortear_pauta(5, nicho="espaço")["area"] == "espaço"
    svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10"/></svg>'

    def cena(fala, camera="zoom_in", enq="geral"):
        return {"narracao": fala, "visual": "x", "busca_banco": "x y", "texto_tela": "", "duracao_s": 3,
                "arte": {"camera": camera, "camadas": [{"svg": svg}], "planos": [{"enquadramento": enq}]}}

    bom = {"titulo": "t", "texto_thumb": "T", "cenas": [
        cena("Por que o gelo flutua na água?"),
        cena("Quase tudo fica mais denso quando congela.", "pan_direita", "medio"),
        cena("Mas a água faz o contrário.", "fixa", "close"),
        cena("Os cristais de gelo deixam espaços vazios entre as moléculas.", "zoom_out", "detalhe"),
        cena("Por isso o gelo é mais leve que a água líquida.", "subir", "geral"),
        cena("É assim que os lagos congelam só por cima.", "descer", "medio"),
        cena("E os peixes continuam vivos lá embaixo.", "zoom_in", "close"),
        cena("Você já tinha reparado nisso? Comente aqui.", "fixa", "geral")]}
    r = receitas.avaliar_roteiro(bom, duracao_alvo_s=25)
    assert r["aprovado"], r
    ruim = {"titulo": "t", "texto_thumb": "T", "cenas": [
        cena("Neste vídeo eu vou explicar com muita calma e com todos os detalhes possíveis um assunto que "
             "é comprovado cientificamente e garantido para todo mundo entender de verdade sem nenhuma dúvida.")]}
    r2 = receitas.avaliar_roteiro(ruim, duracao_alvo_s=60, palavras_proibidas=["garantido"])
    assert not r2["aprovado"] and r2["bloqueios"] and r2["consertar"]
    copia = receitas.avaliar_roteiro(bom, 25, texto_referencia=" ".join(c["narracao"] for c in bom["cenas"]))
    assert not copia["aprovado"] and "cópia" in copia["bloqueios"][0]


def test_ferramentas_mcp_42():
    import anyio

    from lampworks.mcp_servidor import criar_servidor

    nomes = {t.name for t in anyio.run(criar_servidor().list_tools)}
    assert {"recortar_imagem", "rotoscopia_video", "chroma_key", "medir_cor", "receita_de_estudo",
            "criar_estilo_proprio", "sortear_pauta", "avaliar_roteiro", "molde_de_receita"} <= nomes
