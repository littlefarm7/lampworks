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


def ambiente_do_sistema() -> dict:
    """Ambiente para programas de fora (navegador, xdg-open).

    No app empacotado para Linux, o PyInstaller aponta LD_LIBRARY_PATH para as bibliotecas
    do pacote. O navegador herda isso, carrega bibliotecas erradas e não abre. Aqui volta
    o valor original do sistema (guardado em LD_LIBRARY_PATH_ORIG).
    """
    import os

    env = dict(os.environ)
    if getattr(sys, "frozen", False) and sys.platform.startswith("linux"):
        original = env.pop("LD_LIBRARY_PATH_ORIG", None)
        if original:
            env["LD_LIBRARY_PATH"] = original
        else:
            env.pop("LD_LIBRARY_PATH", None)
    return env


def restaurar_ambiente() -> None:
    """Vale para todos os programas que o app abrir. O próprio app não é afetado:
    o Linux só lê LD_LIBRARY_PATH quando um programa começa."""
    import os

    limpo = ambiente_do_sistema()
    for chave in list(os.environ):
        if chave not in limpo:
            del os.environ[chave]
    os.environ.update(limpo)


def abrir_navegador(url: str) -> bool:
    import shutil
    import subprocess

    if sys.platform.startswith("linux"):
        for comando in (["xdg-open", url], ["gio", "open", url]):
            if shutil.which(comando[0]):
                try:
                    subprocess.Popen(comando, env=ambiente_do_sistema(), stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
                    return True
                except OSError:
                    continue
    try:
        return webbrowser.open(url)
    except Exception:
        logging.getLogger("lampworks").exception("Não deu para abrir o navegador")
        return False


def avisar(titulo: str, texto: str) -> None:
    """Aviso na tela (Linux) para quem abriu com dois cliques e não vê terminal."""
    import shutil
    import subprocess

    if sys.platform.startswith("linux") and shutil.which("notify-send"):
        try:
            subprocess.Popen(["notify-send", "-a", "LampWorks", titulo, texto], env=ambiente_do_sistema(),
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass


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
        abrir_navegador(url)
        return
    app = create_app()
    servidor = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=porta, log_level="warning",
                                             log_config=None))
    app.state.ao_sair = lambda: setattr(servidor, "should_exit", True)
    trabalhos.iniciar_tudo()
    logging.getLogger("lampworks").info("LampWorks aberto em %s", url)
    print(f"LampWorks rodando em {url} (feche pelo botão 'Fechar o app')", flush=True)
    avisar("LampWorks", "Abrindo no navegador…")
    threading.Thread(target=lambda: (time.sleep(1.2), abrir_navegador(url)), daemon=True).start()
    servidor.run()


def cli() -> None:
    """Executável de terminal: `lampworks-cli <comando>`."""
    restaurar_ambiente()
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
    restaurar_ambiente()
    if len(sys.argv) > 1:
        cli()
        return
    try:
        principal()
    except Exception:
        from lampworks.config import pasta_dados

        log = pasta_dados() / "lampworks.log"
        logging.getLogger("lampworks").exception("O LampWorks não conseguiu abrir")
        avisar("O LampWorks não abriu", f"Veja o erro em {log}")
        print(f"O LampWorks não abriu. Veja o erro em {log}", file=sys.stderr)
        raise


if __name__ == "__main__":
    janela()
