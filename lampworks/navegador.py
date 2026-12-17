"""Navegador do LampWorks: o Chrome sem tela que já vem no app (sem login, sem perfil salvo).

Serve para o agente PESQUISAR: ver referências, estilos, sites de ferramentas e fatos. Devolve uma captura de tela
(para olhar) e o texto da página. Só abre endereços públicos http(s): nada de arquivo local nem rede interna.
A captura é para estudar; imagem de site só entra num vídeo se tiver licença (use buscar_midia para isso).
"""
from __future__ import annotations

import hashlib
import ipaddress
import re
import socket
import subprocess
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

from lampworks.config import pasta_dados


class ErroNavegador(Exception):
    pass


def _publica(url: str) -> str:
    u = urlparse(url.strip())
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ErroNavegador("Só endereços http(s) públicos.")
    try:
        infos = socket.getaddrinfo(u.hostname, None)
    except OSError as e:
        raise ErroNavegador(f"Não achei o site {u.hostname}.") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ErroNavegador("Endereço de rede interna: o navegador do LampWorks só abre sites públicos.")
    return u.geturl()


class _Texto(HTMLParser):
    PULAR = {"script", "style", "noscript", "svg", "head"}

    def __init__(self):
        super().__init__()
        self.partes, self.links, self.titulo, self._pilha, self._no_titulo = [], [], "", [], False

    def handle_starttag(self, tag, attrs):
        self._pilha.append(tag)
        if tag == "title":
            self._no_titulo = True
        if tag == "a":
            href = dict(attrs).get("href")
            if href and href.startswith("http") and len(self.links) < 80:
                self.links.append(href)

    def handle_endtag(self, tag):
        if self._pilha and self._pilha[-1] == tag:
            self._pilha.pop()
        if tag == "title":
            self._no_titulo = False

    def handle_data(self, data):
        if self._no_titulo:
            self.titulo += data
        elif not any(t in self.PULAR for t in self._pilha) and data.strip():
            self.partes.append(data.strip())


def ver(url: str, largura: int = 1280, altura: int = 2000) -> dict:
    """Abre a página no Chrome sem tela: captura (PNG) + título + texto + links."""
    from lampworks import hyperframes

    url = _publica(url)
    chrome = hyperframes.chrome()
    if not chrome:
        raise ErroNavegador("Chrome não encontrado (ele vem dentro do app; reinstale).")
    largura, altura = max(360, min(largura, 2560)), max(360, min(altura, 6000))
    pasta = pasta_dados() / "navegador"
    pasta.mkdir(parents=True, exist_ok=True)
    nome = hashlib.sha1(url.encode()).hexdigest()[:16]
    png = pasta / f"{nome}.png"
    with tempfile.TemporaryDirectory() as perfil:  # perfil descartável: nada de login nem cookie guardado
        base = [chrome, "--headless", "--disable-gpu", "--hide-scrollbars", "--mute-audio", "--no-first-run",
                f"--user-data-dir={perfil}", "--virtual-time-budget=6000", f"--window-size={largura},{altura}"]
        import os

        proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
        if proxy:  # rede com proxy (empresa, escola): o Chrome usa o mesmo
            base.append(f"--proxy-server={proxy}")
        try:
            subprocess.run(base + [f"--screenshot={png}", url], capture_output=True, timeout=60)
            dom = subprocess.run(base + ["--dump-dom", url], capture_output=True, timeout=60, text=True,
                                 errors="replace").stdout
        except subprocess.TimeoutExpired as e:
            raise ErroNavegador("A página demorou demais para abrir.") from e
    p = _Texto()
    try:
        p.feed(dom or "")
    except Exception:
        pass
    texto = re.sub(r"\s+", " ", " ".join(p.partes)).strip()
    return {"url": url, "titulo": p.titulo.strip()[:200], "captura": str(png) if png.exists() else None,
            "texto": texto[:12000], "links": p.links[:60],
            "regra": "A captura é para estudar. Imagem de site só entra no vídeo com licença (buscar_midia)."}
