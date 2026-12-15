import asyncio
import json

import httpx
import pytest

from lampworks.config import salvar_chave
from lampworks.provedores import chaves as mod
from lampworks.provedores.chaves import CHAVES, TESTES, estado_chaves


def rodar(nome, handler):
    async def _():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await mod.testar_chave(nome, c)

    return asyncio.run(_())


def test_toda_chave_tem_teste():
    assert {c.nome for c in CHAVES} == set(TESTES)


def test_chave_nao_configurada():
    r = rodar("ANTHROPIC_API_KEY", lambda req: httpx.Response(200))
    assert not r.ok and "não configurada" in r.mensagem


def test_chave_desconhecida():
    assert not rodar("NADA", lambda req: httpx.Response(200)).ok


@pytest.mark.parametrize("nome,host", [
    ("ANTHROPIC_API_KEY", "api.anthropic.com"),
    ("GEMINI_API_KEY", "generativelanguage.googleapis.com"),
    ("OPENAI_API_KEY", "api.openai.com"),
    ("ELEVENLABS_API_KEY", "api.elevenlabs.io"),
    ("PEXELS_API_KEY", "api.pexels.com"),
    ("PIXABAY_API_KEY", "pixabay.com"),
    ("YOUTUBE_API_KEY", "www.googleapis.com"),
])
def test_chave_valida_e_recusada(nome, host):
    salvar_chave(nome, "chave-de-teste-1234")
    pedidos = []

    def ok(req):
        pedidos.append(req)
        return httpx.Response(200, json={})

    assert rodar(nome, ok).ok
    assert pedidos[0].url.host == host
    assert pedidos[0].method == "GET"  # teste nunca cria nada pago

    recusa = 400 if nome in ("PIXABAY_API_KEY", "YOUTUBE_API_KEY") else 401
    r = rodar(nome, lambda req: httpx.Response(recusa))
    assert not r.ok and "recusada" in r.mensagem


def test_sem_internet():
    salvar_chave("OPENAI_API_KEY", "sk-1234567890")

    def falha(req):
        raise httpx.ConnectError("sem rede")

    r = rodar("OPENAI_API_KEY", falha)
    assert not r.ok and "conexão" in r.mensagem


def test_client_secret(tmp_path):
    arq = tmp_path / "client_secret.json"
    salvar_chave("GOOGLE_CLIENT_SECRET_FILE", str(arq))
    assert "não encontrado" in rodar("GOOGLE_CLIENT_SECRET_FILE", None).mensagem
    arq.write_text("isso não é json")
    assert "JSON" in rodar("GOOGLE_CLIENT_SECRET_FILE", None).mensagem
    arq.write_text(json.dumps({"web": {"client_id": "x"}}))
    assert "Desktop" in rodar("GOOGLE_CLIENT_SECRET_FILE", None).mensagem
    arq.write_text(json.dumps({"installed": {"client_id": "x", "client_secret": "y"}}))
    assert rodar("GOOGLE_CLIENT_SECRET_FILE", None).ok


def test_estado_so_mostra_mascara():
    salvar_chave("ANTHROPIC_API_KEY", "sk-ant-segredo-total-ABCD")
    item = next(c for c in estado_chaves() if c["nome"] == "ANTHROPIC_API_KEY")
    assert item["configurada"] and item["mascara"] == "••••ABCD"
    assert "segredo" not in json.dumps(estado_chaves())
