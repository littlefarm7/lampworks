"""Legendas palavra por palavra em ASS (o FFmpeg queima no vídeo com a fonte certa)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw

from lampworks import fontes
from lampworks.estilos import EstiloPacote, cor_contorno
from lampworks.producao.voz import Palavra


@dataclass
class ConfigLegenda:
    fonte: str
    tamanho: int
    cor: str
    destaque: str
    posicao: str  # topo, centro, baixo
    caixa_alta: bool
    animacao: str
    palavras_por_vez: int


ESPACO = " \\h"  # espaço normal + espaço fixo: palavras não grudam com contorno grosso


def _ass_cor(hexa: str, alfa: int = 0) -> str:
    r, g, b = hexa[1:3], hexa[3:5], hexa[5:7]
    return f"&H{alfa:02X}{b}{g}{r}".upper()


def _tempo(s: float) -> str:
    s = max(0.0, s)
    cs = int(round(s * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def tamanho_ass(fonte: str, tamanho_em: int) -> int:
    """O libass mede a fonte pela altura da linha (ascendente + descendente), não pelo em.

    Converte para que a letra saia do tamanho medido com o Pillow.
    """
    asc, desc = fontes.pillow(fonte, 100).getmetrics()
    return max(1, round(tamanho_em * (asc + desc) / 100))


def _limpar(t: str) -> str:
    return t.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def margens(largura: int, altura: int, posicao: str) -> tuple[int, int]:
    """(margem lateral, margem vertical). Em Short, fugir da interface do YouTube embaixo."""
    lateral = int(largura * 0.08)
    vertical = int(altura * (0.22 if altura > largura else 0.1)) if posicao == "baixo" else int(altura * 0.12)
    return lateral, vertical


def grupos(palavras: list[Palavra], por_vez: int) -> list[list[Palavra]]:
    return [palavras[i:i + por_vez] for i in range(0, len(palavras), max(1, por_vez))]


def tamanho_do_grupo(cfg: ConfigLegenda, texto_: str, largura: int) -> tuple[int, bool]:
    """Maior tamanho (até o do estilo) em que o grupo cabe em 2 linhas e cada palavra em 1."""
    lateral, _ = margens(largura, 1, cfg.posicao)
    util = largura - 2 * lateral
    medidor = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    tamanho = cfg.tamanho
    while tamanho >= 14:
        f = fontes.pillow(cfg.fonte, tamanho)
        borda = max(2, tamanho // 14) * 2
        if (medidor.textlength(texto_, font=f) + borda <= util * 1.9
                and all(medidor.textlength(w, font=f) + borda <= util for w in texto_.split())):
            return tamanho, True
        tamanho = int(tamanho * 0.92)
    return tamanho, False


def gerar_ass(trilha: list[tuple[float, list[Palavra]]], cfg: ConfigLegenda, largura: int,
              altura: int, destino: Path) -> dict:
    """trilha: (início da cena no vídeo, palavras com tempo relativo à cena)."""
    todos = []
    for inicio, palavras in trilha:
        for p in palavras:
            texto = p.texto.upper() if cfg.caixa_alta else p.texto
            todos.append(Palavra(_limpar(texto), inicio + p.ini, inicio + p.fim))
    blocos = grupos(todos, cfg.palavras_por_vez)
    tamanho, cabe = cfg.tamanho, True
    lateral, vertical = margens(largura, altura, cfg.posicao)
    alinhamento = {"topo": 8, "centro": 5, "baixo": 2}[cfg.posicao]
    contorno = cor_contorno(cfg.cor)
    linhas = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {largura}", f"PlayResY: {altura}",
        "WrapStyle: 0", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Legenda,{fontes.nome_ass(cfg.fonte)},{tamanho_ass(cfg.fonte, tamanho)},{_ass_cor(cfg.cor)},{_ass_cor(cfg.destaque)},"
        f"{_ass_cor(contorno)},{_ass_cor('#000000', 0x80)},0,0,0,0,100,100,{max(1, tamanho // 34)},0,1,"
        f"{max(2, tamanho // 14)},{max(1, tamanho // 30)},{alinhamento},{lateral},{lateral},{vertical},1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    destaque = "{\\c" + _ass_cor(cfg.destaque) + "}"
    normal = "{\\c" + _ass_cor(cfg.cor) + "}"
    for n, g in enumerate(blocos):
        tam_g, cabe_g = tamanho_do_grupo(cfg, "  ".join(w.texto for w in g), largura)
        cabe = cabe and cabe_g
        menor_fonte = "" if tam_g == tamanho else "{\\fs" + str(tamanho_ass(cfg.fonte, tam_g)) + "}"
        fim_grupo = min(blocos[n + 1][0].ini, g[-1].fim + 0.6) if n + 1 < len(blocos) else g[-1].fim + 0.4
        fim_grupo = max(fim_grupo, g[-1].fim)

        def evento(ini, fim, texto):
            if fim - ini >= 0.02:
                linhas.append(f"Dialogue: 0,{_tempo(ini)},{_tempo(fim)},Legenda,,0,0,0,,{menor_fonte}{texto}")

        if cfg.animacao == "nenhuma":
            continue
        if cfg.animacao == "fade":
            evento(g[0].ini, fim_grupo, "{\\fad(100,80)}" + ESPACO.join(w.texto for w in g))
            continue
        for k, w in enumerate(g):
            fim = g[k + 1].ini if k + 1 < len(g) else fim_grupo
            if cfg.animacao == "maquina_escrever":
                texto = ESPACO.join(x.texto for x in g[:k + 1])
            else:  # pop e karaoke: a palavra falada fica destacada
                partes = [(destaque + x.texto + normal) if i == k else x.texto for i, x in enumerate(g)]
                texto = ESPACO.join(partes)
                if cfg.animacao == "pop" and k == 0:
                    texto = "{\\fscx82\\fscy82\\t(0,90,\\fscx104\\fscy104)\\t(90,150,\\fscx100\\fscy100)}" + texto
            evento(w.ini, fim, texto)
    destino.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return {"tamanho": tamanho, "cabe_na_tela": cabe, "eventos": sum(1 for x in linhas if x.startswith("Dialogue"))}


def config(estilo: EstiloPacote, molde, altura: int, largura: int) -> ConfigLegenda:
    vertical = altura > largura
    return ConfigLegenda(
        fonte=fontes.resolver(molde.legenda.fonte or estilo.fonte),
        tamanho=int(altura * (0.075 if vertical else 0.07)),
        cor=estilo.cor_texto, destaque=estilo.cor_destaque, posicao=molde.legenda.posicao,
        caixa_alta=molde.legenda.caixa_alta, animacao=estilo.legenda.animacao,
        palavras_por_vez=estilo.legenda.palavras_por_vez)
