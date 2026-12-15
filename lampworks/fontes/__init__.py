"""Fontes livres (licença SIL OFL, ver OFL.txt) que acompanham o LampWorks.

Assim legendas e thumbnails saem iguais em qualquer PC, sem instalar nada.
"""

from __future__ import annotations

from pathlib import Path

PASTA = Path(__file__).parent

# nome mostrado -> (arquivo, nome que o libass usa para achar a fonte)
FONTES: dict[str, tuple[str, str]] = {
    "Montserrat ExtraBold": ("Montserrat-ExtraBold.ttf", "Montserrat ExtraBold"),
    "Archivo Black": ("ArchivoBlack-Regular.ttf", "Archivo Black"),
    "Poppins Bold": ("Poppins-Bold.ttf", "Poppins Bold"),
    "Poppins SemiBold": ("Poppins-SemiBold.ttf", "Poppins SemiBold"),
    "Press Start 2P": ("PressStart2P-Regular.ttf", "Press Start 2P"),
    "Rye": ("Rye-Regular.ttf", "Rye"),
    "Share Tech Mono": ("ShareTechMono-Regular.ttf", "Share Tech Mono"),
    "VT323": ("VT323-Regular.ttf", "VT323"),
    "Abril Fatface": ("AbrilFatface-Regular.ttf", "Abril Fatface"),
    "Patrick Hand": ("PatrickHand-Regular.ttf", "Patrick Hand"),
    "Anton": ("Anton-Regular.ttf", "Anton"),
    "Old Standard TT Bold": ("OldStandard-Bold.ttf", "Old Standard TT Bold"),
    "Audiowide": ("Audiowide-Regular.ttf", "Audiowide"),
}
PADRAO = "Montserrat ExtraBold"


def nomes() -> list[str]:
    return list(FONTES)


def resolver(nome: str) -> str:
    """Nome conhecido mais parecido (ou a fonte padrão)."""
    if nome in FONTES:
        return nome
    baixo = (nome or "").lower()
    for chave in FONTES:
        if chave.lower().split()[0] in baixo:
            return chave
    return PADRAO


def arquivo(nome: str) -> Path:
    return PASTA / FONTES[resolver(nome)][0]


def nome_ass(nome: str) -> str:
    return FONTES[resolver(nome)][1]


def pillow(nome: str, tamanho: int):
    from PIL import ImageFont

    return ImageFont.truetype(str(arquivo(nome)), tamanho)
