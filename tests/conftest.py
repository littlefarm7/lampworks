import pytest

from lampworks.provedores.chaves import CHAVES


@pytest.fixture(autouse=True)
def pasta_isolada(tmp_path, monkeypatch):
    """Cada teste usa uma pasta de dados vazia e nenhuma chave do sistema."""
    monkeypatch.setenv("LAMPWORKS_DADOS", str(tmp_path / "dados"))
    monkeypatch.setenv("LAMPWORKS_SEM_FILA", "1")  # nada de trabalhadores em segundo plano nos testes
    monkeypatch.setenv("LAMPWORKS_SKILLS_AUTO", "0")  # testes não mexem no Hermes nem baixam skills
    monkeypatch.setenv("LAMPWORKS_SFX_REAIS", "0")  # nem baixam sons
    monkeypatch.setenv("LAMPWORKS_BUSCA_ABERTA", "0")  # nem imagens
    for c in CHAVES:
        monkeypatch.delenv(c.nome, raising=False)
    return tmp_path / "dados"

