"""Roteiro e metadados. Quem escreve é o agente (Hermes com Claude); aqui ficam as regras e as conferências."""

from __future__ import annotations

import math
import re

from typing import Literal

from lampworks.producao.edicao import Momento
from pydantic import BaseModel, Field, field_validator, model_validator

from lampworks import direcao_visual, estilos
from lampworks.direcao_visual import FichaCena
from lampworks.moldes import MoldeDados

PALAVRAS_POR_SEGUNDO = 2.6  # narração em português na velocidade 1.0
IDIOMAS = {"pt": "português do Brasil", "en": "inglês dos EUA", "es": "espanhol latino"}


class ErroRoteiro(Exception):
    pass


ENTRADAS = ("nenhuma", "surgir", "deslizar_esquerda", "deslizar_direita", "subir", "descer", "crescer", "desenhar")
MOVIMENTOS = ("nenhum", "flutuar", "girar", "pulsar", "balancar", "atravessar")
CAMERAS = ("fixa", "zoom_in", "zoom_out", "pan_esquerda", "pan_direita", "subir", "descer")
TECNICAS = ("ilustracao", "animacao_2d", "3d", "hibrida", "foto")
EFEITOS = ("whoosh", "impacto", "clique", "mecanico", "sino", "vapor", "subida", "brilho")


TIPOS_CAMADA = ("svg", "personagem", "grafico_barras", "grafico_linha", "contador", "texto_cinetico", "mapa_rota",
                "linha_do_tempo", "hud", "particulas", "capacidade", "imagem", "video")


class Camada(BaseModel):
    """Uma camada da cena: um SVG fixo (desenho) ou uma primitiva animada quadro a quadro (tipo + dados)."""
    tipo: Literal[TIPOS_CAMADA] = "svg"  # type: ignore[valid-type]
    svg: str = Field("", max_length=300_000,
                     description="tipo 'svg': documento SVG completo (<svg viewBox='0 0 1920 1080'> no vídeo longo ou "
                                 "'0 0 1080 1920' no Short). Fundo transparente, menos na camada de fundo.")
    dados: dict = Field(default_factory=dict, description="parâmetros da primitiva (veja 'primitivas' nas instruções)")
    nome: str = Field("", max_length=60)
    profundidade: float = Field(0.5, ge=0, le=1, description="0 = fundo (mexe pouco), 1 = frente (mexe mais)")
    entrada: Literal[ENTRADAS] = "nenhuma"  # type: ignore[valid-type]
    movimento: Literal[MOVIMENTOS] = "nenhum"  # type: ignore[valid-type]
    atraso_s: float = Field(0.0, ge=0, le=60, description="Quando a camada entra, em segundos desde o início da cena")
    som: str = Field("", description="Efeito sonoro quando a camada entra: " + ", ".join(EFEITOS))
    na_tela: bool = Field(False, description="fixa na tela (título, número, crédito): não sofre zoom da câmera "
                                             "nem dos planos, então nunca é cortada num close")

    @model_validator(mode="after")
    def _conteudo(self):
        if self.tipo == "svg":
            if len(self.svg) < 20 or "<svg" not in self.svg[:2000].lower():
                raise ValueError("a camada precisa ser um documento SVG (<svg ...>)")
        elif self.tipo in ("imagem", "video"):
            arq = self.dados.get("arquivo")
            if not isinstance(arq, str) or not arq:
                raise ValueError(f"camada '{self.tipo}' precisa de dados.arquivo (PNG com transparência ou vídeo)")
            for campo, (lo, hi) in {"x": (-1, 2), "y": (-1, 2), "largura": (0.01, 3)}.items():
                v = self.dados.get(campo, 0.5 if campo != "largura" else 1.0)
                if not isinstance(v, (int, float)) or not lo <= v <= hi:
                    raise ValueError(f"dados.{campo} fora do intervalo ({lo} a {hi})")
        elif self.tipo == "capacidade":
            slug = self.dados.get("capacidade")
            if not isinstance(slug, str) or not slug:
                raise ValueError("camada 'capacidade' precisa de dados.capacidade (o slug) e dados.parametros")
            if not isinstance(self.dados.get("parametros", {}), dict):
                raise ValueError("dados.parametros precisa ser um objeto")
        else:
            from lampworks.producao import primitivas

            primitivas.validar(self.tipo, self.dados)
        return self

    @field_validator("som")
    @classmethod
    def _som(cls, v: str) -> str:
        if v and v not in EFEITOS:
            raise ValueError(f"efeito desconhecido: {v} (use {', '.join(EFEITOS)})")
        return v


class Quadro3D(BaseModel):
    em_s: float = Field(ge=0, le=600)
    posicao: list[float] | None = Field(None, min_length=3, max_length=3)
    rotacao: list[float] | None = Field(None, min_length=3, max_length=3)
    escala: list[float] | None = Field(None, min_length=3, max_length=3)


class Objeto3D(BaseModel):
    tipo: Literal["cubo", "esfera", "cilindro", "cone", "toro", "plano", "engrenagem", "texto", "boneco", "modelo"]
    nome: str = Field("", max_length=60)
    posicao: list[float] = Field(default_factory=lambda: [0, 0, 0], min_length=3, max_length=3)
    rotacao: list[float] = Field(default_factory=lambda: [0, 0, 0], min_length=3, max_length=3, description="graus")
    escala: list[float] = Field(default_factory=lambda: [1, 1, 1], min_length=3, max_length=3)
    cor: str = Field("#BBBBBB", pattern=r"^#[0-9A-Fa-f]{6}$")
    metal: float = Field(0.0, ge=0, le=1)
    rugosidade: float = Field(0.5, ge=0, le=1)
    emissao: float = Field(0.0, ge=0, le=100, description="brilho próprio (lâmpadas, metal em brasa)")
    vidro: bool = False
    texto: str = Field("", max_length=60)
    dentes: int = Field(16, ge=6, le=60, description="só engrenagem")
    arquivo: str = Field("", description="só modelo: caminho de um .glb, .gltf, .obj, .fbx ou .stl no computador")
    cor_pele: str = Field("#D9A77E", pattern=r"^#[0-9A-Fa-f]{6}$", description="só boneco")
    girar_eixo: Literal["", "x", "y", "z"] = ""
    girar_voltas: float = Field(0.0, ge=-20, le=20, description="voltas durante a cena")
    mover_ate: list[float] | None = Field(None, min_length=3, max_length=3, description="posição no fim da cena")
    quadros: list[Quadro3D] = Field(default_factory=list, max_length=30, description="quadros-chave livres")

    @model_validator(mode="after")
    def _modelo(self):
        if self.tipo == "modelo":
            from pathlib import Path

            caminho = Path(self.arquivo).expanduser()
            if caminho.suffix.lower() not in (".glb", ".gltf", ".obj", ".fbx", ".stl") or not caminho.is_file():
                raise ValueError(f"modelo 3D não encontrado ou formato não aceito: {self.arquivo}")
            self.arquivo = str(caminho)
        return self


class Luz3D(BaseModel):
    tipo: Literal["ponto", "area", "spot"] = "ponto"
    posicao: list[float] = Field(min_length=3, max_length=3)
    energia: float = Field(500, gt=0, le=100000)
    cor: str = Field("#FFFFFF", pattern=r"^#[0-9A-Fa-f]{6}$")
    mirar: list[float] | None = Field(None, min_length=3, max_length=3)


class Particulas3D(BaseModel):
    tipo: Literal["faiscas", "brasas", "poeira", "fumaca"]
    origem: list[float] = Field(default_factory=lambda: [0, 0, 1], min_length=3, max_length=3)
    raio: float = Field(1.0, gt=0, le=20)
    quantidade: int = Field(300, ge=1, le=5000)


class Cena3D(BaseModel):
    """Cena 3D declarativa: o LampWorks monta no Blender por script e renderiza."""
    objetos: list[Objeto3D] = Field(default_factory=list, max_length=60)
    ambiente: Literal["", "fabrica", "laboratorio", "cidade", "deserto", "estudio"] = ""
    fundo: str = Field("#101010", pattern=r"^#[0-9A-Fa-f]{6}$")
    chao: bool = True
    cor_chao: str = Field("#202020", pattern=r"^#[0-9A-Fa-f]{6}$")
    nevoa: float = Field(0.0, ge=0, le=1, description="névoa volumétrica (deixa o render mais lento)")
    cor_nevoa: str = Field("#B8B0A0", pattern=r"^#[0-9A-Fa-f]{6}$")
    particulas: list[Particulas3D] = Field(default_factory=list, max_length=4)
    luzes: list[Luz3D] = Field(default_factory=list, max_length=8)
    camera_posicao: list[float] = Field(default_factory=lambda: [6, -6, 4], min_length=3, max_length=3)
    camera_alvo: list[float] = Field(default_factory=lambda: [0, 0, 0.5], min_length=3, max_length=3)
    camera_ate: list[float] | None = Field(None, min_length=3, max_length=3, description="travelling: posição final")
    camera_alvo_ate: list[float] | None = Field(None, min_length=3, max_length=3)
    camera_orbita_graus: float = Field(0.0, ge=-360, le=360, description="giro da câmera em volta do alvo")
    lente_mm: float = Field(40, ge=12, le=200)
    desfoque_fundo: bool = False
    abertura: float = Field(2.0, ge=0.5, le=22, description="f-stop do desfoque (menor = mais desfoque)")
    luz_energia: float = Field(4.0, ge=0.1, le=50)
    luz_angulo: list[float] = Field(default_factory=lambda: [50, 10, 30], min_length=3, max_length=3)
    cor_luz: str = Field("#FFFFFF", pattern=r"^#[0-9A-Fa-f]{6}$")
    luz_preenchimento: float = Field(1.0, ge=0, le=5)
    filmico: bool = True

    @model_validator(mode="after")
    def _tem_algo(self):
        if not self.objetos and not self.ambiente:
            raise ValueError("a cena 3D precisa de objetos ou de um ambiente")
        return self


class SomCena(BaseModel):
    efeito: str
    em_s: float = Field(0.0, ge=0, le=600)

    @field_validator("efeito")
    @classmethod
    def _ef(cls, v: str) -> str:
        if v not in EFEITOS:
            raise ValueError(f"efeito desconhecido: {v} (use {', '.join(EFEITOS)})")
        return v


class Plano(BaseModel):
    """Um plano (shot) dentro da cena: o corte entre planos é seco, como na montagem de cinema."""
    peso: float = Field(1.0, gt=0, le=10, description="duração relativa dentro da cena")
    enquadramento: Literal["geral", "medio", "close", "detalhe"] = "geral"
    foco: list[float] = Field(default_factory=lambda: [0.5, 0.5], min_length=2, max_length=2,
                              description="ponto [x, y] (0 a 1) que fica no centro do plano")
    movimento: Literal["fixo", "aproximar", "afastar", "pan_esquerda", "pan_direita", "subir", "descer"] = "fixo"
    inclinacao: float = Field(0.0, ge=-12, le=12, description="câmera inclinada (graus), para tensão")


class Arte(BaseModel):
    """Direção visual da cena, executada pelos motores 2D e 3D do LampWorks."""
    tecnica: Literal[TECNICAS] = "animacao_2d"  # type: ignore[valid-type]
    camadas: list[Camada] = Field(default_factory=list, max_length=10)
    camera: Literal[CAMERAS] = "zoom_in"  # type: ignore[valid-type]
    curva: Literal["suave", "linear", "entrada", "saida"] = Field(
        "suave", description="aceleração da câmera e dos planos: suave, linear, entrada (acelera), saida (freia)")
    cena_3d: Cena3D | None = None
    sons: list[SomCena] = Field(default_factory=list, max_length=12)
    planos: list[Plano] = Field(default_factory=list, max_length=8,
                                description="vários planos na mesma cena (geral, médio, close...) com corte seco")
    ambiente: Literal["", "vento", "chuva", "fabrica", "noite", "oceano", "cidade", "fogo", "caverna"] = Field(
        "", description="ambiência sonora contínua da cena")
    intensidade: float = Field(0.5, ge=0, le=1, description="tensão da cena: guia a trilha (0 calma, 1 clímax)")

    @model_validator(mode="after")
    def _coerente(self):
        if self.tecnica in ("3d", "hibrida") and self.cena_3d is None:
            raise ValueError("técnica 3d/hibrida precisa de cena_3d")
        if self.tecnica in ("ilustracao", "animacao_2d") and not self.camadas:
            raise ValueError("ilustração e animação 2D precisam de pelo menos uma camada SVG")
        return self


class CenaRoteiro(BaseModel):
    narracao: str = Field(description="O que a voz fala nesta cena. Frases curtas.")
    visual: str = Field(description="Descrição da imagem da cena, em português")
    busca_banco: str = Field(description="2 a 4 palavras EM INGLÊS para buscar foto em banco de imagens")
    texto_tela: str = Field(description="Texto curto que aparece na tela (pode ser vazio)")
    duracao_s: float = Field(description="Duração aproximada da cena em segundos")
    capitulo: str = Field(default="", description="Nome do capítulo se esta cena abre um capítulo (vídeo longo)")
    imagem: str = Field(default="", description="Opcional: caminho de uma imagem local para esta cena "
                                                 "(se o agente gerou a imagem com ferramenta própria)")
    arte: Arte | None = Field(default=None, description="LEGADO 5.x: camadas SVG animadas e/ou cena 3D. "
                                                         "Sem arte nem imagem, a cena fica genérica e reprova na checagem.")
    direcao: FichaCena | None = Field(default=None, description=(
        "DIREÇÃO VISUAL 6.0: ficha da cena (o que ver, linguagem, câmera, luz, motor escolhido e plano B). "
        "Quando presente, é o padrão: o LampWorks coordena motores reais em vez de desenhar SVG."))


class Roteiro(BaseModel):
    titulo: str
    texto_thumb: str = Field(description="Texto da thumbnail, poucas palavras, em caixa alta")
    cenas: list[CenaRoteiro]
    imagem_thumb: str = Field(default="", description="Opcional: caminho de uma imagem local para o fundo da thumbnail")
    edicao: list[Momento] = Field(default_factory=list, max_length=400, description=(
        "ROTEIRO DE EDIÇÃO (separado da fala): momentos ancorados em palavras da narração, cada um com plano, câmera "
        "e curva, transição, texto animado, som e cor. Cenas sem momentos são editadas pelo Editor do LampWorks."))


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


# ---------- Quem escreve é o agente (Hermes) ----------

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
        "direcao_visual": guia_direcao_visual(),
        "arte": guia_arte(molde),
        "roteiro_de_edicao": guia_edicao(molde),
        "imagens": ("Opcional: se você tiver imagens próprias (ou geradas por uma ferramenta sua), ponha o caminho "
                    "em cenas[].imagem e roteiro.imagem_thumb. Cena sem arte e sem imagem reprova na checagem."),
        **_molde_livre(molde),
    }


def _molde_livre(molde: MoldeDados) -> dict:
    """5.2: o molde em texto livre (aba Moldes) e o anúncio do produto, quando existem."""
    saida: dict = {}
    livre = {"objetivo": molde.objetivo, "estilo_da_edicao": molde.estilo_edicao_texto,
             "estilo_da_thumbnail": molde.estilo_thumb, "observacoes": molde.observacoes}
    livre = {k: v for k, v in livre.items() if v}
    if livre:
        saida["molde_em_texto"] = {**livre, "regra": "Siga isto à risca; vale mais que os padrões acima quando conflitar."}
    if molde.produto or molde.link_afiliado:
        quando = (f"comece o anúncio por volta de {molde.anuncio_produto_s // 60}:{molde.anuncio_produto_s % 60:02d} "
                  "e feche com ele no encerramento" if molde.anuncio_produto_s else "anuncie no encerramento")
        saida["produto"] = {
            "nome": molde.produto, "preco": molde.produto_preco, "link": molde.link_afiliado,
            "quando": quando,
            "como": ("Anúncio natural, ligado ao assunto do vídeo (o problema que o produto resolve), 15–30 s, sem "
                     "promessa falsa. Para as cenas do anúncio, chame capturar_pagina_produto(molde_id) e use a "
                     "captura da página de vendas como cenas[].imagem. Ponha o link no início da descrição."),
        }
    return saida


def guia_edicao(molde: MoldeDados) -> dict:
    """Como escrever o roteiro de edição (roteiro.edicao): a linha do tempo do editor, separada da fala."""
    from lampworks.producao import edicao

    curto = molde.formato == "short"
    return {
        "o_que_e": ("Lista de momentos. Cada um começa numa PALAVRA da narração (cena + índice da palavra) e diz o "
                    "que o espectador vê: visual, enquadramento, foco, câmera, curva, transição de entrada, texto "
                    "animado, número, som e cor, e o porquê. O motor é o HyperFrames (HTML + GSAP, local)."),
        "obrigatorio": ("Todo vídeo tem roteiro de edição. Cena sem momentos é editada pelo Editor do LampWorks; "
                        "se o seu tiver problema grave (texto sem tempo de leitura, trecho morto) ele é refeito."),
        "vocabulario": {"visual": list(edicao.VISUAIS), "enquadramento": list(edicao.ENQUADRAMENTOS),
                        "camera": list(edicao.CAMERAS), "curva": edicao.CURVAS, "transicao": list(edicao.TRANSICOES),
                        "texto.estilo": list(edicao.ESTILOS_TEXTO), "texto.posicao": list(edicao.POSICOES),
                        "som": list(edicao.SONS)},
        "regras_de_editor": [
            "O plano muda NA palavra que dá motivo (nome, número, virada, pergunta), nunca no meio de uma ideia.",
            f"Planos de {'1 a 2,5 s' if curto else '2 a 5 s'} com movimento dentro (câmera, punch-in, texto). "
            "Mais de 3 s sem nada mudando é trecho morto.",
            "3 a 5 tipos de transição no vídeo, cada uma com causa na tela; no máximo 1/3 das emendas entre cenas é "
            "corte seco; nunca a mesma câmera duas vezes seguidas.",
            "Curva por papel: chegada = 'chegada' (expo.out), câmera = 'suave' (power2.inOut), saída/zoom através = "
            "'acelera' (power3.in). A mesma curva em tudo deixa o vídeo com cara de gerado.",
            "Texto pousa na palavra e fica parado: 0,5 s + 0,3 s por palavra; o último fica 2 s ou mais. Uma palavra "
            "de destaque por frase, na cor de acento.",
            "Quadro 0 já é o gancho (é a thumbnail no feed): imagem forte + frase curta, nunca tela vazia.",
            "Número dito vira visual 'numero' (conta até o valor e pousa com 'pop').",
            "Som só com causa: whoosh/swoosh em whip/push/zoom; pop em número; impacto no gancho; um 'riser' antes do "
            "pagamento. Alterne whoosh e swoosh.",
            "Proibido (cara de vídeo gerado): tudo entrando igual (fade + subir), texto que continua se mexendo depois "
            "de pousar, flutuar/pulsar como movimento, fundo escuro vazio com coisinhas no meio, três cartões lado a "
            "lado, brilho e partículas de enfeite.",
        ],
        "exemplo": [{"cena": 0, "na_palavra": 0, "visual": "cena", "enquadramento": "medio", "camera": "push_in",
                     "curva": "suave", "transicao": "corte",
                     "texto": {"conteudo": "A LUA ESTÁ FUGINDO", "estilo": "impacto", "posicao": "centro",
                               "destaque": "fugindo"}, "som": ["impacto"], "porque": "gancho no quadro 0"},
                    {"cena": 0, "na_palavra": 6, "visual": "numero", "enquadramento": "close", "camera": "deriva",
                     "transicao": "punch_in", "numero": {"valor": 3.8, "casas": 1, "sufixo": " CM",
                                                         "rotulo": "por ano"}, "som": ["pop"]},
                    {"cena": 1, "na_palavra": 0, "visual": "cena", "enquadramento": "geral", "camera": "pan_direita",
                     "curva": "suave", "transicao": "whip", "som": ["swoosh"], "porque": "muda de lugar"}],
    }


def guia_direcao_visual() -> dict:
    """Guia da direção visual por cena (6.0): o padrão deixa de ser SVG e passa a ser ficha + motor."""
    g = direcao_visual.guia()
    g["como_usar_no_roteiro"] = (
        "Em cada cena, escreva cenas[].direcao com a ficha (o campo direcao aceita o mesmo objeto). "
        "Para produzir pelo fluxo 6.0, crie o projeto audiovisual (criar_projeto_audiovisual) com o roteiro: "
        "cada cena vira uma ficha em cenas/NN/ficha.json e segue dirigir_cena → produzir_cena → previa_cena → "
        "avaliar_cena → reconstruir_cena → montar_no_filmcraft.")
    g["arte_legado"] = (
        "O formato antigo cenas[].arte (camadas SVG / cena_3d) continua aceito para o fluxo legado da 5.x, "
        "mas não é mais o padrão: use SVG só quando a cena pedir desenho vetorial de verdade (animação 2D).")
    return g


def guia_arte(molde: MoldeDados) -> dict:
    """LEGADO 5.x: como o agente desenha cada cena em SVG/3D (use a direção visual 6.0 como padrão)."""
    from lampworks.producao import motor3d

    w, h = (1080, 1920) if molde.formato == "short" else (1920, 1080)
    return {
        "legado": "Formato 5.x. Na 6.0 o padrão é cenas[].direcao (veja direcao_visual): o agente escolhe a "
                  "linguagem e o motor; SVG só quando a cena pede ilustração/animacão 2D de verdade.",
        "obrigatorio": "Toda cena precisa da ficha de direção visual (cenas[].direcao) ou, no fluxo legado, de "
                       "arte (cenas[].arte) ou imagem (cenas[].imagem). A cena mostra o que a narração diz: objetos, "
                       "lugares, pessoas e dados daquele momento, nunca um fundo genérico.",
        "viewBox": f"0 0 {w} {h}",
        "camadas": ("Cada camada é um <svg> completo com esse viewBox. Use 2 a 5 camadas: fundo (profundidade 0, "
                    "com <rect> cobrindo tudo), elementos do meio (0.4–0.7) e destaque na frente (0.8–1). "
                    "Desenhe com path, rect, circle, polygon, gradientes e text. Fontes disponíveis: "
                    "Anton, Montserrat, Poppins, Archivo Black, Abril Fatface, Patrick Hand, Old Standard TT, "
                    "Press Start 2P, Share Tech Mono, VT323, Rye, Audiowide."),
        "area_da_legenda": ("A legenda fica no " + molde.legenda.posicao + "; não ponha texto importante ali."),
        "primitivas": {
            "como": ("Além do SVG fixo, uma camada pode ser {tipo: <primitiva>, dados: {...}}: o LampWorks desenha "
                     "quadro a quadro. Use para ação de verdade: personagem andando, falando, apontando; gráfico que "
                     "cresce; número que conta; texto que entra palavra a palavra; rota sendo traçada; partículas."),
            "tipos": {nome: sorted(esq.get("properties", {}).keys())
                      for nome, esq in __import__("lampworks.producao.primitivas", fromlist=["x"]).esquemas().items()},
            "personagem": "acao: parado, andar, correr, acenar, apontar, falar, pensar, comemorar, assustado, trabalhar; "
                          "expressao: neutro, feliz, triste, surpreso, bravo, pensativo; andar_ate faz andar pela cena.",
            "particulas": "fumaca, poeira, chuva, neve, faiscas, brasas, bolhas, vapor",
        },
        "planos": ("arte.planos divide a cena em planos com corte seco: enquadramento geral, medio, close ou detalhe, "
                   "foco [x, y], movimento (aproximar, afastar, pan, subir, descer) e inclinação. Use 2 ou 3 planos em "
                   "cenas com mais de 6 s para o ritmo não cair. Títulos, números e créditos levam \"na_tela\": true para não "
                   "serem cortados nos closes. Não ponha texto no terço de baixo: lá ficam as legendas."),
        "som": ("arte.ambiente (vento, chuva, fabrica, noite, oceano, cidade, fogo, caverna) toca embaixo da cena; "
                "arte.intensidade (0 a 1) guia a trilha: suba até o clímax e desça no fechamento."),
        "entradas": list(ENTRADAS), "movimentos": list(MOVIMENTOS), "cameras": list(CAMERAS),
        "efeitos_sonoros": list(EFEITOS),
        "estilo": (f"Molde: estilo de edição '{molde.estilo_edicao}', paleta {', '.join(molde.paleta) or 'livre'}. "
                   "Mantenha o mesmo traço e as mesmas cores em todas as cenas do vídeo."),
        "3d": {"disponivel": motor3d.disponivel()["disponivel"],
               "como": ("tecnica '3d' (só 3D) ou 'hibrida' (3D no fundo + camadas por cima) com cena_3d: "
                        "ambiente pronto (fabrica, laboratorio, cidade, deserto, estudio), objetos (cubo, esfera, "
                        "cilindro, cone, toro, plano, engrenagem, texto, boneco que anda, modelo de arquivo .glb/.obj), "
                        "material (cor, metal, rugosidade, emissao, vidro), girar, mover_ate, quadros-chave, luzes, "
                        "partículas (faiscas, brasas, poeira, fumaca), névoa, câmera em órbita ou travelling "
                        "(camera_ate) e desfoque de fundo. Renderizar 3D na CPU leva minutos: use nas cenas que ganham "
                        "com volume e profundidade.")},
        "exemplo": {"tecnica": "animacao_2d", "camera": "zoom_in", "camadas": [
            {"nome": "céu", "profundidade": 0,
             "svg": f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {w} {h}'><rect width='{w}' height='{h}' fill='#e8dcc2'/></svg>"},
            {"nome": "locomotiva", "profundidade": 0.6, "entrada": "deslizar_direita", "som": "vapor",
             "svg": f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {w} {h}'><rect x='{w * .3:.0f}' "
                    f"y='{h * .45:.0f}' width='{w * .35:.0f}' height='{h * .18:.0f}' fill='#2b2b2b'/>"
                    f"<circle cx='{w * .38:.0f}' cy='{h * .66:.0f}' r='{min(w, h) * .06:.0f}' fill='#111'/></svg>"}],
            "sons": [{"efeito": "sino", "em_s": 1.5}]},
        "corrigir": "Se uma cena reprovar, mande só ela de novo com corrigir_cena(video_id, cena, {...}).",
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
    from lampworks.producao import arte_demo

    titulo, thumb, cenas = DEMO.get(molde.idioma, DEMO["pt"])
    w, h = (1080, 1920) if molde.formato == "short" else (1920, 1080)
    return Roteiro(titulo=titulo, texto_thumb=thumb, cenas=[
        CenaRoteiro(narracao=n, visual=v, busca_banco=b, texto_tela=t, duracao_s=3.5, arte=arte_demo.arte(i, w, h),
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
