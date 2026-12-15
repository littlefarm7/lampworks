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
