import pytest

from lampworks import moldes, piloto, upload
from lampworks.config import salvar_chave
from lampworks.db import Canal, Publicacao, sessao
from lampworks.producao import fila, roteiro
from lampworks.provedores import texto
from tests.youtube_falso import YouTubeFalso


@pytest.fixture
def ambiente(monkeypatch):
    monkeypatch.setenv("LAMPWORKS_VOZ_FORCADA", "teste")
    monkeypatch.setenv("LAMPWORKS_QUALIDADE", "teste")
    salvar_chave("YOUTUBE_API_KEY", "AIza-teste-123456")
    salvar_chave("ANTHROPIC_API_KEY", "sk-ant-teste-123456")
    YouTubeFalso().instalar(monkeypatch)

    async def ia(sistema, pedido, formato, nivel="barato", esforco="low", imagens=None, modelo_nome=None):
        if formato.__name__ == "AngulosIA":
            dados = formato(angulos=[{"titulo": f"Ângulo {k}", "gancho": "G", "porque": "P"} for k in range(5)])
        elif formato is roteiro.Roteiro:
            dados = roteiro.roteiro_demo(moldes.padrao("x"))
        elif formato is roteiro.Revisao:
            dados = roteiro.Revisao(aprovado=True, problemas=[], roteiro=roteiro.Roteiro(titulo="x", texto_thumb="x", cenas=[]))
        else:
            dados = roteiro.metadados_demo(moldes.padrao("x"), roteiro.roteiro_demo(moldes.padrao("x")))
        return texto.RespostaIA(dados, "anthropic", "claude-haiku-5-5", 100, 100, 0.001)

    monkeypatch.setattr(texto, "gerar_estruturado", ia)
    m = moldes.criar(moldes.padrao("Fatos Incríveis", nicho="curiosidades", duracao_alvo_s=25))
    return m


def test_configurar_valida():
    m = moldes.criar(moldes.padrao("Sem nicho"))
    with pytest.raises(piloto.ErroPiloto, match="HH:MM"):
        piloto.configurar(m.id, hora="25:00")
    with pytest.raises(piloto.ErroPiloto, match="nicho"):
        piloto.configurar(m.id, ativo=True)
    with pytest.raises(piloto.ErroPiloto, match="1 e 10"):
        piloto.configurar(m.id, videos_por_dia=50)
    assert not piloto.obter(m.id).ativo


@pytest.mark.usefixtures("modo_api")
def test_rodada_completa_caca_produz_e_agenda(ambiente, monkeypatch):
    m = ambiente
    p = piloto.configurar(m.id, ativo=True, hora="07:30", videos_por_dia=2)
    assert p.ativo and piloto.custo_por_dia(m.id) > 0
    with sessao() as s:
        s.add(Canal(nome="Fatos Incríveis", youtube_id="UC1", molde_id=m.id, idioma="pt"))
        s.commit()
    r = piloto.rodar(m.id)
    assert len(r["criados"]) == 1  # Molde de Short: só o viral que é Short (a_short)
    assert r["criados"][0]["tema"] == "Ângulo 0" and r["criados"][0]["inspirado_em"] == "Vídeo a_short"
    fila.rodar_ate_esvaziar()
    with sessao() as s:
        pubs = list(s.exec(__import__("sqlmodel").select(Publicacao)))
    assert len(pubs) == 1 and pubs[0].status == "na_fila"
    # segunda rodada: os mesmos vídeos virais já foram usados
    r2 = piloto.rodar(m.id)
    assert r2["criados"] == [] and "Nenhum vídeo viral novo" in r2["aviso"]
    assert "Nenhum" in piloto.obter(m.id).ultimo_resultado


@pytest.mark.usefixtures("modo_api")
def test_sem_canal_fica_pronto_e_avisa(ambiente):
    m = ambiente
    piloto.configurar(m.id, nicho="animais", videos_por_dia=1)
    piloto.rodar(m.id)
    pid = fila.rodar_ate_esvaziar()[0]
    from lampworks import producao
    p = producao.obter(pid)
    assert p.status == "pronto" and "não agendou" in p.etapa


@pytest.mark.usefixtures("modo_api")
def test_agendador_registra_tarefas(ambiente, monkeypatch):
    monkeypatch.delenv("LAMPWORKS_SEM_FILA")
    m = ambiente
    piloto.configurar(m.id, ativo=True, hora="06:45")
    try:
        assert piloto.iniciar()
        ids = {j["id"] for j in piloto.proximas_execucoes()}
        assert {"painel-diario", f"piloto-{m.id}"} <= ids
        piloto.configurar(m.id, ativo=False)
        assert f"piloto-{m.id}" not in {j["id"] for j in piloto.proximas_execucoes()}
    finally:
        piloto._agendador["obj"].shutdown(wait=False)
        piloto._agendador["obj"] = None
        fila.parar_trabalhadores()
