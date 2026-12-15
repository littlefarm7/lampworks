import pytest
from pydantic import ValidationError

from lampworks import estilos


def test_catalogo_tem_os_14_estilos():
    lista = estilos.listar()
    assert [e.slug for e in lista] == estilos.ORDEM
    assert len(lista) == 14
    nomes = {e.nome for e in lista}
    for nome in ["Dinâmico", "Colagem", "3D", "Pixel RPG", "Cartoon 1930", "Keynote",
                 "Screencast vivo", "Terminal ASCII", "Backrooms", "Documentário",
                 "Quadro branco", "Mapa animado", "Jornal antigo", "Neon"]:
        assert nome in nomes


@pytest.mark.parametrize("slug", estilos.ORDEM)
def test_cada_estilo_renderiza_no_ffmpeg(slug):
    e = estilos.obter(slug)
    caminho = estilos.previa_imagem(e, "short")
    assert caminho.exists() and caminho.stat().st_size > 2000


def test_clipe_com_transicao():
    clipe = estilos.previa_clipe(estilos.obter("documentario"))
    from lampworks import midia
    info = midia.sondar(clipe)
    assert 3.0 <= info["duracao_s"] <= 4.2 and info["largura"] == 640


def test_movimentos():
    mov = estilos.MovimentoCfg(tipo="alternar", intensidade=0.2)
    assert "on/60" in estilos.filtro_movimento(mov, 100, 100, 2.0, 30, indice=0)
    assert "1-on/60" in estilos.filtro_movimento(mov, 100, 100, 2.0, 30, indice=3)
    parado = estilos.filtro_movimento(estilos.MovimentoCfg(tipo="nenhum"), 100, 100, 1, 30)
    assert "z='1'" in parado


def test_filtro_de_cor_perigoso_e_recusado():
    base = estilos.obter("neon").model_dump()
    for ruim in ["movie=/etc/passwd", "eq=contrast=1[x];[x]drawtext=text=oi", "drawtext=text=a"]:
        with pytest.raises(ValidationError):
            estilos.EstiloPacote.model_validate({**base, "filtro_cor": ruim})
    with pytest.raises(ValidationError):
        estilos.EstiloPacote.model_validate({**base, "transicoes": ["explosao"]})


def test_estilo_personalizado_nao_sobrescreve():
    base = estilos.obter("neon")
    a = estilos.salvar_personalizado(base.model_copy(update={"slug": "meu-estilo", "nome": "Meu"}))
    b = estilos.salvar_personalizado(base.model_copy(update={"slug": "meu-estilo", "nome": "Meu 2"}))
    c = estilos.salvar_personalizado(base.model_copy(update={"slug": "neon", "nome": "Copia"}))
    assert (a.slug, b.slug, c.slug) == ("meu-estilo", "meu-estilo-2", "neon-2")
    assert estilos.obter("meu-estilo-2").personalizado
    assert len(estilos.listar()) == 17


def test_slug():
    assert estilos.slug_de("Fatos Incríveis!") == "fatos-incriveis"
    assert estilos.slug_de("") == "estilo"


def test_contorno_contrasta():
    assert estilos.cor_contorno("#111111") == "#FFFFFF"
    assert estilos.cor_contorno("#FFFFFF") == "#000000"
