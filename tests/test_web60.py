"""Testes da interface web 6.0: telas Produção (por projeto) e Motores, Números unificados,
Publicação com aba de Vídeos, navegação nova e identidade monocromática."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from lampworks import midia_busca, moldes, producao, projeto
from lampworks.web.app import MENU, PRINCIPAL, create_app


@pytest.fixture
def cliente():
    return TestClient(create_app())


@pytest.fixture
def midia_falsa(tmp_path, monkeypatch):
    img = tmp_path / "cache" / "falsa.jpg"
    img.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (1280, 720), (30, 90, 160)).save(img)
    item = {"fonte": "openverse", "id": "42", "tipo": "imagem", "titulo": "Baleia", "url_arquivo": "http://x",
            "url_pagina": "https://openverse.org/x", "licenca": "cc0", "autor": "Fulano",
            "credito": "Baleia — Fulano (Openverse, CC0)", "precisa_credito": False, "largura": 1280,
            "altura": 720, "duracao_s": None}
    monkeypatch.setattr(midia_busca, "buscar", lambda c, tipo="imagem", **kw: {
        "consulta": c, "tipo": tipo, "resultados": [item] if tipo == "imagem" else [], "erros": {}})
    monkeypatch.setattr(midia_busca, "baixar", lambda i, cliente=None: {
        "arquivo": str(img), **{k: i.get(k) for k in ("fonte", "id", "tipo", "titulo", "url_pagina", "licenca",
                                                      "autor", "credito", "precisa_credito")}})
    return img


def test_navegacao_6_numeros_unificados_e_monocromatico(cliente):
    rotulos = [r for _, r, _, _ in PRINCIPAL]
    assert rotulos == ["Produção", "Ideias", "Moldes", "Publicação", "Números", "Motores"]
    urls_menu = [u for _, _, u, _ in MENU]
    assert "/producao" not in urls_menu and "/estudio" not in urls_menu and "/analytics" not in urls_menu

    for url in ("/", "/painel", "/analytics"):
        r = cliente.get(url)
        assert r.status_code == 200, url
        assert "<h1>Números</h1>" in r.text and "Início, Resultados e Painel" in r.text
        assert "Últimos 28 dias" in r.text and "Receita total do mês" in r.text
    r = cliente.get("/")
    assert 'class="aba-principal' in r.text
    for rotulo in ("Produção", "Números", "Publicação", "Motores"):
        assert rotulo in r.text
    assert 'href="/producao/classico"' not in r.text.split('<nav aria-label="Mais">', 1)[1].split("</nav>", 1)[0]
    # as telas antigas continuam abrindo (links diretos e testes antigos)
    assert cliente.get("/producao/classico").status_code == 200
    assert "crie primeiro um Molde" in cliente.get("/producao/classico").text
    assert cliente.get("/estudio").status_code == 200
    assert cliente.get("/custos", follow_redirects=False).headers["location"] == "/analytics"

    css = cliente.get("/static/estilo.css").text
    assert "--acento: var(--texto)" in css
    for cor_antiga in ("#ff2f4f", "#e0193a", "#3ba7ff", "#b062ff", "#2ecc71"):
        assert cor_antiga not in css
    assert "minmax(0, 1fr)" in css and "white-space: nowrap" in css
    assert "repeat(4, minmax(0, 1fr))" in css


def test_producao_e_motores_abrem(cliente):
    r = cliente.get("/producao")
    assert r.status_code == 200 and "<h1>Produção</h1>" in r.text and "Novo projeto" in r.text
    r = cliente.get("/motores")
    assert r.status_code == 200 and "<h1>Motores</h1>" in r.text
    for nome in ("Arquivo", "Ativos 3D", "Blender", "EffectCraft", "AniCraft", "FilmCraft", "FFmpeg", "HyperFrames"):
        assert nome in r.text, nome
    assert "Versão fixa" in r.text and "SHA-256" in r.text
    assert "capacidades" in r.text.lower()


def test_producao_pela_tela_fluxo_completo(cliente, midia_falsa):
    r = cliente.post("/producao/novo", data={"titulo": "Baleias Web", "formato": "longo"},
                     follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/producao/p/")
    url = r.headers["location"]
    pid = url.rsplit("/", 1)[-1]
    p = projeto.exigir(pid)
    # ajusta o tamanho para o teste ficar rápido (o projeto já foi criado)
    p.dados.update({"largura": 320, "altura": 180, "fps": 12})
    p.salvar()

    r = cliente.get(url)
    assert r.status_code == 200 and "Baleias Web" in r.text and "Adicionar cena com ficha" in r.text

    r = cliente.post(f"/producao/p/{pid}/cena/1/dirigir", data={
        "o_que_ver": "baleia-azul nadando no oceano", "objetivo": "mostrar a baleia",
        "linguagem": "arquivo", "motor": "arquivo", "plano_b": "ffmpeg",
        "busca": "blue whale underwater", "duracao_s": "0.6", "texto": "", "camera": "aproximar",
        "movimento": "", "luz": "", "som": "", "paleta": "", "dados": '{"preferir_video": false}'},
        follow_redirects=True)
    assert r.status_code == 200 and "Ficha da cena 1 salva" in r.text
    assert "Cena 01 — arquivo" in r.text

    r = cliente.post(f"/producao/p/{pid}/cena/1/produzir", follow_redirects=True)
    assert r.status_code == 200 and "produzida (v1, motor arquivo)" in r.text
    assert "Folha de quadros" in r.text
    assert cliente.get(f"/producao/p/{pid}/cena/1/folha").headers["content-type"] == "image/jpeg"
    assert cliente.get(f"/producao/p/{pid}/cena/1/previa").headers["content-type"] == "image/jpeg"

    r = cliente.post(f"/producao/p/{pid}/cena/1/avaliar", data={
        "nota": "4", "aprovado": "nao", "problemas": "parece slide; sem movimento real"}, follow_redirects=True)
    assert r.status_code == 200 and "nota 4 — reprovada" in r.text

    r = cliente.post(f"/producao/p/{pid}/cena/1/reconstruir", data={
        "motivo": "trocar de técnica", "linguagem": "motion_graphics", "motor": ""}, follow_redirects=True)
    assert r.status_code == 200 and "nova versão v2" in r.text
    assert "Cena 01 —" in r.text and "v1" in r.text and "v2" in r.text

    r = cliente.post(f"/producao/p/{pid}/montar", data={"forcar_ffmpeg": "sim"}, follow_redirects=True)
    assert r.status_code == 200 and "Final montado com ffmpeg" in r.text
    assert cliente.get(f"/producao/p/{pid}/final").headers["content-type"] == "video/mp4"
    assert "<video" in client_get_text(cliente, url)

    # lista de projetos mostra o cartão
    r = cliente.get("/producao")
    assert "Baleias Web" in r.text and f"/producao/p/{pid}" in r.text


def client_get_text(cliente, url: str) -> str:
    return cliente.get(url).text


def test_producao_pela_tela_erros_amigaveis(cliente):
    r = cliente.post("/producao/novo", data={"titulo": "Vazio Web"}, follow_redirects=False)
    pid = r.headers["location"].rsplit("/", 1)[-1]
    r = cliente.post(f"/producao/p/{pid}/cena/1/dirigir", data={
        "o_que_ver": "x", "linguagem": "arquivo", "motor": "arquivo", "plano_b": "ffmpeg",
        "busca": "", "duracao_s": "4", "dados": "{}"}, follow_redirects=True)
    assert r.status_code == 200 and "Ficha recusada" in r.text
    r = cliente.post(f"/producao/p/{pid}/montar", data={}, follow_redirects=True)
    assert r.status_code == 200 and "Nenhuma cena produzida" in r.text
    r = cliente.post(f"/producao/p/{pid}/cena/1/produzir", follow_redirects=True)
    assert r.status_code == 200 and "sem ficha" in r.text.lower()
    assert cliente.get("/producao/p/nao-existe").status_code == 404
    assert cliente.post("/motores/instalar/nao-existe", follow_redirects=True).status_code == 200
    assert "desconhecido" in cliente.get("/motores?erro=motor+externo+desconhecido").text


def test_publicacao_tem_aba_de_videos_e_estudio(cliente):
    m = moldes.criar(moldes.padrao("Canal Vídeos"))
    p = producao.criar(m.id, demo=True)
    r = cliente.get("/upload")
    assert r.status_code == 200 and "<h1>Publicação</h1>" in r.text
    assert "Produção" in r.text and "Agendados" in r.text
    r = cliente.get("/upload?aba=videos")
    assert r.status_code == 200 and "Vídeos" in r.text and "Canal Vídeos" not in r.text
    assert f"/producao/{p.id}/estudio" in r.text
    # a aba também funciona pelo HTMX
    r = cliente.get("/upload/aba/videos")
    assert r.status_code == 200 and f"/producao/{p.id}/estudio" in r.text
