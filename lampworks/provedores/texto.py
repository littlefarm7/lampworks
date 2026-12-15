"""Provedor de IA de texto. Padrão: Claude (API da Anthropic, SDK oficial).

Dois níveis de modelo, trocáveis no .env:
- barato (LAMPWORKS_MODELO_BARATO): tarefas simples, como gerar ângulos.
- forte  (LAMPWORKS_MODELO_FORTE): roteiro (Fase 4).
Cada chamada devolve quanto custou em reais (princípio 5: custo visível).
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from typing import Literal, Type, TypeVar

from pydantic import BaseModel

from lampworks.config import ler_chave

T = TypeVar("T", bound=BaseModel)
Nivel = Literal["barato", "forte"]

MODELOS_PADRAO = {"barato": "claude-haiku-5-5", "forte": "claude-opus-5-5"}

# Preço em dólares por 1 milhão de tokens (entrada, saída).
PRECOS_USD = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}
# Modelos que aceitam o "plano B" do servidor quando recusam um pedido.
COM_FALLBACK = {"claude-opus-5-5", "claude-sonnet-5-5"}


class SemProvedor(Exception):
    pass


class ErroIA(Exception):
    pass


@dataclass
class RespostaIA:
    dados: BaseModel
    provedor: str
    modelo: str
    tokens_entrada: int
    tokens_saida: int
    custo_brl: float


def cotacao_dolar() -> float:
    try:
        return float(ler_chave("LAMPWORKS_DOLAR").replace(",", ".") or 5.5)
    except ValueError:
        return 5.5


def modelo(nivel: Nivel) -> str:
    nome = "LAMPWORKS_MODELO_FORTE" if nivel == "forte" else "LAMPWORKS_MODELO_BARATO"
    return ler_chave(nome) or MODELOS_PADRAO[nivel]


def modelo_roteiro() -> str:
    """Modo completo usa o modelo forte; modo econômico usa um modelo mais barato."""
    if (ler_chave("LAMPWORKS_MODO") or "completo").lower().startswith("econ"):
        return ler_chave("LAMPWORKS_MODELO_ECONOMICO") or "claude-sonnet-5-5"
    return modelo("forte")


def custo_brl(nome_modelo: str, entrada: int, saida: int) -> float:
    preco_in, preco_out = PRECOS_USD.get(nome_modelo, (0.0, 0.0))
    usd = entrada / 1e6 * preco_in + saida / 1e6 * preco_out
    return round(usd * cotacao_dolar(), 6)


MENSAGEM_AGENTE = ("O LampWorks está no modo agente: quem escreve é o seu agente (Hermes), "
                   "não a API paga. Peça ao Hermes (ferramentas instrucoes_roteiro e produzir_com_roteiro) "
                   "ou troque para o modo API em Configurações.")


def modo_ia() -> str:
    """'agente' (padrão): o app nunca chama IA paga; quem pensa e escreve é o agente (Hermes).
    'api': o próprio app chama a API do Claude com a chave salva."""
    return "api" if (ler_chave("LAMPWORKS_MODO_IA") or "agente").strip().lower() == "api" else "agente"


def provedor_disponivel() -> str | None:
    if modo_ia() != "api":
        return None
    return "anthropic" if ler_chave("ANTHROPIC_API_KEY") else None


async def gerar_estruturado(sistema: str, pedido: str, formato: Type[T],
                            nivel: Nivel = "barato", esforco: str = "low",
                            imagens: list[bytes] | None = None,
                            modelo_nome: str | None = None) -> RespostaIA:
    """Pede à IA uma resposta que segue o modelo `formato` (JSON validado).

    `imagens` (JPEG) vão antes do texto, para tarefas de visão.
    """
    if modo_ia() != "api":
        raise SemProvedor(MENSAGEM_AGENTE)
    if provedor_disponivel() != "anthropic":
        raise SemProvedor("Configure a chave do Claude em Configurações para usar a IA.")

    import anthropic

    nome = modelo_nome or modelo(nivel)
    cliente = anthropic.AsyncAnthropic(api_key=ler_chave("ANTHROPIC_API_KEY"))
    conteudo: list[dict] = [
        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                     "data": base64.standard_b64encode(img).decode()}}
        for img in (imagens or [])
    ]
    conteudo.append({"type": "text", "text": pedido})
    args = dict(model=nome, max_tokens=16000, system=sistema,
                messages=[{"role": "user", "content": conteudo}],
                output_format=formato, output_config={"effort": esforco})
    try:
        if nome in COM_FALLBACK:
            resp = await cliente.beta.messages.parse(
                betas=["server-side-fallback-2026-07-01"], fallbacks="default", **args)
        else:
            resp = await cliente.messages.parse(**args)
    except anthropic.AuthenticationError as e:
        raise ErroIA("A chave do Claude foi recusada. Teste-a em Configurações.") from e
    except anthropic.RateLimitError as e:
        raise ErroIA("Limite de uso do Claude atingido. Tente de novo em alguns minutos.") from e
    except anthropic.APIConnectionError as e:
        raise ErroIA("Sem conexão com o Claude. Confira sua internet.") from e
    except anthropic.APIStatusError as e:
        raise ErroIA(f"O Claude respondeu com erro {e.status_code}.") from e
    finally:
        await cliente.close()

    if resp.stop_reason == "refusal":
        raise ErroIA("O Claude recusou este pedido. Tente outro vídeo.")
    if resp.parsed_output is None:
        raise ErroIA("A resposta da IA veio incompleta. Tente de novo.")
    entrada, saida = resp.usage.input_tokens, resp.usage.output_tokens
    return RespostaIA(resp.parsed_output, "anthropic", resp.model, entrada, saida,
                      custo_brl(nome, entrada, saida))
