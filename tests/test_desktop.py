import sys

from lampworks import desktop


def test_navegador_recebe_o_ambiente_do_sistema(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("LD_LIBRARY_PATH", "/tmp/_internal")
    monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", "/usr/lib/meu")
    env = desktop.ambiente_do_sistema()
    assert env["LD_LIBRARY_PATH"] == "/usr/lib/meu" and "LD_LIBRARY_PATH_ORIG" not in env
    monkeypatch.delenv("LD_LIBRARY_PATH_ORIG")
    assert "LD_LIBRARY_PATH" not in desktop.ambiente_do_sistema()


def test_fora_do_pacote_nao_mexe(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.setenv("LD_LIBRARY_PATH", "/opt/x")
    assert desktop.ambiente_do_sistema()["LD_LIBRARY_PATH"] == "/opt/x"


def test_abrir_navegador_usa_xdg_open_com_ambiente_limpo(monkeypatch):
    chamadas = []
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("LD_LIBRARY_PATH", "/tmp/_internal")
    monkeypatch.delenv("LD_LIBRARY_PATH_ORIG", raising=False)
    import shutil
    import subprocess
    monkeypatch.setattr(shutil, "which", lambda nome: "/usr/bin/" + nome)
    monkeypatch.setattr(subprocess, "Popen", lambda cmd, env=None, **kw: chamadas.append((cmd, env)))
    assert desktop.abrir_navegador("http://127.0.0.1:8787")
    cmd, env = chamadas[0]
    assert cmd == ["xdg-open", "http://127.0.0.1:8787"] and "LD_LIBRARY_PATH" not in env
