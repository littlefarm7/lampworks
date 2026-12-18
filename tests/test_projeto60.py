"""Testes da direção visual, do projeto audiovisual e da produção por cena (6.0)."""

from __future__ import annotations

import json
import stat
import sys
from pathlib import Path

import pytest
from PIL import Image
from pydantic import ValidationError

from lampworks import direcao_visual, midia_busca, motores, producao_projeto, projeto
from lampworks.direcao_visual import FichaCena
from lampworks.motores.base import ErroMotor


@pytest.fixture
def midia_falsa(tmp_path, monkeypatch):
    img = tmp_path / "cache" / "falsa.jpg"
    img.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (1280, 720), (30, 90, 160)).save(img)
    item = {"fonte": "openverse", "id": "42", "tipo": "imagem", "titulo": "Baleia", "url_arquivo": "http://x",
            "url_pagina": "https://openverse.org/x", "licenca": "cc0", "autor": "Fulano",
            "credito": "Baleia — Fulano (Openverse, CC0)", "precisa_credito": False, "largura": 1280,
            "altura": 720, "duracao_s": None}

    def buscar(consulta, tipo="imagem", **kw):
        return {"consulta": consulta, "tipo": tipo, "resultados": [item] if tipo == "imagem" else [], "erros": {}}

    def baixar(i, cliente=None):
        return {"arquivo": str(img), **{k: i.get(k) for k in ("fonte", "id", "tipo", "titulo", "url_pagina",
                                                              "licenca", "autor", "credito", "precisa_credito")}}

    monkeypatch.setattr(midia_busca, "buscar", buscar)
    monkeypatch.setattr(midia_busca, "baixar", baixar)
    return img


def _ficha_arquivo(**extra) -> FichaCena:
    dados = {"objetivo": "mostrar a baleia", "o_que_ver": "baleia-azul nadando no oceano",
             "linguagem": "arquivo", "busca": "blue whale underwater", "duracao_s": 1.2,
             "dados": {"preferir_video": False}}
    dados.update(extra)
    return FichaCena(**dados)


def _cli_falso(destino: Path, nome: str, corpo_python: str) -> Path:
    destino.mkdir(parents=True, exist_ok=True)
    script = destino / f"{nome}.py"
    script.write_text(corpo_python, encoding="utf-8")
    arq = destino / nome
    arq.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
    arq.chmod(arq.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return arq


# ---------- direção visual ----------

def test_sugerir_escolhe_linguagem_e_motor():
    real = direcao_visual.sugerir(visual="Baleia-azul nadando no oceano com mergulhador",
                                  narracao="A baleia-azul é o maior animal do planeta.",
                                  busca="blue whale underwater", duracao_s=4.5)
    assert (real.linguagem, real.motor, real.plano_b) == ("arquivo", "arquivo", "ffmpeg")
    assert real.busca == "blue whale underwater" and real.duracao_s == 4.5
    dado = direcao_visual.sugerir(visual="Gráfico de barras do crescimento", narracao="Cresceu 37% em 10 anos")
    assert (dado.linguagem, dado.motor, dado.plano_b) == ("motion_graphics", "effectcraft", "hyperframes")
    volume = direcao_visual.sugerir(visual="Corte transversal de um motor a explosão", narracao="Dentro dele...")
    assert (volume.linguagem, volume.motor, volume.plano_b) == ("reconstrucao_3d", "blender", "arquivo")
    anim = direcao_visual.sugerir(visual="Ilustração em cartoon de um gato explicando passo a passo")
    assert (anim.linguagem, anim.motor) == ("animacao_2d", "anicraft")
    sem_busca = direcao_visual.sugerir(visual="Polvo no fundo do mar")
    assert sem_busca.busca  # sempre sugere uma consulta


def test_ficha_preenche_motor_e_plano_b_e_valida_campos():
    f = FichaCena(o_que_ver="x", busca="x")
    assert f.motor == "arquivo" and f.plano_b == "ffmpeg" and f.duracao_s == 4.0
    for ruim in (
        {"linguagem": "arquivo", "motor": "anicraft", "busca": "x"},
        {"linguagem": "arquivo", "motor": "ffmpeg", "plano_b": "ffmpeg", "busca": "x"},
        {"linguagem": "arquivo", "motor": "inexistente", "busca": "x"},
        {"linguagem": "arquivo", "paleta": ["vermelho"], "busca": "x"},
        {"linguagem": "arquivo", "duracao_s": 0, "busca": "x"},
    ):
        with pytest.raises(ValidationError):
            FichaCena(o_que_ver="x", **ruim)


def test_validar_usa_plano_b_quando_motor_falta():
    f = FichaCena(o_que_ver="motor explodindo", linguagem="reconstrucao_3d",
                  dados={"cena_3d": {"ambiente": "estudio"}})
    assert (f.motor, f.plano_b) == ("blender", "arquivo")
    val = direcao_visual.validar(f, disponiveis=["arquivo", "ffmpeg"])
    assert val["ok"] and val["motor"] == "arquivo" and val["usou_plano_b"] is True
    assert any("plano B" in a for a in val["avisos"])
    sem_motor = direcao_visual.validar(f, disponiveis=["ativos3d"])
    assert sem_motor["ok"] is False and "Nenhum motor disponível" in sem_motor["problemas"][0]


def test_validar_arquivo_exige_busca_e_reconstrucao_exige_cena_3d():
    f = FichaCena(o_que_ver="x", linguagem="arquivo", busca="")
    val = direcao_visual.validar(f, disponiveis=["arquivo", "ffmpeg"])
    assert not val["ok"] and "busca" in val["problemas"][0]
    f3 = FichaCena(o_que_ver="x", linguagem="reconstrucao_3d")
    val3 = direcao_visual.validar(f3, disponiveis=["blender", "arquivo", "ffmpeg"])
    assert not val3["ok"] and "cena_3d" in val3["problemas"][0]


def test_guia_tem_regras_e_exemplo():
    g = direcao_visual.guia()
    assert g["linguagens"] == list(direcao_visual.LINGUAGENS)
    assert any("Nunca formas genéricas" in r for r in g["regras"])
    assert g["exemplo"]["motor"] == "arquivo" and g["exemplo"]["plano_b"] == "ffmpeg"


# ---------- projeto audiovisual ----------

def test_projeto_criar_listar_obter_apagar():
    p = projeto.criar("Meu Projeto Legal", formato="short", fps=24)
    assert p.id == "meu-projeto-legal" and (p.largura, p.altura, p.fps) == (1080, 1920, 24)
    assert (p.pasta / "projeto.json").is_file()
    p2 = projeto.criar("Meu Projeto Legal")
    assert p2.id == "meu-projeto-legal-2"
    assert {x.id for x in projeto.listar()} >= {p.id, p2.id}
    assert projeto.obter(p.id).titulo == "Meu Projeto Legal"
    assert projeto.obter("../fora") is None and projeto.obter("nao-existe") is None
    with pytest.raises(ValueError):
        projeto.criar("x", formato="quadrado")
    assert projeto.apagar(p2.id) is True and projeto.obter(p2.id) is None


def test_salvar_ficha_e_versoes_sem_apagar_anteriores():
    p = projeto.criar("Versões")
    f = _ficha_arquivo()
    p.salvar_ficha(1, f)
    assert p.ficha(1)["motor"] == "arquivo"
    v1 = p.nova_versao(1, f, motor="arquivo")
    v2 = p.nova_versao(1, f, motor="ffmpeg", motivo="teste")
    assert (v1["numero"], v2["numero"]) == (1, 2)
    assert p.versao(1)["numero"] == 2
    assert len(p.versoes(1)) == 2
    assert (p.versao_dir(1, 1)).is_dir() and (p.versao_dir(1, 1) / "ficha.json").is_file()
    p.atualizar_versao(1, 1, nota=7, aprovada=True, status="aprovada")
    assert p.versoes(1)[0]["nota"] == 7
    assert p.versoes(1)[1]["status"] == "produzindo"
    with pytest.raises(ValueError):
        p.atualizar_versao(1, 99, status="erro")
    r = p.resumo()
    assert r["cenas"][0]["n"] == 1 and r["cenas"][0]["versoes"] == 2 and r["cenas"][0]["nota"] == 7


# ---------- produção por cena ----------

def test_fluxo_completo_arquivo_ate_montagem(midia_falsa):
    p = projeto.criar("Baleias", formato="longo", fps=12, largura=320, altura=180)
    f = _ficha_arquivo(duracao_s=1.0)
    d = producao_projeto.dirigir_cena(p.id, 1, f.model_dump())
    assert d["motor_efetivo"] == "arquivo" and d["validacao"]["ok"]
    assert p.ficha(1)["linguagem"] == "arquivo"

    r = producao_projeto.produzir_cena(p.id, 1)
    p = projeto.exigir(p.id)
    assert r["versao"] == 1 and r["motor"] == "arquivo" and r["plano_b"] is False
    assert Path(r["render"]).is_file() and Path(r["folha"]).is_file() and Path(r["previa"]).is_file()
    assert r["info"]["credito"]["licenca"] == "cc0"
    cena_dir = p.cena_dir(1)
    assert (cena_dir / "assets" / "LICENCAS.json").is_file()
    assert (cena_dir / "assets" / "cena_01_midia.jpg").is_file()
    assert (cena_dir / "assets" / "cena_01_midia.json").is_file()

    pv = producao_projeto.previa_cena(p.id, 1)
    assert Path(pv["previa"]).is_file() and Path(pv["folha"]).is_file()
    assert pv["criterios"] == list(producao_projeto.CRITERIOS_QA)
    assert len(pv["quadros"]) == 6

    av = producao_projeto.avaliar_cena(p.id, 1, 4, False, problemas=["imagem escura"],
                                       criterios={"assunto_visivel": "ok", "variedade": "falha"})
    assert av["status"] == "reprovada" and av["nota"] == 4 and av["aprovado"] is False
    assert (p.versao_dir(1, 1) / "avaliacao.json").is_file()

    rec = producao_projeto.reconstruir_cena(p.id, 1, motivo="teste de reconstrução")
    p = projeto.exigir(p.id)
    assert rec["anterior"] == {"versao": 1, "motor": "arquivo", "nota": 4}
    assert rec["nova"]["versao"] == 2 and rec["nova"]["motor"] == "ffmpeg"
    assert Path(rec["nova"]["render"]).is_file()
    assert len(rec["comparacao"]) == 2
    # a versão 1 continua lá, com o render e a avaliação
    assert (p.versao_dir(1, 1) / "render.mp4").is_file()
    assert json.loads((p.versao_dir(1, 1) / "avaliacao.json").read_text())["nota"] == 4
    assert p.ficha(1)["motor"] == "ffmpeg" and p.ficha(1)["plano_b"] == "arquivo"

    av2 = producao_projeto.avaliar_cena(p.id, 1, 9, True, criterios={"assunto_visivel": "ok"})
    assert av2["status"] == "aprovada" and av2["proximo"] == "montar_no_filmcraft"

    m = producao_projeto.montar(p.id, forcar_ffmpeg=True)
    assert m["motor"] == "ffmpeg" and Path(m["final"]).is_file() and Path(m["final"]).stat().st_size > 500
    assert (p.pasta / "final.json").is_file() and (p.pasta / "montagem.json").is_file()
    d = json.loads((p.pasta / "final.json").read_text())
    assert d["cenas"][0]["versao"] == 2 and d["saida"] == "final.mp4"
    p = projeto.exigir(p.id)
    assert p.resumo()["final"]["motor"] == "ffmpeg"


def test_produzir_sem_ficha_e_ficha_invalida():
    p = projeto.criar("Sem ficha")
    with pytest.raises(ValueError, match="sem ficha"):
        producao_projeto.produzir_cena(p.id, 1)
    with pytest.raises(ValueError, match="Ficha recusada"):
        producao_projeto.dirigir_cena(p.id, 1, {"o_que_ver": "x", "linguagem": "arquivo", "busca": ""})
    with pytest.raises(ValueError, match="Ficha recusada"):
        producao_projeto.dirigir_cena(p.id, 1, {"o_que_ver": "x", "linguagem": "arquivo", "motor": "anicraft",
                                                "busca": "x"})
    producao_projeto.dirigir_cena(p.id, 1, _ficha_arquivo().model_dump())
    assert p.ficha(1)["motor"] == "arquivo"
    # atualizar parcialmente pelos campos
    d = producao_projeto.dirigir_cena(p.id, 1, camera="close")
    assert d["ficha"]["camera"] == "close" and d["ficha"]["busca"] == "blue whale underwater"


def test_avaliar_erros_de_nota_e_criterio():
    p = projeto.criar("QA")
    producao_projeto.dirigir_cena(p.id, 1, _ficha_arquivo(dados={"midia": "x.jpg"}).model_dump())
    with pytest.raises(ValueError, match="não foi produzida"):
        producao_projeto.avaliar_cena(p.id, 1, 8, True)
    with pytest.raises(ValueError):
        producao_projeto.previa_cena(p.id, 1)


def test_sem_midia_cai_no_plano_b_e_falha_total_marca_erro(monkeypatch):
    monkeypatch.setattr(midia_busca, "buscar", lambda c, tipo="imagem", **kw: {
        "consulta": c, "tipo": tipo, "resultados": [], "erros": {"openverse": "vazio"}})
    p = projeto.criar("Falha", fps=12, largura=320, altura=180)
    producao_projeto.dirigir_cena(p.id, 1, _ficha_arquivo(duracao_s=0.6).model_dump())
    r = producao_projeto.produzir_cena(p.id, 1)
    assert r["motor"] == "ffmpeg" and r["plano_b"] is True
    assert r["tentativas"][0]["motor"] == "arquivo" and r["tentativas"][0]["ok"] is False
    assert any(t["ok"] for t in r["tentativas"])
    p = projeto.exigir(p.id)
    assert p.versao(1)["status"] == "produzida" and p.versoes(1)[0]["motor"] == "ffmpeg"

    # agora o FFmpeg também falha: todas as tentativas falham e a versão fica marcada com erro
    p2 = projeto.criar("Falha total", fps=12, largura=320, altura=180)
    producao_projeto.dirigir_cena(p2.id, 1, _ficha_arquivo(duracao_s=0.6).model_dump())
    quebrado = lambda *a, **k: (_ for _ in ()).throw(ErroMotor("FFmpeg simulado quebrado"))  # noqa: E731
    monkeypatch.setitem(producao_projeto._PRODUZIR, "ffmpeg", quebrado)
    with pytest.raises(ErroMotor, match="Não consegui produzir"):
        producao_projeto.produzir_cena(p2.id, 1)
    p2 = projeto.exigir(p2.id)
    v = p2.versao(1)
    assert v["status"] == "erro" and "nenhuma mídia" in v["erro"] and "quebrado" in v["erro"]
    assert (p2.versao_dir(1, 1) / "resultado.json").is_file()


def test_plano_b_automatico_quando_blender_falta(midia_falsa):
    p = projeto.criar("Plano B", fps=12, largura=320, altura=180)
    f = FichaCena(o_que_ver="motor 3D explodindo", objetivo="mostrar o motor", linguagem="reconstrucao_3d",
                  busca="engine", duracao_s=0.8, dados={"cena_3d": {"ambiente": "estudio"}, "preferir_video": False})
    producao_projeto.dirigir_cena(p.id, 1, f.model_dump())
    if "blender" in motores.disponiveis():
        pytest.skip("Blender instalado nesta máquina: o caminho do plano B não é exercitado")
    r = producao_projeto.produzir_cena(p.id, 1)
    assert r["motor"] == "arquivo" and r["motor_pedido"] == "blender" and r["plano_b"] is True
    assert r["tentativas"][0]["motor"] == "arquivo" and r["tentativas"][0]["ok"] is True
    assert Path(r["render"]).is_file()
    assert projeto.exigir(p.id).ficha(1)["motor"] == "blender"


def test_proximo_motor_troca_de_tecnica():
    f = _ficha_arquivo()
    assert producao_projeto._proximo_motor(f, ["arquivo", "ffmpeg"]) == ("ffmpeg", "arquivo")
    f2 = FichaCena(o_que_ver="x", linguagem="arquivo", motor="ffmpeg", plano_b="arquivo", busca="x")
    assert producao_projeto._proximo_motor(f2, ["arquivo", "ffmpeg"]) == ("arquivo", "arquivo")
    assert producao_projeto._proximo_motor(f2, ["arquivo", "ffmpeg", "blender"]) == ("blender", "reconstrucao_3d")
    assert producao_projeto._proximo_motor(f2, ["ffmpeg", "effectcraft"]) == ("effectcraft", "motion_graphics")


def test_reconstruir_com_linguagem_e_motor_escolhidos(midia_falsa):
    p = projeto.criar("Reconstruir", fps=12, largura=320, altura=180)
    producao_projeto.dirigir_cena(p.id, 1, _ficha_arquivo(duracao_s=0.6).model_dump())
    producao_projeto.produzir_cena(p.id, 1)
    # linguagem motion_graphics sem EffectCraft/HyperFrames instalados cai no FFmpeg (cartão)
    rec = producao_projeto.reconstruir_cena(p.id, 1, linguagem="motion_graphics", motivo="virou gráfico")
    p = projeto.exigir(p.id)
    nova = p.ficha(1)
    assert nova["linguagem"] == "motion_graphics" and nova["motor"] == "ffmpeg"
    assert rec["nova"]["versao"] == 2 and Path(rec["nova"]["render"]).is_file()
    with pytest.raises(ValueError):
        producao_projeto.reconstruir_cena(p.id, 1, linguagem="quadrado")


def test_produzir_tudo_e_cancelar_cena(midia_falsa):
    p = projeto.criar("Tudo", fps=12, largura=320, altura=180)
    producao_projeto.dirigir_cena(p.id, 1, _ficha_arquivo(duracao_s=0.5).model_dump())
    producao_projeto.dirigir_cena(p.id, 2, _ficha_arquivo(duracao_s=0.5).model_dump())
    r = producao_projeto.produzir_tudo(p.id)
    assert len(r["produzidas"]) == 2 and not r["erros"]
    p = projeto.exigir(p.id)
    p.atualizar_versao(1, 1, aprovada=True, nota=9, status="aprovada")
    r2 = producao_projeto.produzir_tudo(p.id)
    assert any(x["cena"] == 1 and x["motivo"] == "já aprovada" for x in r2["puladas"])
    c = producao_projeto.cancelar_cena(p.id, 2)
    assert c["cancelado"] is True
    assert (p.cena_dir(2) / "motor" / "cancelar.flag").exists()


def test_montar_usa_filmcraft_quando_instalado(tmp_path, monkeypatch):
    fake = _cli_falso(tmp_path / "bin", "filmcraft-cli", """
import json, sys, pathlib
args = sys.argv[1:]
if "--version" in args: print("filmcraft-cli 0.21.1"); sys.exit(0)
if "import" in args: print(json.dumps({"importados": 1})); sys.exit(0)
if "run" in args:
    for i, l in enumerate(sys.stdin.read().splitlines()):
        d = json.loads(l)
        print(json.dumps({"line": i, "id": d["id"], "ok": True, "result": {}}))
    sys.exit(0)
if "export" in args:
    pathlib.Path(args[args.index("export") + 1]).write_bytes(b"VIDEO-FALSO-FILMCRAFT")
    print(json.dumps({"ok": True})); sys.exit(0)
sys.exit(0)
""")
    monkeypatch.setenv("LAMPWORKS_FILMCRAFT_CLI", str(fake))
    p = projeto.criar("Montagem FC", fps=12, largura=320, altura=180)
    img = p.cena_dir(1) / "assets" / "foto.jpg"
    img.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (320, 180), (60, 60, 60)).save(img)
    f = FichaCena(o_que_ver="foto", linguagem="arquivo", motor="ffmpeg", plano_b="arquivo", busca="x",
                  duracao_s=0.6, dados={"midia": "assets/foto.jpg"})
    producao_projeto.dirigir_cena(p.id, 1, f.model_dump())
    r = producao_projeto.produzir_cena(p.id, 1)
    assert r["motor"] == "ffmpeg" and Path(r["render"]).is_file()
    m = producao_projeto.montar(p.id)
    assert m["motor"] == "filmcraft" and m["erro_filmcraft"] is None
    assert (p.pasta / "montagem.fcproj").is_file()
    assert Path(m["final"]).read_bytes() == b"VIDEO-FALSO-FILMCRAFT"
    assert json.loads((p.pasta / "montagem.json").read_text())["motor"] == "filmcraft"
    log = (p.pasta / "motor" / "operacoes.jsonl").read_text(encoding="utf-8")
    assert '"importar"' in log and '"executar"' in log and '"exportar"' in log


def test_montar_sem_cenas_produzidas_erro():
    p = projeto.criar("Vazio")
    with pytest.raises(ValueError, match="Nenhuma cena produzida"):
        producao_projeto.montar(p.id)


def test_roteiro_tem_direcao_visual_e_vira_projeto(midia_falsa):
    from lampworks.producao import roteiro as mod_roteiro

    base = {"titulo": "Polvos", "texto_thumb": "3 CORAÇÕES", "cenas": [
        {"narracao": "Você sabia que o polvo tem três corações?", "visual": "Polvo nadando no fundo do mar",
         "busca_banco": "octopus underwater", "texto_tela": "3 corações", "duracao_s": 1.0},
        {"narracao": "Cada braço sente o gosto do que toca.", "visual": "Gráfico de barras dos braços",
         "busca_banco": "octopus arm", "texto_tela": "", "duracao_s": 1.0,
         "direcao": {"objetivo": "mostrar os braços", "o_que_ver": "tentáculos do polvo",
                     "linguagem": "arquivo", "motor": "arquivo", "plano_b": "ffmpeg",
                     "busca": "octopus tentacles", "duracao_s": 1.0}},
    ]}
    rot = mod_roteiro.Roteiro.model_validate(base)
    assert rot.cenas[1].direcao.motor == "arquivo" and rot.cenas[0].direcao is None
    r = producao_projeto.projeto_de_roteiro(rot, formato="longo", fps=12, largura=320, altura=180)
    assert len(r["cenas"]) == 2 and not r["erros"]
    p = projeto.exigir(r["projeto"])
    assert p.ficha(1)["linguagem"] == "arquivo" and p.ficha(1)["busca"] == "octopus underwater"
    assert p.ficha(2)["busca"] == "octopus tentacles"
    # instruções para o agente trazem a direção visual e mantêm o formato legado
    m = __import__("lampworks.moldes", fromlist=["x"]).padrao("Canal")
    inst = mod_roteiro.instrucoes(m, "Polvos")
    assert "regras" in inst["direcao_visual"] and "direcao" in str(inst["formato_roteiro"])
    assert inst["arte"]["legado"].startswith("Formato 5.x")
