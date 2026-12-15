"""Pastas do usuário e leitura/gravação de chaves no arquivo .env.

As chaves ficam SEMPRE fora da pasta do código:
- Linux/macOS: ~/.local/share/lampworks/.env
- Windows: %APPDATA%\\LampWorks\\.env
A variável LAMPWORKS_DADOS troca a pasta (usada nos testes).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import dotenv_values, set_key, unset_key

PORTA_PADRAO = 8787
SUBPASTAS = ("videos", "musicas", "tokens", "cache")


def pasta_dados() -> Path:
    personalizada = os.environ.get("LAMPWORKS_DADOS")
    if personalizada:
        pasta = Path(personalizada)
    elif sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        pasta = Path(base) / "LampWorks"
    else:
        base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
        pasta = Path(base) / "lampworks"
    pasta.mkdir(parents=True, exist_ok=True)
    for sub in SUBPASTAS:
        (pasta / sub).mkdir(exist_ok=True)
    return pasta


def arquivo_env() -> Path:
    caminho = pasta_dados() / ".env"
    if not caminho.exists():
        caminho.touch()
        _proteger(caminho)
    return caminho


def _proteger(caminho: Path) -> None:
    """Deixa o arquivo legível só pelo dono (Linux/macOS)."""
    if os.name == "posix":
        os.chmod(caminho, 0o600)


def ler_chave(nome: str) -> str:
    """Valor da chave: primeiro o .env do LampWorks, depois a variável de ambiente."""
    valor = dotenv_values(arquivo_env()).get(nome) or os.environ.get(nome) or ""
    return valor.strip()


def salvar_chave(nome: str, valor: str) -> None:
    caminho = arquivo_env()
    valor = valor.strip()
    if valor:
        set_key(str(caminho), nome, valor, quote_mode="never")
    else:
        unset_key(str(caminho), nome, quote_mode="never")
    _proteger(caminho)


def mascarar(valor: str) -> str:
    """Mostra só o final da chave. Nunca exibir a chave inteira."""
    if not valor:
        return ""
    if len(valor) <= 8:
        return "••••"
    return "••••" + valor[-4:]
