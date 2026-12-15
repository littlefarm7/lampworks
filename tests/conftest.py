import pytest

from lampworks.provedores.chaves import CHAVES


@pytest.fixture(autouse=True)
def pasta_isolada(tmp_path, monkeypatch):
    """Cada teste usa uma pasta de dados vazia e nenhuma chave do sistema."""
    monkeypatch.setenv("LAMPWORKS_DADOS", str(tmp_path / "dados"))
    for c in CHAVES:
        monkeypatch.delenv(c.nome, raising=False)
    return tmp_path / "dados"
