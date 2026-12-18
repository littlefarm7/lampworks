"""Direção visual por cena (6.0): a ficha que todo mundo lê antes de produzir.

O LampWorks deixou de desenhar o vídeo: cada cena recebe uma **ficha** dizendo o que o espectador
precisa ver, em que linguagem (arquivo real, reconstrução 3D, animação 2D, motion graphics ou
híbrida), câmera, movimento, luz, paleta, duração, som, **motor escolhido** e **plano B**.

Regra de ouro: assunto real → arquivo real ou reconstrução 3D; dado → gráfico/motion graphics;
nunca formas genéricas no lugar do objeto. O padrão deixa de ser SVG.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from lampworks.motores import ORDEM as MOTORES

LINGUAGENS = ("arquivo", "reconstrucao_3d", "animacao_2d", "motion_graphics", "hibrida")
MOTORES_CENA = ("arquivo", "blender", "effectcraft", "anicraft", "hyperframes", "ffmpeg")
MOTORES_POR_LINGUAGEM: dict[str, tuple[str, ...]] = {
    "arquivo": ("arquivo", "ffmpeg"),
    "reconstrucao_3d": ("blender", "arquivo", "ffmpeg"),
    "animacao_2d": ("anicraft", "hyperframes", "ffmpeg"),
    "motion_graphics": ("effectcraft", "hyperframes", "ffmpeg"),
    "hibrida": ("blender", "arquivo", "effectcraft", "hyperframes", "ffmpeg"),
}
REGRAS = [
    "Assunto real (pessoa, lugar, objeto, animal, evento) → arquivo real (filmagem/foto com licença) ou "
    "reconstrução 3D (Blender). Nunca formas genéricas no lugar do objeto.",
    "Dado, número, comparação → gráfico/motion graphics (EffectCraft ou HyperFrames), não desenho abstrato.",
    "Conceito abstrato → motion graphics ou 3D; o banco de arquivo só entra quando mostra o assunto de verdade.",
    "Toda ficha diz o MOTOR escolhido e um PLANO B diferente. Sem o motor principal instalado, o plano B entra "
    "sozinho e fica registrado no relatório da cena.",
    "Cena sem arte no formato antigo (SVG) não é mais o padrão: quem decide a técnica é a direção visual.",
]

PALAVRAS_DADO = re.compile(
    r"(\d|%|por cento|metade|dobro|triplo|mais que|menos que|maior que|menor que|comparaç|média|"
    r"quantos|quantas|gráfico|taxa|porcentagem)", re.IGNORECASE)
PALAVRAS_3D = re.compile(r"(3d|volume|profundidade|dentro de|estrutura|máquina|motor|engrenagem|nave|planeta|"
                         r"átomo|célula|corpo humano|anatomia|corte transversal|corte lateral)", re.IGNORECASE)
PALAVRAS_ANIMACAO = re.compile(r"(desenho|ilustração|cartoon|quadrinho|personagem|explicar passo|passo a passo)", re.IGNORECASE)


class FichaCena(BaseModel):
    """Direção visual de uma cena: o que ver, como, em que linguagem, com qual motor e plano B."""

    objetivo: str = Field(default="", max_length=400, description="o que a cena precisa fazer na história")
    o_que_ver: str = Field(default="", max_length=600, description="o que o espectador precisa ver nesta cena")
    linguagem: Literal[LINGUAGENS] = "arquivo"  # type: ignore[valid-type]
    camera: str = Field(default="parado", max_length=120, description="plano e movimento de câmera")
    movimento: str = Field(default="", max_length=200, description="o que se mexe dentro do plano")
    luz: str = Field(default="", max_length=120)
    paleta: list[str] = Field(default_factory=list, max_length=5, description="cores hex que a cena deve usar")
    duracao_s: float = Field(default=4.0, ge=0.3, le=120)
    som: str = Field(default="", max_length=200, description="ambiente, trilha ou efeito da cena")
    motor: str = Field(default="", description="motor principal (arquivo, blender, effectcraft, anicraft, hyperframes, ffmpeg)")
    plano_b: str = Field(default="", description="motor de reserva, diferente do principal")
    busca: str = Field(default="", max_length=200, description="consulta EM INGLÊS para banco de mídia/ativos 3D")
    texto: str = Field(default="", max_length=200, description="texto curto na tela, se houver")
    notas: str = Field(default="", max_length=500)
    dados: dict = Field(default_factory=dict, description="parâmetros do motor: cena_3d, operacoes, midia, html...")

    @field_validator("paleta")
    @classmethod
    def _cores(cls, v: list[str]) -> list[str]:
        for c in v:
            if not isinstance(c, str) or not re.match(r"^#[0-9A-Fa-f]{6}$", c):
                raise ValueError(f"cor de paleta inválida: {c!r} (use #RRGGBB)")
        return v

    @field_validator("motor", "plano_b")
    @classmethod
    def _motor_valido(cls, v: str) -> str:
        v = (v or "").strip().lower()
        if v and v not in MOTORES_CENA:
            raise ValueError(f"motor desconhecido: {v!r}. Use um de: {', '.join(MOTORES_CENA)}")
        return v

    @model_validator(mode="after")
    def _completar(self):
        cadeia = MOTORES_POR_LINGUAGEM[self.linguagem]
        if not self.motor:
            self.motor = cadeia[0]
        if self.motor not in cadeia:
            raise ValueError(
                f"o motor '{self.motor}' não combina com a linguagem '{self.linguagem}'. "
                f"Para {self.linguagem}, use: {', '.join(cadeia)}"
            )
        if not self.plano_b:
            self.plano_b = next((m for m in cadeia if m != self.motor), "ffmpeg")
        if self.plano_b == self.motor:
            raise ValueError("o plano B precisa ser um motor diferente do principal")
        return self


def _consulta_para_busca(visual: str, busca: str = "") -> str:
    if busca and busca.strip():
        return busca.strip()[:200]
    limpo = re.sub(r"[^\w\s-]", " ", visual or "").strip()
    return " ".join(limpo.split()[:5])[:120]


def sugerir(visual: str = "", narracao: str = "", busca: str = "", duracao_s: float = 4.0,
            texto: str = "", formato: str = "longo") -> FichaCena:
    """Ficha inicial a partir do visual e da narração (o agente revisa e completa)."""
    base = f"{visual} {narracao}".strip()
    alvo = _consulta_para_busca(visual, busca) or "documentary b-roll"
    if PALAVRAS_DADO.search(base):
        linguagem, motor, plano_b = "motion_graphics", "effectcraft", "hyperframes"
        if PALAVRAS_3D.search(visual):
            linguagem, motor, plano_b = "hibrida", "blender", "effectcraft"
    elif PALAVRAS_3D.search(visual):
        linguagem, motor, plano_b = "reconstrucao_3d", "blender", "arquivo"
    elif PALAVRAS_ANIMACAO.search(visual):
        linguagem, motor, plano_b = "animacao_2d", "anicraft", "hyperframes"
    else:
        linguagem, motor, plano_b = "arquivo", "arquivo", "ffmpeg"
    return FichaCena(
        objetivo=(narracao or visual or "")[:400],
        o_que_ver=(visual or narracao or "")[:600],
        linguagem=linguagem, motor=motor, plano_b=plano_b, busca=alvo,
        duracao_s=max(0.3, min(120.0, float(duracao_s or 4.0))),
        texto=(texto or "")[:200],
        camera="aproximar devagar" if formato == "longo" else "aproximar",
        movimento="movimento real dentro do plano (água, vento, pessoas, câmera)" if linguagem == "arquivo" else "",
    )


def validar(ficha: FichaCena | dict, disponiveis: list[str] | None = None) -> dict:
    """Confere a ficha e diz qual motor será usado de fato (principal ou plano B)."""
    if isinstance(ficha, dict):
        ficha = FichaCena.model_validate(ficha)
    problemas: list[str] = []
    avisos: list[str] = []
    if not ficha.o_que_ver.strip() and not ficha.objetivo.strip():
        problemas.append("A ficha precisa dizer o que o espectador deve ver (o_que_ver) ou o objetivo.")
    if ficha.linguagem == "arquivo" and not ficha.busca.strip():
        problemas.append("Linguagem 'arquivo' precisa de 'busca' (consulta em inglês para o banco de mídia).")
    if ficha.linguagem == "reconstrucao_3d" and not ficha.dados.get("cena_3d"):
        problemas.append("Linguagem 'reconstrucao_3d' precisa de dados.cena_3d (objetos/ambiente no formato 3D).")
    if ficha.motor == "blender" and not ficha.dados.get("cena_3d"):
        problemas.append("Motor 'blender' precisa de dados.cena_3d.")
    if ficha.motor in ("effectcraft", "anicraft", "hyperframes") and not ficha.dados.get("operacoes") \
            and not ficha.dados.get("html") and not ficha.dados.get("midia"):
        avisos.append(f"Sem dados.operacoes/html/midia: o motor '{ficha.motor}' vai gerar uma cena simples "
                      "(ou o plano B entra).")
    motor_efetivo = ficha.motor
    reserva = False
    if disponiveis is not None:
        if ficha.motor not in disponiveis:
            if ficha.plano_b in disponiveis:
                motor_efetivo, reserva = ficha.plano_b, True
                avisos.append(f"Motor '{ficha.motor}' não está instalado; será usado o plano B '{ficha.plano_b}'.")
            else:
                cadeia = MOTORES_POR_LINGUAGEM[ficha.linguagem]
                alternativo = next((m for m in (ficha.plano_b, *cadeia) if m in disponiveis), None)
                if alternativo:
                    motor_efetivo, reserva = alternativo, True
                    avisos.append(f"Motor '{ficha.motor}' e plano B '{ficha.plano_b}' não estão instalados; "
                                  f"será usado '{alternativo}'.")
                else:
                    problemas.append(f"Nenhum motor disponível para a cena (pedido: {ficha.motor}, "
                                     f"plano B: {ficha.plano_b}).")
    return {"ok": not problemas, "problemas": problemas, "avisos": avisos, "ficha": ficha.model_dump(),
            "motor": motor_efetivo, "motor_pedido": ficha.motor, "plano_b": ficha.plano_b,
            "usou_plano_b": reserva}


def guia() -> dict:
    """Guia curto para o agente escrever a ficha de cada cena."""
    return {
        "o_que_e": "Direção visual por cena (6.0): antes de produzir, cada cena recebe uma ficha. O padrão deixa "
                   "de ser SVG: o agente escolhe a linguagem e o motor; os motores fazem.",
        "regras": REGRAS,
        "linguagens": list(LINGUAGENS),
        "motores_por_linguagem": {k: list(v) for k, v in MOTORES_POR_LINGUAGEM.items()},
        "campos": {
            "objetivo": "o que a cena precisa fazer na história",
            "o_que_ver": "o que o espectador precisa ver (assunto concreto, nunca 'formas abstratas')",
            "linguagem": "arquivo | reconstrucao_3d | animacao_2d | motion_graphics | hibrida",
            "camera": "plano e movimento (ex.: close, aproximar devagar, travelling lateral)",
            "movimento": "o que se mexe dentro do plano (movimento real)",
            "luz": "clima de luz", "paleta": ["#RRGGBB"], "duracao_s": "segundos",
            "som": "ambiente/efeito da cena", "motor": "motor principal", "plano_b": "motor de reserva (diferente)",
            "busca": "consulta EM INGLÊS para banco de mídia/ativos 3D",
            "texto": "texto curto na tela, se houver",
            "dados": "parâmetros do motor: cena_3d (Blender), operacoes (EffectCraft/AniCraft), midia, html...",
        },
        "ordem": "dirigir_cena(projeto_id, cena, ficha) → produzir_cena(projeto_id, cena) → previa_cena → "
                 "(você olha a folha de quadros) → avaliar_cena → se reprovar: reconstruir_cena → "
                 "montar_no_filmcraft.",
        "exemplo": {
            "objetivo": "mostrar o tamanho real de uma baleia-azul",
            "o_que_ver": "mergulhador ao lado de uma baleia-azul de verdade, no oceano",
            "linguagem": "arquivo", "camera": "plano aberto, descendo devagar",
            "movimento": "a baleia nadando e o mergulhador se movendo na água",
            "luz": "luz do sol entrando pela superfície", "paleta": ["#0b3d5c", "#9fd3e8", "#ffffff"],
            "duracao_s": 4.5, "som": "ambiente de oceano", "motor": "arquivo", "plano_b": "ffmpeg",
            "busca": "blue whale diver underwater", "texto": "",
            "dados": {},
        },
        "motores_instalados": "consulte motores_disponiveis antes de escolher o motor e o plano B",
    }
