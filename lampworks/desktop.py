"""Entrada do LampWorks empacotado (Windows .exe, macOS .app, Linux AppImage).

- `LampWorks` (janela): liga o servidor local, abre o navegador e fica rodando até
  você clicar em "Fechar o app" na tela. Se já estiver aberto, só abre o navegador.
- `lampworks-cli` (terminal): os mesmos comandos de `lampworks ...` (inclusive `mcp`).
"""

from __future__ import annotations

import logging
import sys
import threading
import time
import webbrowser


def _registrar_log() -> None:
    from lampworks.config import pasta_dados

    logging.basicConfig(filename=str(pasta_dados() / "lampworks.log"), level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def _ja_aberto(url: str) -> bool:
    import httpx

    try:
        return httpx.get(f"{url}/api/status", timeout=1.5).status_code == 200
    except httpx.HTTPError:
        return False


def principal(porta: int | None = None) -> None:
    """Abre o app no navegador e mantém rodando até o botão 'Fechar o app'."""
    import uvicorn

    from lampworks import trabalhos
    from lampworks.config import PORTA_PADRAO
    from lampworks.web.app import create_app

    porta = porta or PORTA_PADRAO
    url = f"http://127.0.0.1:{porta}"
    _registrar_log()
    if _ja_aberto(url):
        webbrowser.open(url)
        return
    app = create_app()
    servidor = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=porta, log_level="warning",
                                             log_config=None))
    app.state.ao_sair = lambda: setattr(servidor, "should_exit", True)
    trabalhos.iniciar_tudo()
    threading.Thread(target=lambda: (time.sleep(1.2), webbrowser.open(url)), daemon=True).start()
    servidor.run()


def cli() -> None:
    """Executável de terminal: `lampworks-cli <comando>`."""
    from lampworks.cli import app

    app()


def _saidas_seguras() -> None:
    """Sem terminal (Windows/macOS), stdout e stderr não existem: manda para o nada."""
    import os

    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


def janela() -> None:
    """Executável de janela. Com argumentos (ex.: AppImage `mcp`), vira o terminal."""
    _saidas_seguras()
    if len(sys.argv) > 1:
        cli()
    else:
        principal()


if __name__ == "__main__":
    janela()
