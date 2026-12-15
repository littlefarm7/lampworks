import os
import stat

from lampworks.config import arquivo_env, ler_chave, mascarar, pasta_dados, salvar_chave


def test_pasta_dados_cria_subpastas(pasta_isolada):
    p = pasta_dados()
    assert p == pasta_isolada
    for sub in ("videos", "musicas", "tokens", "cache"):
        assert (p / sub).is_dir()


def test_salvar_ler_e_remover_chave():
    salvar_chave("ANTHROPIC_API_KEY", "  sk-ant-123456789  ")
    assert ler_chave("ANTHROPIC_API_KEY") == "sk-ant-123456789"
    salvar_chave("ANTHROPIC_API_KEY", "")
    assert ler_chave("ANTHROPIC_API_KEY") == ""


def test_env_do_sistema_e_fallback(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-do-sistema")
    assert ler_chave("OPENAI_API_KEY") == "sk-do-sistema"
    salvar_chave("OPENAI_API_KEY", "sk-do-arquivo")
    assert ler_chave("OPENAI_API_KEY") == "sk-do-arquivo"


def test_env_so_dono_le():
    salvar_chave("PEXELS_API_KEY", "abc123456789")
    if os.name == "posix":
        modo = stat.S_IMODE(arquivo_env().stat().st_mode)
        assert modo == 0o600


def test_mascarar_nunca_mostra_chave_inteira():
    assert mascarar("") == ""
    assert mascarar("curta") == "••••"
    assert mascarar("sk-ant-abcdefghWXYZ") == "••••WXYZ"
