"""Etapas 1, 2 e 9: roteiro, revisão automática e metadados (título, descrição, tags)."""

from __future__ import annotations

import math
import re

from pydantic import BaseModel, Field

from lampworks import estilos
from lampworks.moldes import MoldeDados
from lampworks.provedores import texto

PALAVRAS_POR_SEGUNDO = 2.6  # narração em português na velocidade 1.0
IDIOMAS = {"pt": "português do Brasil", "en": "inglês dos EUA", "es": "espanhol latino"}


class ErroRoteiro(Exception):
    pass


class CenaRoteiro(BaseModel):
    narracao: str = Field(description="O que a voz fala nesta cena. Frases curtas.")
    visual: str = Field(description="Descrição da imagem da cena, em português")
    busca_banco: str = Field(description="2 a 4 palavras EM INGLÊS para buscar foto em banco de imagens")
    texto_tela: str = Field(description="Texto curto que aparece na tela (pode ser vazio)")
    duracao_s: float = Field(description="Duração aproximada da cena em segundos")
    capitulo: str = Field(default="", description="Nome do capítulo se esta cena abre um capítulo (vídeo longo)")
    imagem: str = Field(default="", description="Opcional: caminho de uma imagem local para esta cena "
                                                 "(se o agente gerou a imagem com ferramenta própria)")


class Roteiro(BaseModel):
    titulo: str
    texto_thumb: str = Field(description="Texto da thumbnail, poucas palavras, em caixa alta")
    cenas: list[CenaRoteiro]
    imagem_thumb: str = Field(default="", description="Opcional: caminho de uma imagem local para o fundo da thumbnail")


class Revisao(BaseModel):
    aprovado: bool
    problemas: list[str]
    roteiro: Roteiro


class Metadados(BaseModel):
    titulos: list[str] = Field(description="3 opções de título, até 70 caracteres cada")
    descricao: str
    tags: list[str]
    hashtags: list[str]
    texto_thumb: str


def palavras(texto_: str) -> int:
    return len(texto_.split())


def plano(molde: MoldeDados) -> dict:
    """Quantas cenas e quantas palavras o roteiro deve ter."""
    estilo = estilos.obter(molde.estilo_edicao) or estilos.obter("dinamico")
    media_cena = sum(estilo.duracao_cena) / 2
    if molde.formato == "longo":
        media_cena = max(media_cena, 4.0)
    cenas = int(min(max(round(molde.duracao_alvo_s / media_cena), 4), 90))
    total = round(molde.duracao_alvo_s * PALAVRAS_POR_SEGUNDO * molde.voz.velocidade)
    return {"cenas": cenas, "palavras": total, "por_cena": max(4, math.ceil(total / cenas))}


def _regras(molde: MoldeDados) -> str:
    p = plano(molde)
    est = molde.estrutura
    final = ("termine com uma frase que se liga ao começo, para o vídeo rodar em loop"
             if est.final == "loop" else f"termine com esta chamada para ação: {est.cta or 'inscreva-se no canal'}")
    regras = [
        f"Escreva em {IDIOMAS.get(molde.idioma, molde.idioma)}.",
        f"Canal: {molde.nome_canal}. Nicho: {molde.nicho or 'geral'}. Público: {molde.publico or 'geral'}.",
        f"Tom de voz: {molde.tom_voz}.",
        f"Formato: {'Short vertical' if molde.formato == 'short' else 'vídeo longo horizontal'}, "
        f"cerca de {molde.duracao_alvo_s} segundos.",
        f"Use cerca de {p['cenas']} cenas e {p['palavras']} palavras de narração no total "
        f"(umas {p['por_cena']} por cena).",
        f"Organize em {est.blocos} blocos." + (" Marque o início de cada bloco no campo capitulo."
                                               if molde.formato == "longo" else ""),
        "A primeira cena é o gancho: prenda a atenção nos 3 primeiros segundos." if est.gancho_3s else "",
        "Frases curtas e diretas. Nada de enrolação nem introdução longa.",
        final + ".",
        "Roteiro 100% original: use a ideia só como inspiração de tema, nunca copie outro vídeo.",
        "Não invente números, datas ou fatos. Se não tiver certeza, não afirme.",
        "Cada cena precisa de um visual diferente.",
    ]
    if molde.palavras_proibidas:
        regras.append(f"Nunca use estas palavras: {', '.join(molde.palavras_proibidas)}.")
    if molde.produto:
        regras.append(f"Se fizer sentido, cite de forma natural o produto: {molde.produto}.")
    return "\n".join(f"- {r}" for r in regras if r)


SISTEMA_ROTEIRO = (
    "Você é roteirista de canais faceless do YouTube. Escreve roteiros que prendem do começo ao fim, "
    "com informação de verdade e valor próprio. Segue as regras do canal à risca."
)


async def gerar(molde: MoldeDados, tema: str, gancho: str = "") -> texto.RespostaIA:
    pedido = (f"Tema do vídeo: {tema}\n" + (f"Gancho sugerido: {gancho}\n" if gancho else "")
              + f"\nRegras do canal:\n{_regras(molde)}")
    return await texto.gerar_estruturado(SISTEMA_ROTEIRO, pedido, Roteiro, nivel="forte",
                                         esforco="medium", modelo_nome=texto.modelo_roteiro())


SISTEMA_REVISAO = (
    "Você revisa roteiros de vídeos curtos e longos do YouTube. Confira a lista e reescreva só o que "
    "falhar, mantendo o resto igual. Se tudo estiver bom, devolva o mesmo roteiro com aprovado=true."
)


async def revisar(molde: MoldeDados, roteiro: Roteiro) -> texto.RespostaIA:
    lista = [
        "O gancho prende nos 3 primeiros segundos?" if molde.estrutura.gancho_3s else "",
        "Tem enrolação, repetição ou frase que não acrescenta nada?",
        "As frases são curtas (até 20 palavras)?",
        "O final prende (loop ou chamada para ação, conforme as regras)?",
        "Tem algum fato duvidoso ou número sem certeza? Se tiver, tire.",
        f"Aparece alguma palavra proibida ({', '.join(molde.palavras_proibidas)})?" if molde.palavras_proibidas else "",
    ]
    pedido = ("Lista de conferência:\n" + "\n".join(f"- {x}" for x in lista if x)
              + f"\n\nRegras do canal:\n{_regras(molde)}\n\nRoteiro:\n{roteiro.model_dump_json()}")
    return await texto.gerar_estruturado(SISTEMA_REVISAO, pedido, Revisao, nivel="barato", esforco="low")


def checar_local(molde: MoldeDados, roteiro: Roteiro) -> list[str]:
    """Conferências que não precisam de IA."""
    problemas = []
    if not roteiro.cenas:
        problemas.append("O roteiro veio sem cenas.")
    narr = " ".join(c.narracao for c in roteiro.cenas)
    for proibida in molde.palavras_proibidas:
        if re.search(rf"\b{re.escape(proibida)}\b", narr, re.IGNORECASE):
            problemas.append(f"Palavra proibida no roteiro: {proibida}")
    vazias = [i + 1 for i, c in enumerate(roteiro.cenas) if not c.narracao.strip()]
    if vazias:
        problemas.append(f"Cenas sem narração: {vazias}")
    return problemas


SISTEMA_METADADOS = (
    "Você escreve títulos, descrições e tags do YouTube que dão vontade de clicar sem enganar. "
    "Títulos com até 70 caracteres. Sem promessas falsas."
)


async def metadados(molde: MoldeDados, roteiro: Roteiro) -> texto.RespostaIA:
    pedido = (
        f"Idioma: {IDIOMAS.get(molde.idioma, molde.idioma)}. Canal: {molde.nome_canal}. Nicho: {molde.nicho}.\n"
        f"Formato: {'Short' if molde.formato == 'short' else 'vídeo longo'}.\n"
        f"A thumbnail tem no máximo {molde.thumbnail.max_palavras} palavras.\n"
        f"Roteiro: {roteiro.model_dump_json()}\n\n"
        "Crie 3 títulos diferentes, uma descrição de 2 a 4 parágrafos curtos (sem capítulos; eles são "
        "colocados depois), 10 a 15 tags e 3 a 5 hashtags" + (" (inclua #shorts)" if molde.formato == "short" else "") + "."
    )
    return await texto.gerar_estruturado(SISTEMA_METADADOS, pedido, Metadados, nivel="barato", esforco="low")


SISTEMA_ADAPTAR = (
    "Você adapta roteiros de YouTube para outro idioma e cultura. Não traduza palavra por palavra: "
    "reescreva para soar natural para quem fala aquele idioma, com exemplos e expressões locais, "
    "mantendo os fatos, o ritmo e o número de cenas."
)


async def adaptar(roteiro: Roteiro, idioma: str, nome_canal: str) -> texto.RespostaIA:
    pedido = (f"Adapte para {IDIOMAS.get(idioma, idioma)} (canal {nome_canal}). "
              f"Mantenha busca_banco em inglês.\n\nRoteiro original:\n{roteiro.model_dump_json()}")
    return await texto.gerar_estruturado(SISTEMA_ADAPTAR, pedido, Roteiro, nivel="forte",
                                         esforco="medium", modelo_nome=texto.modelo_roteiro())


def ajustar_thumb(texto_thumb: str, maximo: int) -> str:
    return " ".join(texto_thumb.replace("\n", " ").split()[:maximo]).upper()


def capitulos(cenas: list[CenaRoteiro], inicios: list[float]) -> str:
    """Capítulos do YouTube: começam em 0:00, pelo menos 3, cada um com 10 s ou mais."""
    marcas = [(0.0, cenas[0].capitulo or "Introdução")] if cenas else []
    for c, ini in zip(cenas[1:], inicios[1:]):
        if c.capitulo and ini - marcas[-1][0] >= 10:
            marcas.append((ini, c.capitulo))
    if len(marcas) < 3:
        return ""
    def fmt(s: float) -> str:
        s = int(s)
        return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"
    return "\n".join(f"{fmt(t)} {nome}" for t, nome in marcas)


# ---------- Modo agente: quem escreve é o agente (Hermes) ----------

def instrucoes(molde: MoldeDados, tema: str, gancho: str = "") -> dict:
    """Tudo o que o agente precisa para escrever o roteiro e os metadados do jeito certo."""
    lista_revisao = [
        "O gancho prende nos 3 primeiros segundos?" if molde.estrutura.gancho_3s else "",
        "Tem enrolação, repetição ou frase que não acrescenta nada? Corte.",
        "As frases são curtas (até 20 palavras)?",
        "O final prende (loop ou chamada para ação, conforme as regras)?",
        "Tem fato duvidoso ou número sem certeza? Tire.",
    ]
    return {
        "tema": tema, "gancho_sugerido": gancho, "papel": SISTEMA_ROTEIRO,
        "regras": _regras(molde), "plano": plano(molde),
        "revise_antes_de_enviar": [x for x in lista_revisao if x],
        "metadados": (f"Escreva 3 títulos (até 70 caracteres), descrição de 2 a 4 parágrafos curtos (sem capítulos), "
                      f"10 a 15 tags e 3 a 5 hashtags{' (inclua #shorts)' if molde.formato == 'short' else ''}. "
                      f"texto_thumb com no máximo {molde.thumbnail.max_palavras} palavras. Idioma: "
                      f"{IDIOMAS.get(molde.idioma, molde.idioma)}."),
        "formato_roteiro": Roteiro.model_json_schema(),
        "formato_metadados": Metadados.model_json_schema(),
        "imagens": ("Opcional: se você gerar imagens com uma ferramenta sua, ponha o caminho do arquivo em "
                    "cenas[].imagem e roteiro.imagem_thumb. Sem isso, o LampWorks usa fotos grátis ou cenas desenhadas."),
    }


def metadados_basicos(molde: MoldeDados, rot: Roteiro) -> Metadados:
    """Quando o agente não manda metadados: o básico a partir do roteiro."""
    narr = " ".join(c.narracao for c in rot.cenas)
    palavras_nicho = [w.strip(",.") for w in (molde.nicho or "").split() if len(w) > 3]
    return Metadados(titulos=[rot.titulo], descricao=narr[:600], tags=palavras_nicho[:10] or [rot.titulo[:30]],
                     hashtags=["#shorts"] if molde.formato == "short" else [], texto_thumb=rot.texto_thumb)


# ---------- Modo demo (sem nenhuma chave) ----------

DEMO = {
    "pt": ("Polvos têm três corações", "3 CORAÇÕES?!", [
        ("Você sabia que o polvo tem três corações?", "Polvo nadando no fundo do mar", "octopus underwater", "3 corações"),
        ("Dois deles bombeiam sangue para as brânquias.", "Close nas brânquias de um polvo", "octopus close up", "2 para respirar"),
        ("O terceiro leva o sangue para o resto do corpo.", "Polvo esticando os tentáculos", "octopus tentacles", "1 para o corpo"),
        ("E o sangue dele é azul, por causa do cobre.", "Água azul profunda com luz", "deep blue ocean", "sangue azul"),
        ("Cada braço consegue sentir o gosto do que toca.", "Tentáculo tocando uma pedra", "octopus arm rock", "braços que sentem gosto"),
        ("Agora toda vez que vir um polvo, lembre: três corações.", "Polvo olhando para a câmera", "octopus eye", "3 corações"),
    ]),
    "en": ("Octopuses have three hearts", "3 HEARTS?!", [
        ("Did you know an octopus has three hearts?", "Octopus swimming on the sea floor", "octopus underwater", "3 hearts"),
        ("Two of them pump blood to the gills.", "Close-up of octopus gills", "octopus close up", "2 for breathing"),
        ("The third one pumps blood to the rest of the body.", "Octopus stretching its arms", "octopus tentacles", "1 for the body"),
        ("And its blood is blue, because of copper.", "Deep blue water with light", "deep blue ocean", "blue blood"),
        ("Each arm can taste what it touches.", "Arm touching a rock", "octopus arm rock", "arms that taste"),
        ("So next time you see an octopus, remember: three hearts.", "Octopus looking at the camera", "octopus eye", "3 hearts"),
    ]),
}
DEMO["es"] = DEMO["en"]


def roteiro_demo(molde: MoldeDados) -> Roteiro:
    titulo, thumb, cenas = DEMO.get(molde.idioma, DEMO["pt"])
    return Roteiro(titulo=titulo, texto_thumb=thumb, cenas=[
        CenaRoteiro(narracao=n, visual=v, busca_banco=b, texto_tela=t, duracao_s=3.5,
                    capitulo=("Introdução" if i == 0 else "Os três corações" if i == 1 else "Curiosidades" if i == 3 else ""))
        for i, (n, v, b, t) in enumerate(cenas)])


def metadados_demo(molde: MoldeDados, roteiro: Roteiro) -> Metadados:
    t = roteiro.titulo
    return Metadados(
        titulos=[t, f"{t}: a explicação", f"O segredo do polvo: {t.lower()}"][:3],
        descricao=f"{t}. Um vídeo de exemplo feito pelo LampWorks no modo demo.",
        tags=["polvo", "curiosidades", "animais", "oceano", "ciência"],
        hashtags=["#curiosidades", "#animais"] + (["#shorts"] if molde.formato == "short" else []),
        texto_thumb=roteiro.texto_thumb)
