import pytest
from fastapi.testclient import TestClient

from lampworks.config import ler_chave, salvar_chave
from lampworks.db import Canal, CustoIA, Video, sessao
from lampworks.provedores import chaves as mod_chaves
from lampworks.web.app import EM_BREVE, create_app


@pytest.fixture
def cliente():
    return TestClient(create_app())


def test_dashboard_vazio_sem_dados_falsos(cliente):
    r = cliente.get("/")
    assert r.status_code == 200
    assert "Dashboard" in r.text
    assert "Bem-vindo ao LampWorks" in r.text
    assert "R$ 0,00" in r.text
    assert "Nenhum canal ainda" in r.text


def test_dashboard_com_dados(cliente):
    with sessao() as s:
        canal = Canal(nome="Fatos Incríveis", inscritos=942_000)
        s.add(canal)
        s.commit()
        s.refresh(canal)
        s.add(Video(canal_id=canal.id, titulo="x", views=2_800_000, status="publicado"))
        s.add(CustoIA(canal_id=canal.id, provedor="anthropic", tarefa="texto", valor_brl=96.12))
        s.commit()
    r = cliente.get("/")
    assert "Fatos Incríveis" in r.text
    assert "942K inscritos" in r.text
    assert "2.8M" in r.text
    assert "R$ 96,12" in r.text


def test_boas_vindas_some_com_chaves(cliente):
    salvar_chave("ANTHROPIC_API_KEY", "sk-ant-1234567890")
    salvar_chave("YOUTUBE_API_KEY", "AIza1234567890")
    assert "Bem-vindo ao LampWorks" not in cliente.get("/").text


def test_configuracoes_salva_sem_vazar_chave(cliente):
    r = cliente.post("/configuracoes/salvar",
                     data={"ANTHROPIC_API_KEY": "sk-ant-segredo-XYZW", "OPENAI_API_KEY": ""},
                     follow_redirects=True)
    assert r.status_code == 200
    assert "Chaves salvas" in r.text
    assert ler_chave("ANTHROPIC_API_KEY") == "sk-ant-segredo-XYZW"
    assert "segredo" not in r.text
    assert "••••XYZW" in r.text


def test_campo_vazio_mantem_e_remover_apaga(cliente):
    salvar_chave("PEXELS_API_KEY", "pexels-1234567890")
    cliente.post("/configuracoes/salvar", data={"PEXELS_API_KEY": ""})
    assert ler_chave("PEXELS_API_KEY") == "pexels-1234567890"
    cliente.post("/configuracoes/salvar", data={"remover_PEXELS_API_KEY": "on"})
    assert ler_chave("PEXELS_API_KEY") == ""


def test_botao_testar(cliente, monkeypatch):
    async def falso(nome, cliente=None):
        return mod_chaves.Resultado(True, f"{nome} ok")

    monkeypatch.setattr("lampworks.web.app.testar_chave", falso)
    r = cliente.post("/configuracoes/testar/ANTHROPIC_API_KEY")
    assert r.status_code == 200
    assert "ANTHROPIC_API_KEY ok" in r.text and "res ok" in r.text


def test_paginas_das_proximas_fases(cliente):
    for chave, (_, fase, _) in EM_BREVE.items():
        r = cliente.get(f"/{chave}")
        assert r.status_code == 200
        assert f"Fase {fase}" in r.text


def test_api_status_sem_valores(cliente):
    salvar_chave("ANTHROPIC_API_KEY", "sk-ant-segredo-1234")
    dados = cliente.get("/api/status").json()
    assert dados["chaves"]["ANTHROPIC_API_KEY"] is True
    assert "segredo" not in str(dados)


def test_arquivos_estaticos(cliente):
    assert cliente.get("/static/estilo.css").status_code == 200
    assert cliente.get("/static/htmx.min.js").status_code == 200
