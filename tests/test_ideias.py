import asyncio
from datetime import timedelta

import pytest
from sqlmodel import select

from lampworks import cota, ideias
from lampworks.config import salvar_chave
from lampworks.db import Angulo, Busca, Canal, VideoYT, sessao
from lampworks.youtube import duracao_segundos
from tests.youtube_falso import YouTubeFalso


@pytest.fixture
def yt(monkeypatch):
    salvar_chave("YOUTUBE_API_KEY", "AIza-teste-123456")
    return YouTubeFalso().instalar(monkeypatch)


def cacar(*a, **k):
    return asyncio.run(ideias.cacar(*a, **k))


def test_duracao():
    assert duracao_segundos("PT1H2M3S") == 3723
    assert duracao_segundos("PT45S") == 45
    assert duracao_segundos("P1DT1S") == 86401
    assert duracao_segundos("") == 0


def test_sem_chave():
    with pytest.raises(ideias.SemChave):
        cacar("gatos")


def test_nicho_vazio():
    with pytest.raises(ValueError):
        cacar("   ")


def test_caca_acha_outliers_ordenados(yt):
    r = cacar("  Curiosidades  ")
    assert r.nicho == "curiosidades" and not r.do_cache
    ids = [v["id"] for v in r.videos]
    assert ids == ["a_viral", "a_short"]  # 15x, depois 5x; nada abaixo de 3x
    viral = r.videos[0]
    assert viral["multiplicador"] == 15.0
    assert viral["canal"] == "Fatos Incríveis" and viral["inscritos"] == 942000
    assert viral["idade_dias"] == 2 and viral["velocidade"] > 0
    assert r.videos[1]["short"] is True
    # Canal B tem só 3 vídeos: sem mediana, fica de fora mesmo com 50.000 views.
    assert all(v["canal_id"] != "UCb" for v in r.videos)


def test_filtro_de_formato(yt):
    assert [v["id"] for v in cacar("x", formato="shorts").videos] == ["a_short"]
    assert [v["id"] for v in cacar("x", formato="longos").videos] == ["a_viral"]


def test_cache_de_24h_nao_gasta_cota(yt):
    cacar("gatos")
    gasto = cota.uso_hoje()
    chamadas = len(yt.pedidos)
    r = cacar("GATOS")
    assert r.do_cache
    assert len(yt.pedidos) == chamadas
    assert cota.uso_hoje() == gasto


def test_cache_vencido_busca_de_novo(yt):
    cacar("gatos")
    with sessao() as s:
        for b in s.exec(select(Busca)):
            b.criada_em = b.criada_em - timedelta(hours=25)
            s.add(b)
        s.commit()
    assert not cacar("gatos").do_cache


def test_canal_fresco_reaproveitado_em_outro_nicho(yt):
    cacar("gatos")
    antes = yt.pedidos.count("playlistItems")
    cacar("cachorros")  # mesmos canais, ainda frescos
    assert yt.pedidos.count("playlistItems") == antes
    assert yt.pedidos.count("search") == 2


def test_contador_de_cota(yt):
    cacar("gatos")
    uso = cota.uso_hoje()
    # 1 search (100) + 1 channels + 2 playlistItems + 2 videos = 105
    assert uso["unidades"] == 105
    assert uso["buscas"] == 1
    assert uso["limite_unidades"] == 10_000


def test_cota_cheia_bloqueia_antes_de_chamar(yt):
    salvar_chave("LAMPWORKS_COTA_BUSCAS", "1")
    cacar("gatos")
    with pytest.raises(cota.CotaEsgotada):
        cacar("outro nicho")
    assert yt.pedidos.count("search") == 1


def test_google_diz_cota_esgotada(monkeypatch):
    salvar_chave("YOUTUBE_API_KEY", "AIza-teste-123456")
    YouTubeFalso(erro=(403, '{"error":{"errors":[{"reason":"quotaExceeded"}]}}')).instalar(monkeypatch)
    with pytest.raises(cota.CotaEsgotada):
        cacar("gatos")
    assert cota.uso_hoje()["unidades"] == 10_000


def test_chave_recusada(monkeypatch):
    salvar_chave("YOUTUBE_API_KEY", "AIza-teste-123456")
    YouTubeFalso(erro=(400, "API key not valid")).instalar(monkeypatch)
    with pytest.raises(ideias.ErroYouTube):
        cacar("gatos")


def test_cacar_com_o_login_do_canal_sem_chave(monkeypatch):
    from lampworks import google_oauth

    falso = YouTubeFalso().instalar(monkeypatch)
    assert not ideias.pode_cacar()
    with sessao() as s:
        s.add(Canal(nome="Meu canal", youtube_id="UCmeu"))
        s.commit()
    monkeypatch.setattr(google_oauth, "token_de_acesso", lambda yid: "tok-" + yid)
    assert ideias.pode_cacar()
    r = cacar("gatos")
    assert r.videos and falso.autenticacao == "login"


def test_guardar_ideia_uma_vez_so(yt):
    cacar("gatos")
    angulo = ideias.salvar_angulos("a_viral", [{"titulo": f"Ideia {i}", "gancho": "Você sabia?",
                                                "porque": "Curiosidade"} for i in range(3)])[0]
    ideia = ideias.guardar_ideia(angulo.id)
    assert ideias.guardar_ideia(angulo.id).id == ideia.id
    assert ideia.nicho == "gatos" and ideia.status == "aguardando_molde"
    assert ideia.video_origem == "a_viral"
    assert len(ideias.ideias_guardadas()) == 1
