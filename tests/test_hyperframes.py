"""HyperFrames local: sem login, sem nuvem, sem internet no projeto."""
import os
import shutil
from pathlib import Path

import pytest

from lampworks import hyperframes as hf

INSTALADO = os.environ.get("LAMPWORKS_TESTE_HYPERFRAMES")  # pasta com node_modules/hyperframes já instalado


def test_comandos_de_conta_e_nuvem_sao_bloqueados(tmp_path):
    for cmd in ("auth", "cloud", "share", "publish", "usage", "billing", "events", "telemetry", "lambda"):
        with pytest.raises(hf.ErroHyperFrames, match="não é usado|não liberado"):
            hf.executar([cmd, "login"], tmp_path)
    with pytest.raises(hf.ErroHyperFrames):
        hf.executar(["snapshot", "--describe"], tmp_path)


def test_ambiente_sem_chaves_e_sem_telemetria(monkeypatch):
    monkeypatch.setenv("HEYGEN_API_KEY", "segredo")
    monkeypatch.setenv("HYPERFRAMES_API_KEY", "segredo")
    env = hf.ambiente()
    assert "HEYGEN_API_KEY" not in env and "HYPERFRAMES_API_KEY" not in env
    assert env["HYPERFRAMES_NO_TELEMETRY"] == "1" and env["DO_NOT_TRACK"] == "1"
    assert env["HYPERFRAMES_NO_UPDATE_CHECK"] == "1"
    assert "config-isolada" in env["HYPERFRAMES_CONFIG_DIR"]
    import json
    assert json.loads((Path(env["HYPERFRAMES_CONFIG_DIR"]) / "config.json").read_text())["telemetryEnabled"] is False


def test_html_nao_busca_internet_e_gsap_vira_local():
    html = '<script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>'
    assert hf.checar_html(html) == '<script src="assets/vendor/gsap.min.js"></script>'
    for ruim in ('<img src="https://x.com/a.png">', "fetch('/api')", "new WebSocket('ws://x')",
                 "@import url('https://fonts.googleapis.com/css')", 'background:url(//x.com/a.png)'):
        with pytest.raises(hf.ErroHyperFrames, match="internet"):
            hf.checar_html(ruim)
    assert hf.checar_html('<img src="assets/foto.png">')


def test_projeto_tem_gsap_e_fontes_locais_e_caminhos_seguros(monkeypatch, tmp_path):
    vendor = tmp_path / "ferr" / "node_modules" / "gsap" / "dist"
    vendor.mkdir(parents=True)
    (vendor / "gsap.min.js").write_text("/*gsap*/")
    monkeypatch.setattr(hf, "pasta_ferramenta", lambda: tmp_path / "ferr")
    r = hf.criar_projeto("teste-x")
    pasta = Path(r["pasta"])
    assert (pasta / "assets" / "vendor" / "gsap.min.js").exists()
    assert any(f.endswith("Anton-Regular.ttf") for f in r["fontes_locais"])
    for ruim in ("../fora.html", "/etc/passwd", "outra/x.html", "compositions/../../x.html"):
        with pytest.raises(hf.ErroHyperFrames):
            hf.escrever_arquivo("teste-x", ruim, "x")
    with pytest.raises(hf.ErroHyperFrames):
        hf.criar_projeto("Nome Ruim!")


def test_status_sem_login():
    st = hf.status()
    assert st["login_necessario"] is False and "auth" in st["comandos_bloqueados"]


@pytest.mark.skipif(not INSTALADO or not shutil.which("node"), reason="HyperFrames não instalado neste ambiente")
def test_render_real_local(monkeypatch):
    monkeypatch.setattr(hf, "pasta_ferramenta", lambda: Path(INSTALADO))
    hf.criar_projeto("render-teste")
    hf.escrever_arquivo("render-teste", "index.html", """<!doctype html><html><head><meta charset="UTF-8">
<script src="assets/vendor/gsap.min.js"></script><style>html,body{margin:0;width:640px;height:360px;background:#000}
#t{position:absolute;top:150px;width:100%;text-align:center;color:#fff;font:40px sans-serif}</style></head><body>
<div id="root" data-composition-id="main" data-start="0" data-duration="1" data-width="640" data-height="360">
<h1 id="t" class="clip" data-start="0" data-duration="1" data-track-index="0">ok</h1></div>
<script>const tl=gsap.timeline({paused:true});tl.fromTo("#t",{opacity:0},{opacity:1,duration:0.5},0);
window.__timelines["main"]=tl;</script></body></html>""")
    r = hf.renderizar("render-teste", qualidade="draft")
    assert Path(r["video"]).exists() and r["duracao_s"] == pytest.approx(1.0, abs=0.1)
