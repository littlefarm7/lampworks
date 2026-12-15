import pytest
from ruamel.yaml import YAML

from lampworks import hermes


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / ".hermes"
    h.mkdir()
    (h / "config.yaml").write_text(
        "# minha configuração\nmodel: nous/hermes\nmcp_servers:\n  time:\n    command: uvx  # relógio\n"
        "    args: [\"mcp-server-time\"]\n", encoding="utf-8")
    monkeypatch.setenv("HERMES_HOME", str(h))
    return h


def test_instalar_registra_mcp_e_skills(home):
    r = hermes.instalar()
    texto = (home / "config.yaml").read_text(encoding="utf-8")
    assert "# minha configuração" in texto and "# relógio" in texto  # comentários preservados
    cfg = YAML().load(texto)
    assert cfg["model"] == "nous/hermes" and "time" in cfg["mcp_servers"]
    srv = cfg["mcp_servers"]["lampworks"]
    assert srv["args"][-1] == "mcp" and srv["timeout"] == 600 and srv["env"]["LAMPWORKS_DADOS"]
    assert (home / "config.yaml.bak-lampworks").exists()
    for nome in hermes.SKILLS:
        skill = (home / "skills" / "lampworks" / nome / "SKILL.md").read_text(encoding="utf-8")
        assert skill.startswith("---\nname: " + nome) and "description:" in skill
    assert r["skills"] == list(hermes.SKILLS)
    hermes.instalar()  # rodar de novo não duplica nada
    assert list(YAML().load((home / "config.yaml").read_text())["mcp_servers"]) == ["time", "lampworks"]


def test_perfil(home):
    with pytest.raises(hermes.ErroHermes, match="hermes profile create canal1"):
        hermes.instalar("canal1")
    (home / "profiles" / "canal1").mkdir(parents=True)
    r = hermes.instalar("canal1", copiar_skills=False)
    assert r["config"].endswith("profiles/canal1/config.yaml") and r["skills"] == []
    with pytest.raises(hermes.ErroHermes):
        hermes.instalar("../fora")


def test_sem_hermes(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "nada"))
    with pytest.raises(hermes.ErroHermes, match="Instale o Hermes"):
        hermes.instalar()


def test_skills_seguem_o_padrao():
    import re
    for nome in hermes.SKILLS:
        texto = (hermes.pasta_skills() / nome / "SKILL.md").read_text(encoding="utf-8")
        cab = texto.split("---")[1]
        assert re.search(rf"^name: {nome}$", cab, re.M) and re.search(r"^description: .{40,}", cab, re.M)
