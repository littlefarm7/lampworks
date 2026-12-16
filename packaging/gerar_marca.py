"""Gera todos os arquivos da marca a partir de lampworks/marca (rode: .venv/bin/python packaging/gerar_marca.py)."""
import io
from pathlib import Path

import resvg_py
from PIL import Image

from lampworks import fontes, marca

RAIZ = Path(__file__).resolve().parent.parent
WEB = RAIZ / "lampworks" / "web" / "static"
ICONES = RAIZ / "packaging" / "icones"


def png(svg: str, w: int, h: int | None = None) -> Image.Image:
    dados = resvg_py.svg_to_bytes(svg_string=svg, width=w, height=h or w, font_dirs=[str(fontes.PASTA)])
    return Image.open(io.BytesIO(bytes(dados))).convert("RGBA")


def main() -> None:
    (WEB / "marca").mkdir(parents=True, exist_ok=True)
    arquivos = {
        WEB / "marca" / "simbolo-escuro.svg": marca.svg_simbolo(marca.BRANCO, marca.PRETO),
        WEB / "marca" / "simbolo-claro.svg": marca.svg_simbolo(marca.PRETO, marca.BRANCO),
        WEB / "marca" / "logo-escura.svg": marca.svg_logo(escuro=True),
        WEB / "marca" / "logo-clara.svg": marca.svg_logo(escuro=False),
        WEB / "marca" / "splash.svg": marca.svg_splash(),
        WEB / "logo.svg": marca.svg_icone(escuro=True),
        WEB / "favicon.svg": marca.svg_icone(escuro=True, tamanho=64),
    }
    for caminho, conteudo in arquivos.items():
        caminho.write_text(conteudo, encoding="utf-8")
    icone = png(marca.svg_icone(escuro=True), 1024)
    icone.resize((512, 512), Image.LANCZOS).save(ICONES / "lampworks.png")
    icone.resize((256, 256), Image.LANCZOS).save(ICONES / "lampworks-256.png")
    icone.resize((180, 180), Image.LANCZOS).save(WEB / "apple-touch-icon.png")
    icone.resize((192, 192), Image.LANCZOS).save(WEB / "icone-192.png")
    icone.save(ICONES / "lampworks.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    icone.save(WEB / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    icone.save(ICONES / "lampworks.icns")
    png(marca.svg_splash(), 1200, 760).save(WEB / "marca" / "splash.png")
    png(marca.svg_logo(escuro=True), 1500, 420).save(WEB / "marca" / "logo-escura.png")
    print("marca gerada")


if __name__ == "__main__":
    main()
