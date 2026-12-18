"""Camada de motores do LampWorks 6.0.

Um adaptador por software, todos com a mesma interface (`detectar`, `capacidades`, `criar_projeto`,
`executar`, `previa`, `renderizar`, `erros`, `cancelar`). O agente escolhe o motor pela ficha de
direção visual; o LampWorks valida, executa em caixa de areia e registra cada operação.
"""

from __future__ import annotations

from pathlib import Path

from lampworks.motores.anicraft import MotorAniCraft
from lampworks.motores.arquivo import MotorArquivo
from lampworks.motores.ativos3d import MotorAtivos3D
from lampworks.motores.base import ErroMotor, Motor, MotorNaoInstalado, Operacao, resolver_caminho
from lampworks.motores.blender import MotorBlender
from lampworks.motores.effectcraft import MotorEffectCraft
from lampworks.motores.ffmpeg import MotorFfmpeg
from lampworks.motores.filmcraft import MotorFilmCraft
from lampworks.motores.hyperframes import MotorHyperFrames

# Ordem de apresentação (também é a ordem de preferência quando há empate)
ORDEM = ["arquivo", "ativos3d", "blender", "effectcraft", "anicraft", "filmcraft", "ffmpeg", "hyperframes"]
_CLASSES: dict[str, type[Motor]] = {
    "arquivo": MotorArquivo,
    "ativos3d": MotorAtivos3D,
    "blender": MotorBlender,
    "effectcraft": MotorEffectCraft,
    "anicraft": MotorAniCraft,
    "filmcraft": MotorFilmCraft,
    "ffmpeg": MotorFfmpeg,
    "hyperframes": MotorHyperFrames,
}
_INSTANCIAS: dict[str, Motor] = {}


def obter(nome: str) -> Motor:
    """Instância única do adaptador (mantém estado/log por projeto em arquivo)."""
    chave = (nome or "").strip().lower()
    if chave not in _CLASSES:
        raise ErroMotor(f"motor desconhecido: {nome}. Motores: {', '.join(ORDEM)}")
    if chave not in _INSTANCIAS:
        _INSTANCIAS[chave] = _CLASSES[chave]()
    return _INSTANCIAS[chave]


def todos() -> list[Motor]:
    return [obter(n) for n in ORDEM]


def listar() -> list[dict]:
    """Estado de todos os motores neste computador, com capacidades e o que falta."""
    saida = []
    for motor in todos():
        estado = motor.detectar()
        estado["capacidades"] = motor.capacidades()
        saida.append(estado)
    return saida


def disponiveis() -> list[str]:
    return [m.nome for m in todos() if m.detectar().get("instalado")]


def resumo() -> dict:
    """Visão curta para o agente: o que está pronto e o que falta."""
    estados = listar()
    return {
        "motores": estados,
        "prontos": [e["motor"] for e in estados if e.get("instalado")],
        "faltando": {e["motor"]: e.get("faltando", []) for e in estados if not e.get("instalado")},
        "regra": "O agente escolhe o motor pela ficha de direção visual. Sem o motor principal, entra o plano B "
                 "(FFmpeg/HyperFrames sempre existem).",
        "instalacao": "FilmCraft, EffectCraft e AniCraft: versão fixa + SHA-256, só com o 'sim' da pessoa "
                      "(ferramenta instalar_motor). Blender: 4.2 LTS oficial (ou o do sistema).",
    }


def instalar_motor_externo(nome: str, confirmar: bool = False, plataforma: str | None = None, cliente=None) -> dict:
    """Instala FilmCraft/EffectCraft/AniCraft (pede confirmação; baixa da release oficial com SHA-256)."""
    from lampworks.motores import instalacao as mod_instalacao

    return mod_instalacao.instalar(nome, confirmar=confirmar, plataforma=plataforma, cliente=cliente)


def pasta_projetos() -> Path:
    from lampworks.config import pasta_dados
    from lampworks.motores.base import SUBPASTA_PROJETOS

    pasta = pasta_dados() / SUBPASTA_PROJETOS
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


__all__ = ["ErroMotor", "Motor", "MotorNaoInstalado", "Operacao", "resolver_caminho", "obter", "todos",
           "listar", "disponiveis", "resumo", "instalar_motor_externo", "ORDEM", "pasta_projetos"]
