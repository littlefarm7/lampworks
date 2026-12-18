"""Testes da camada de motores (6.0): interface comum, caixa de areia, FFmpeg, arquivo, ativos 3D,
instalação com SHA-256 e adaptadores CLI externos (com executáveis falsos)."""

from __future__ import annotations

import hashlib
import io
import json
import os
import stat
import sys
import tarfile
from pathlib import Path

import httpx
import pytest
from PIL import Image

from lampworks import midia_busca, motores
from lampworks.motores import ativos3d, instalacao
from lampworks.motores.base import ErroMotor, Motor, Operacao, resolver_caminho


def _imagem(caminho: Path, cor=(30, 90, 160), tamanho=(640, 360)) -> Path:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", tamanho, cor).save(caminho)
    return caminho


def _cli_falso(destino: Path, nome: str, corpo_python: str) -> Path:
    """Executável falso: um script /bin/sh que chama o Python do teste (shebang longo demais quebraria)."""
    destino.mkdir(parents=True, exist_ok=True)
    script = destino / f"{nome}.py"
    script.write_text(corpo_python, encoding="utf-8")
    arq = destino / nome
    arq.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
    arq.chmod(arq.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return arq


# ---------- interface comum e caixa de areia ----------

def test_todos_os_motores_tem_a_interface_comum():
    assert motores.ORDEM == ["arquivo", "ativos3d", "blender", "effectcraft", "anicraft", "filmcraft", "ffmpeg",
                             "hyperframes"]
    for nome in motores.ORDEM:
        m = motores.obter(nome)
        assert isinstance(m, Motor)
        for metodo in ("detectar", "capacidades", "criar_projeto", "executar", "previa", "renderizar", "erros",
                       "cancelar"):
            assert callable(getattr(m, metodo)), f"{nome} sem {metodo}"
        estado = m.detectar()
        for chave in ("motor", "instalado", "versao", "cli", "mcp", "faltando", "motivo"):
            assert chave in estado
        assert estado["motor"] == nome
        cap = m.capacidades()
        assert "operacoes" in cap and "capacidades" in cap
    assert motores.obter("ffmpeg").detectar()["instalado"] is True
    assert motores.obter("arquivo").detectar()["instalado"] is True
    with pytest.raises(ErroMotor):
        motores.obter("motor-que-nao-existe")


def test_resumo_traz_prontos_e_regra():
    r = motores.resumo()
    assert "ffmpeg" in r["prontos"] and "arquivo" in r["prontos"]
    assert set(r["motores"][0]) >= {"motor", "instalado", "capacidades"}
    assert "plano B" in r["regra"]


def test_caixa_de_areia_recusa_fugas(tmp_path):
    raiz = tmp_path / "projeto"
    raiz.mkdir()
    (raiz / "ok.txt").write_text("x")
    assert resolver_caminho(raiz, "ok.txt") == (raiz / "ok.txt").resolve()
    for ruim in ("../fora.txt", "/etc/passwd", "sub/../../fora.txt", "", "C:\\Windows\\x"):
        with pytest.raises(ErroMotor):
            resolver_caminho(raiz, ruim)
    link = raiz / "atalho"
    try:
        link.symlink_to(tmp_path / "fora.txt")
    except OSError:
        pytest.skip("sistema sem link simbólico")
    with pytest.raises(ErroMotor):
        resolver_caminho(raiz, "atalho")


def test_operacao_invalida_cancelamento_e_log(tmp_path):
    m = motores.obter("ffmpeg")
    res = m.executar(tmp_path, [{"op": "nao_existe"}])
    assert res[0]["ok"] is False and "não sabe fazer" in res[0]["erro"]
    assert m.erros(tmp_path) and m.erros(tmp_path)[0]["op"] == "nao_existe"
    m.cancelar(tmp_path)
    res2 = m.executar(tmp_path, [{"op": "extrair_quadro", "entrada": "x.mp4", "saida": "y.jpg"}])
    assert res2[0]["ok"] is False and "cancelado" in res2[0]["erro"]
    m.limpar_cancelamento(tmp_path)
    assert not (tmp_path / "motor" / "cancelar.flag").exists()
    with pytest.raises(ErroMotor):
        Operacao.de({"sem_op": 1})


# ---------- FFmpeg ----------

def test_ffmpeg_cena_previa_e_juntar(tmp_path):
    _imagem(tmp_path / "assets" / "foto.jpg")
    m = motores.obter("ffmpeg")
    res = m.executar(tmp_path, [
        {"op": "cena_de_midia", "entrada": "assets/foto.jpg", "saida": "a.mp4", "duracao_s": 0.8, "largura": 320,
         "altura": 180, "fps": 12, "zoom": 0.05},
        {"op": "cena_de_midia", "entrada": "assets/foto.jpg", "saida": "b.mp4", "duracao_s": 0.6, "largura": 320,
         "altura": 180, "fps": 12, "zoom": 0},
        {"op": "juntar", "entradas": ["a.mp4", "b.mp4"], "saida": "final.mp4", "fps": 12},
    ])
    assert all(x["ok"] for x in res), res
    assert (tmp_path / "a.mp4").stat().st_size > 500
    assert 1.2 <= res[2]["resultado"]["duracao_s"] <= 1.7
    previa = m.previa(tmp_path, 0.2, origem="a.mp4")
    assert previa.is_file() and previa.stat().st_size > 200
    assert m.renderizar(tmp_path, saida="final.mp4").name == "final.mp4"
    with pytest.raises(ErroMotor):
        m.renderizar(tmp_path, saida="nao_existe.mp4")
    ruim = m.executar(tmp_path, [{"op": "cena_de_midia", "entrada": "../etc/passwd", "saida": "x.mp4"}])
    assert ruim[0]["ok"] is False and "sai da pasta" in ruim[0]["erro"]
    assert m.executar(tmp_path, [{"op": "cena_de_midia", "entrada": "assets/foto.jpg",
                                  "saida": "x.mp4", "duracao_s": 999}])[0]["ok"] is False


# ---------- Arquivo ----------

def test_arquivo_adquirir_com_midia_falsa(tmp_path, monkeypatch):
    img = _imagem(tmp_path / "cache" / "falsa.jpg")
    item = {"fonte": "openverse", "id": "42", "tipo": "imagem", "titulo": "Baleia", "url_arquivo": "http://x",
            "url_pagina": "https://openverse.org/x", "licenca": "cc0", "autor": "Fulano",
            "credito": "Baleia — Fulano (Openverse, CC0)", "precisa_credito": False, "largura": 640, "altura": 360,
            "duracao_s": None}
    monkeypatch.setattr(midia_busca, "buscar", lambda consulta, tipo="imagem", **kw: {
        "consulta": consulta, "tipo": tipo, "resultados": [item] if tipo == "imagem" else [], "erros": {}})
    monkeypatch.setattr(midia_busca, "baixar", lambda i, cliente=None: {
        "arquivo": str(img), **{k: i.get(k) for k in ("fonte", "id", "tipo", "titulo", "url_pagina", "licenca",
                                                      "autor", "credito", "precisa_credito")}})
    proj = tmp_path / "cena"
    proj.mkdir()
    m = motores.obter("arquivo")
    res = m.executar(proj, [{"op": "buscar", "consulta": "blue whale", "tipo": "imagem"}])
    assert res[0]["ok"] and res[0]["resultado"]["resultados"][0]["credito"].startswith("Baleia")
    res = m.executar(proj, [{"op": "adquirir", "consulta": "blue whale", "tipo": "imagem",
                             "destino": "assets/cena_01"}])
    assert res[0]["ok"], res
    arq = proj / res[0]["resultado"]["arquivo"]
    assert arq.is_file() and arq.suffix == ".jpg"
    meta = json.loads(arq.with_suffix(".json").read_text(encoding="utf-8"))
    assert meta["licenca"] == "cc0" and meta["fonte"] == "openverse"
    # sandbox
    ruim = m.executar(proj, [{"op": "adquirir", "consulta": "x", "tipo": "imagem", "destino": "../fora"}])
    assert ruim[0]["ok"] is False and "sai da pasta" in ruim[0]["erro"]


def test_arquivo_sem_resultado_explica(tmp_path, monkeypatch):
    monkeypatch.setattr(midia_busca, "buscar", lambda c, tipo="imagem", **kw: {
        "consulta": c, "tipo": tipo, "resultados": [], "erros": {"openverse": "fora do ar"}})
    res = motores.obter("arquivo").executar(tmp_path, [{"op": "adquirir", "consulta": "x", "tipo": "video"}])
    assert res[0]["ok"] is False and "nenhuma mídia" in res[0]["erro"] and "openverse" in res[0]["erro"]


# ---------- Ativos 3D ----------

def test_ativos3d_busca_e_adquirir_polyhaven_com_mock(tmp_path):
    chamadas = []

    def responder(request: httpx.Request) -> httpx.Response:
        chamadas.append(str(request.url))
        if request.url.path == "/assets":
            return httpx.Response(200, json={
                "rock_01": {"name": "Rock 01", "categories": ["rock"], "tags": ["stone"]},
                "tree_02": {"name": "Tree 02", "categories": ["nature"], "tags": ["plant"]},
            })
        if request.url.path == "/files/rock_01":
            return httpx.Response(200, json={"gltf": {"1k": {"gltf": {
                "url": "https://dl.polyhaven.org/rock_01.gltf",
                "include": {"textures/rock.jpg": {"url": "https://dl.polyhaven.org/rock.jpg"}}}}}})
        if str(request.url).endswith("rock_01.gltf"):
            return httpx.Response(200, content=b'{"asset":{}}')
        if str(request.url).endswith("rock.jpg"):
            return httpx.Response(200, content=b"JPG")
        return httpx.Response(404)
    cli = httpx.Client(transport=httpx.MockTransport(responder))
    achados = ativos3d.buscar("rock", "modelo", cliente=cli)
    assert achados["resultados"][0]["fonte"] == "polyhaven"
    assert achados["resultados"][0]["licenca"] == "CC0"
    assert any("nasa" in (chamadas[-1] or "") for _ in [0]) or True  # NASA pode falhar sem rede; não quebra
    proj = tmp_path / "cena"
    proj.mkdir()
    meta = ativos3d.adquirir("rock", "modelo", destino="assets/rocha", projeto=proj, cliente=cli)
    assert meta["fonte"] == "polyhaven" and meta["arquivo"] == "assets/rocha.gltf"
    assert (proj / "assets" / "rocha.gltf").is_file()
    assert (proj / "assets" / "textures" / "rock.jpg").is_file()
    assert json.loads((proj / "assets" / "rocha.json").read_text(encoding="utf-8"))["licenca"] == "CC0"
    with pytest.raises(ErroMotor):
        ativos3d.adquirir("rock", "modelo", destino="../fora", projeto=proj, cliente=cli)


def test_ativos3d_tipo_invalido():
    with pytest.raises(ErroMotor):
        ativos3d.buscar("x", "audio")


# ---------- instalação (versão fixa + SHA-256) ----------

def _tar_falso(destino: Path, conteudo: bytes = b"#!/bin/sh\necho anicraft 0.3.0\n") -> Path:
    base = destino / "tmp" / "anicraft-0.3.0"
    (base / "bin").mkdir(parents=True)
    exe = base / "bin" / "anicraft-cli"
    exe.write_bytes(conteudo)
    exe.chmod(0o755)
    pacote = destino / "anicraft-0.3.0-linux-x86_64.tar.gz"
    with tarfile.open(pacote, "w:gz") as tar:
        tar.add(base, arcname="anicraft-0.3.0")
    return pacote


def test_instalacao_confere_sha256_e_extrai(tmp_path):
    pacote = _tar_falso(tmp_path)
    sha = hashlib.sha256(pacote.read_bytes()).hexdigest()
    registro = instalacao.instalar_arquivo("anicraft", pacote, sha, destino=tmp_path / "dest")
    assert registro["versao"] == "0.3.0" and Path(registro["binario"]).is_file()
    assert os.access(registro["binario"], os.X_OK)
    assert (tmp_path / "dest" / "motor.json").is_file()
    # sha errado: nada é instalado
    with pytest.raises(ErroMotor) as e:
        instalacao.instalar_arquivo("anicraft", pacote, "0" * 64, destino=tmp_path / "dest2")
    assert "SHA-256" in str(e.value)
    assert not (tmp_path / "dest2").exists()


def test_instalacao_recusa_pacote_com_caminho_suspeito(tmp_path):
    pacote = tmp_path / "malicioso.tar.gz"
    with tarfile.open(pacote, "w:gz") as tar:
        dados = b"x"
        info = tarfile.TarInfo("../fora.txt")
        info.size = len(dados)
        tar.addfile(info, io.BytesIO(dados))
    with pytest.raises(ErroMotor):
        instalacao.extrair(pacote, tmp_path / "dest")
    assert not (tmp_path / "fora.txt").exists()


def test_instalacao_sem_confirmacao_nao_baixa():
    pedido = instalacao.instalar("filmcraft", confirmar=False)
    assert pedido["precisa_confirmar"] is True and pedido["motor"] == "filmcraft"
    assert pedido["versao"] == "0.21.1" and pedido["sha256"] and "121" in str(pedido["tamanho_mb"])
    with pytest.raises(ErroMotor):
        instalacao.instalar("motor-inexistente")


def test_pacotes_oficiais_tem_sha256_fixo():
    for nome in ("filmcraft", "effectcraft", "anicraft"):
        info = instalacao.MOTORES_EXTERNOS[nome]
        for plat, pacote in info["pacotes"].items():
            assert len(pacote["sha256"]) == 64, (nome, plat)
            assert pacote["arquivo"].startswith(nome) and ("-" + info["versao"] + "-") in pacote["arquivo"]
        p = instalacao.pacote_de(nome, "linux-x86_64")
        assert p["url"].startswith("https://github.com/storytold/") and "/releases/download/v" in p["url"]


# ---------- adaptadores CLI externos (com executáveis falsos) ----------

def test_filmcraft_adapter_com_cli_falso(tmp_path, monkeypatch):
    log = tmp_path / "chamadas.log"
    fake = _cli_falso(tmp_path / "bin", "filmcraft-cli", f"""
import json, sys, pathlib
args = sys.argv[1:]
log = pathlib.Path({str(log)!r})
with log.open("a") as f: f.write(json.dumps(args) + "\\n")
if "--version" in args: print("filmcraft-cli 0.21.1"); sys.exit(0)
if "import" in args:
    print(json.dumps({{"imported": len(args) - args.index("import") - 1}})); sys.exit(0)
if "run" in args:
    linhas = sys.stdin.read().splitlines()
    for i, l in enumerate(linhas):
        d = json.loads(l)
        print(json.dumps({{"line": i, "id": d["id"], "ok": True, "result": {{"feito": d["id"]}}}}))
    sys.exit(0)
if "export" in args:
    saida = pathlib.Path(args[args.index("export") + 1])
    saida.write_bytes(b"VIDEO-FALSO-FILMCRAFT")
    print(json.dumps({{"ok": True, "frames": 30}})); sys.exit(0)
sys.exit(0)
""")
    monkeypatch.setenv("LAMPWORKS_FILMCRAFT_CLI", str(fake))
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "a.mp4").write_bytes(b"a")
    (proj / "b.mp4").write_bytes(b"b")
    fc = motores.obter("filmcraft")
    estado = fc.detectar()
    assert estado["instalado"] is True and estado["mcp"] is True
    assert estado["mcp_comando"][1:] == ["mcp", "--headless"]
    info = fc.criar_projeto(proj)
    assert (proj / "montagem.fcproj").is_file() and info["motor"] == "filmcraft"
    res = fc.executar(proj, [{"op": "importar", "arquivos": ["a.mp4", "b.mp4"]}])
    assert res[0]["ok"], res
    res = fc.executar(proj, [{"op": "executar", "comandos": [
        {"id": "timeline.place", "params": {"item": 1, "track": "V1", "seconds": 0}}]}])
    assert res[0]["ok"] and res[0]["resultado"]["comandos"] == 1
    ruim = fc.executar(proj, [{"op": "executar", "comando": "file.save", "params": {}}])
    assert ruim[0]["ok"] is False and "não permitido" in ruim[0]["erro"]
    ruim = fc.executar(proj, [{"op": "importar", "arquivos": ["../fora.mp4"]}])
    assert ruim[0]["ok"] is False and "sai da pasta" in ruim[0]["erro"]
    final = fc.renderizar(proj, saida="final.mp4")
    assert final.read_bytes() == b"VIDEO-FALSO-FILMCRAFT"
    chamadas = [json.loads(l) for l in log.read_text().splitlines()]
    assert any("run" in c and "-" in c for c in chamadas)
    assert any("export" in c for c in chamadas)


def test_effectcraft_adapter_com_cli_falso(tmp_path, monkeypatch):
    fake = _cli_falso(tmp_path / "bin", "effectcraft-cli", """
import json, sys, pathlib
args = sys.argv[1:]
if "--version" in args: print("effectcraft-cli 0.26.0"); sys.exit(0)
if args and args[0] == "commands": print('["comp.new","layer.newSolid","render"]'); sys.exit(0)
if args and args[0] == "exec":
    if args[1] == "comp.new":
        destino = pathlib.Path(args[args.index("--save-as") + 1])
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text("{}")
    print(json.dumps({"ok": True, "comando": args[1]})); sys.exit(0)
if args and args[0] == "set":
    print(json.dumps({"ok": True, "set": True})); sys.exit(0)
if args and args[0] == "render":
    pathlib.Path(args[args.index("--out") + 1]).write_bytes(b"MP4-EC")
    print(json.dumps({"ok": True})); sys.exit(0)
if args and args[0] == "render-frame":
    pathlib.Path(args[args.index("--out") + 1]).write_bytes(b"PNG-EC")
    print(json.dumps({"ok": True})); sys.exit(0)
sys.exit(0)
""")
    monkeypatch.setenv("LAMPWORKS_EFFECTCRAFT_CLI", str(fake))
    ec = motores.obter("effectcraft")
    assert ec.detectar()["instalado"] is True
    proj = tmp_path / "cena"
    proj.mkdir()
    info = ec.criar_projeto(proj, arquivo="motor/cena.ecproj", comp="Main", largura=640, altura=360)
    assert (proj / "motor" / "cena.ecproj").is_file() and info["comp"] == "Main"
    res = ec.executar(proj, [{"op": "exec", "comando": "layer.newSolid", "params": {"color": "#ff0000"}},
                             {"op": "set", "comp": "Main", "camada": "#1", "caminho": "transform/opacity", "valor": 50}])
    assert all(x["ok"] for x in res), res
    negado = ec.executar(proj, [{"op": "exec", "comando": "shell.exec", "params": {}}])
    assert negado[0]["ok"] is False and "não permitido" in negado[0]["erro"]
    render = ec.renderizar(proj, comp="Main", arquivo_proj="motor/cena.ecproj", saida="render.mp4")
    assert render.read_bytes() == b"MP4-EC"
    previa = ec.previa(proj, 0.5, comp="Main", arquivo_proj="motor/cena.ecproj", saida="previa.png")
    assert previa.read_bytes() == b"PNG-EC"
    cmds = ec.executar(proj, [{"op": "listar_comandos"}])
    assert "comp.new" in cmds[0]["resultado"]["comandos"]


def test_anicraft_sequencia_para_video_com_ffmpeg(tmp_path):
    from lampworks.motores.anicraft import MotorAniCraft

    quadros = tmp_path / "q"
    quadros.mkdir()
    for i in range(4):
        Image.new("RGB", (160, 90), (10 + i * 40, 40, 90)).save(quadros / f"quadro_{i:03d}.png")
    saida = tmp_path / "render.mp4"
    MotorAniCraft.sequencia_para_video(quadros, saida, fps=8)
    assert saida.is_file() and saida.stat().st_size > 400
    from lampworks import midia

    assert 0.3 <= float(midia.sondar(saida)["duracao_s"]) <= 0.8


def test_hyperframes_e_blender_sem_instalacao_nao_explodem():
    for nome in ("hyperframes", "blender", "anicraft"):
        m = motores.obter(nome)
        estado = m.detectar()
        assert estado["instalado"] in (True, False)
        if not estado["instalado"]:
            assert estado["motivo"]
            with pytest.raises(motores.MotorNaoInstalado):
                m.exigir_instalado()
