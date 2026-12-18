"""Testes das portas 6.0: MCP, CLI e skills (direção visual → produção → QA → reconstrução → montagem)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest
from PIL import Image
from typer.testing import CliRunner

from lampworks import hermes, midia_busca, skills_catalogo
from lampworks.cli import app
from lampworks.mcp_servidor import criar_servidor

runner = CliRunner()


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


FICHA = {"objetivo": "mostrar a baleia", "o_que_ver": "baleia-azul nadando no oceano", "linguagem": "arquivo",
         "busca": "blue whale underwater", "duracao_s": 0.6, "dados": {"preferir_video": False}}


def _mcp(nome: str, **args):
    srv = criar_servidor()
    r = asyncio.run(srv.call_tool(nome, args))
    assert not r.is_error, r.content
    return json.loads(r.content[0].text) if r.content else None


# ---------- skills ----------

def test_skills_60_registradas_e_no_padrao():
    novas = ["lampworks-direcao-visual", "lampworks-blender", "lampworks-effectcraft", "lampworks-filmcraft",
             "lampworks-ativos", "lampworks-qa-visual"]
    for nome in novas:
        assert nome in hermes.SKILLS and nome in skills_catalogo.SEMPRE
        texto = (hermes.pasta_skills() / nome / "SKILL.md").read_text(encoding="utf-8")
        assert texto.startswith(f"---\nname: {nome}\n") and "description:" in texto and "version: 6.0.0" in texto
    embutidas = {s["nome"] for s in skills_catalogo.listar()["embutidas"]}
    assert set(novas) <= embutidas <= set(hermes.SKILLS)
    lidos = skills_catalogo.preparar("short", baixar_faltantes=False)["leia_primeiro"]
    assert "lampworks-direcao-visual" in lidos and "lampworks-qa-visual" in lidos


# ---------- MCP ----------

def test_mcp_tem_ferramentas_60():
    nomes = {t.name for t in asyncio.run(criar_servidor().list_tools())}
    for n in ("motores_disponiveis", "instalar_motor", "criar_projeto_audiovisual", "listar_projetos", "ver_projeto",
              "projeto_de_roteiro", "dirigir_cena", "produzir_cena", "produzir_projeto", "previa_cena",
              "avaliar_cena", "reconstruir_cena", "cancelar_cena", "montar_no_filmcraft", "buscar_ativos3d",
              "adquirir_ativo3d"):
        assert n in nomes, n
    tools = {t.name: t for t in asyncio.run(criar_servidor().list_tools())}
    assert tools["instalar_motor"].annotations.destructive_hint
    assert tools["motores_disponiveis"].annotations.read_only_hint
    assert "confirmado=true" in tools["instalar_motor"].description


def test_mcp_fluxo_completo_do_projeto(midia_falsa):
    m = _mcp("motores_disponiveis")
    assert "ffmpeg" in m["prontos"] and len(m["motores"]) == 8
    assert {"motor_2d_svg", "vozes", "efeitos_sonoros"} <= set(m)
    p = _mcp("criar_projeto_audiovisual", titulo="MCP 6", formato="longo", fps=12, largura=320, altura=180)
    assert p["id"] == "mcp-6" and p["resolucao"] == [320, 180]
    d = _mcp("dirigir_cena", projeto_id=p["id"], cena=1, ficha=FICHA)
    assert d["motor_efetivo"] == "arquivo" and d["validacao"]["ok"]
    r = _mcp("produzir_cena", projeto_id=p["id"], cena=1)
    assert r["versao"] == 1 and r["motor"] == "arquivo" and r["plano_b"] is False
    pv = _mcp("previa_cena", projeto_id=p["id"], cena=1)
    assert Path(pv["folha"]).is_file() and Path(pv["previa"]).is_file() and len(pv["criterios"]) == 6
    av = _mcp("avaliar_cena", projeto_id=p["id"], cena=1, nota=4, aprovado=False, problemas=["aspecto de slide"],
              criterios={"assunto_visivel": "ok", "variedade": "falha"})
    assert av["status"] == "reprovada" and av["nota"] == 4
    rec = _mcp("reconstruir_cena", projeto_id=p["id"], cena=1, motivo="trocar de técnica")
    assert rec["nova"]["versao"] == 2 and rec["nova"]["motor"] == "ffmpeg" and len(rec["comparacao"]) == 2
    m2 = _mcp("montar_no_filmcraft", projeto_id=p["id"], forcar_ffmpeg=True)
    assert m2["motor"] == "ffmpeg" and Path(m2["final"]).is_file()
    vp = _mcp("ver_projeto", projeto_id=p["id"])
    assert [v["numero"] for v in vp["cenas"][0]["historico"]] == [1, 2]
    assert any(x["id"] == p["id"] for x in _mcp("listar_projetos")["projetos"])
    assert "erro" in _mcp("avaliar_cena", projeto_id=p["id"], cena=1, nota=11, aprovado=True)
    assert "erro" in _mcp("ver_projeto", projeto_id="nao-existe")
    assert "projeto" in _mcp("projeto_de_roteiro", roteiro={
        "titulo": "Do Roteiro", "texto_thumb": "X", "cenas": [
            {"narracao": "Uma baleia nada.", "visual": "Baleia no oceano", "busca_banco": "whale",
             "texto_tela": "", "duracao_s": 1.0}]}, formato="longo", fps=12)
    c = _mcp("cancelar_cena", projeto_id=p["id"], cena=1)
    assert c["cancelado"] is True


def test_mcp_instalar_motor_pede_confirmacao_e_valida():
    pedido = _mcp("instalar_motor", motor="effectcraft")
    assert pedido["precisa_confirmar"] is True and pedido["versao"] == "0.26.0" and pedido["sha256"]
    assert "confirmado=true" in pedido["mensagem"]
    assert "erro" in _mcp("instalar_motor", motor="nao-existe")
    assert "erro" in _mcp("buscar_ativos3d", consulta="rock", tipo="audio")


# ---------- CLI ----------

def test_cli_motores_projeto_e_instalar(midia_falsa, tmp_path):
    out = runner.invoke(app, ["motores", "--json"])
    assert out.exit_code == 0
    dados = json.loads(out.stdout)
    assert "ffmpeg" in dados["prontos"] and len(dados["motores"]) == 8 and "motor_2d_svg" in dados
    texto = runner.invoke(app, ["motores"])
    assert texto.exit_code == 0 and "[ok] ffmpeg" in texto.stdout

    r = runner.invoke(app, ["projeto", "criar", "--titulo", "CLI 6", "--fps", "12", "--largura", "320",
                            "--altura", "180", "--json"])
    assert r.exit_code == 0
    pid = json.loads(r.stdout)["id"]
    assert pid == "cli-6"
    fp = tmp_path / "ficha.json"
    fp.write_text(json.dumps(FICHA), encoding="utf-8")
    assert runner.invoke(app, ["projeto", "dirigir", pid, "1", "--ficha", str(fp), "--json"]).exit_code == 0
    assert runner.invoke(app, ["projeto", "dirigir", pid, "1", "--campos", '{"camera": "close"}', "--json"]).exit_code == 0
    r = runner.invoke(app, ["projeto", "produzir", pid, "1", "--json"])
    assert r.exit_code == 0 and json.loads(r.stdout)["motor"] == "arquivo"
    pv = json.loads(runner.invoke(app, ["projeto", "previa", pid, "1", "--json"]).stdout)
    assert Path(pv["folha"]).is_file()
    r = runner.invoke(app, ["projeto", "avaliar", pid, "1", "--nota", "3", "--reprovado", "--criterios",
                            '{"assunto_visivel": "falha"}', "--json"])
    assert r.exit_code == 0 and json.loads(r.stdout)["status"] == "reprovada"
    r = runner.invoke(app, ["projeto", "reconstruir", pid, "1", "--motivo", "teste", "--json"])
    assert r.exit_code == 0 and json.loads(r.stdout)["nova"]["motor"] == "ffmpeg"
    r = runner.invoke(app, ["projeto", "montar", pid, "--forcar-ffmpeg", "--json"])
    assert r.exit_code == 0 and Path(json.loads(r.stdout)["final"]).is_file()
    r = runner.invoke(app, ["projeto", "ver", pid, "--json"])
    assert r.exit_code == 0 and len(json.loads(r.stdout)["cenas"][0]["historico"]) == 2
    assert runner.invoke(app, ["projeto", "ver", "nao-existe", "--json"]).exit_code == 1
    assert runner.invoke(app, ["projeto", "avaliar", pid, "1", "--nota", "11", "--aprovado", "--json"]).exit_code == 1
    lista = json.loads(runner.invoke(app, ["projeto", "listar", "--json"]).stdout)
    assert any(x["id"] == pid for x in lista)

    pedido = json.loads(runner.invoke(app, ["instalar-motor", "anicraft", "--json"]).stdout)
    assert pedido["precisa_confirmar"] is True and pedido["versao"] == "0.3.0"
    assert runner.invoke(app, ["instalar-motor", "nada", "--json"]).exit_code == 1
    # sem --json e sem --sim, responde ao confirm com "n" e não baixa nada
    recusado = runner.invoke(app, ["instalar-motor", "filmcraft"], input="n\n")
    assert recusado.exit_code == 0 and "--sim" in recusado.stdout


def test_cli_projeto_do_roteiro(tmp_path):
    rot = {"titulo": "Roteiro CLI", "texto_thumb": "X", "cenas": [
        {"narracao": "Uma baleia nada.", "visual": "Baleia no oceano", "busca_banco": "whale",
         "texto_tela": "", "duracao_s": 1.0}]}
    arq = tmp_path / "rot.json"
    arq.write_text(json.dumps(rot), encoding="utf-8")
    r = runner.invoke(app, ["projeto", "do-roteiro", str(arq), "--formato", "longo", "--fps", "12", "--json"])
    assert r.exit_code == 0
    dados = json.loads(r.stdout)
    assert dados["projeto"] == "roteiro-cli" and len(dados["cenas"]) == 1
    assert dados["cenas"][0]["linguagem"] == "arquivo" and dados["cenas"][0]["motor"] == "arquivo"
    assert runner.invoke(app, ["projeto", "do-roteiro", str(tmp_path / "nao.json"), "--json"]).exit_code == 1
