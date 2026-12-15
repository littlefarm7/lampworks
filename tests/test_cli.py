import json

from typer.testing import CliRunner

from lampworks.cli import app
from lampworks.config import ler_chave

runner = CliRunner()


def test_versao_json():
    r = runner.invoke(app, ["versao", "--json"])
    assert r.exit_code == 0
    assert json.loads(r.stdout)["versao"]


def test_definir_e_listar():
    r = runner.invoke(app, ["chaves", "definir", "anthropic_api_key"], input="sk-ant-abc-WXYZ\n")
    assert r.exit_code == 0
    assert "sk-ant-abc" not in r.stdout
    assert ler_chave("ANTHROPIC_API_KEY") == "sk-ant-abc-WXYZ"
    dados = json.loads(runner.invoke(app, ["chaves", "listar", "--json"]).stdout)
    item = next(c for c in dados if c["nome"] == "ANTHROPIC_API_KEY")
    assert item == {**item, "configurada": True, "mascara": "••••WXYZ"}


def test_definir_chave_desconhecida():
    assert runner.invoke(app, ["chaves", "definir", "NADA"]).exit_code == 2


def test_testar_sem_chaves():
    r = runner.invoke(app, ["chaves", "testar", "--json"])
    assert r.exit_code == 0 and json.loads(r.stdout) == {}


# ---------- Fase 2 ----------

from lampworks.config import salvar_chave  # noqa: E402
from lampworks.provedores import texto  # noqa: E402
from tests.youtube_falso import YouTubeFalso  # noqa: E402


def test_cacar_json(monkeypatch):
    salvar_chave("YOUTUBE_API_KEY", "AIza-teste-123456")
    YouTubeFalso().instalar(monkeypatch)
    r = runner.invoke(app, ["cacar", "curiosidades", "--json"])
    assert r.exit_code == 0, r.output
    dados = json.loads(r.stdout)
    assert [v["id"] for v in dados["videos"]] == ["a_viral", "a_short"]
    assert dados["cota"]["unidades"] == 105
    texto_simples = runner.invoke(app, ["cacar", "curiosidades"]).stdout
    assert "15.0x" in texto_simples and "(do cache)" in texto_simples


def test_cacar_sem_chave_json():
    r = runner.invoke(app, ["cacar", "gatos", "--json"])
    assert r.exit_code == 1
    assert "YouTube Data API" in json.loads(r.stdout)["erro"]


def test_angulos_e_ideias(monkeypatch):
    salvar_chave("YOUTUBE_API_KEY", "AIza-teste-123456")
    YouTubeFalso().instalar(monkeypatch)
    runner.invoke(app, ["cacar", "gatos"])

    async def falso(sistema, pedido, formato, nivel="barato", esforco="low"):
        dados = formato(angulos=[{"titulo": f"Ideia {i}", "gancho": "G", "porque": "P"} for i in range(5)])
        return texto.RespostaIA(dados, "anthropic", "claude-haiku-5-5", 10, 10, 0.001)

    monkeypatch.setattr(texto, "gerar_estruturado", falso)
    angs = json.loads(runner.invoke(app, ["angulos", "a_viral", "--json"]).stdout)
    assert len(angs) == 5
    r = runner.invoke(app, ["ideias", "guardar", str(angs[0]["id"]), "--json"])
    assert json.loads(r.stdout)["status"] == "aguardando_molde"
    lista = json.loads(runner.invoke(app, ["ideias", "listar", "--json"]).stdout)
    assert [i["titulo"] for i in lista] == ["Ideia 0"]
    assert json.loads(runner.invoke(app, ["cota", "--json"]).stdout)["buscas"] == 1
