"""Módulo 2 — Moldes: o perfil de cada canal. Todo vídeo do canal segue o Molde."""

from __future__ import annotations

import json
import re
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator
from sqlmodel import col, select

from lampworks import estilos
from lampworks.db import Ideia, Molde, MoldeVersao, agora, sessao

HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
HORA = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

VOZES_PADRAO = {  # Edge TTS (grátis)
    "pt": "pt-BR-AntonioNeural", "en": "en-US-GuyNeural", "es": "es-MX-JorgeNeural",
}
PROVEDORES_VOZ = ("edge", "piper")  # as duas são grátis
CATEGORIAS = {  # categorias do YouTube (ids oficiais)
    1: "Filmes e animação", 2: "Carros", 10: "Música", 15: "Animais", 17: "Esportes",
    19: "Viagens", 20: "Jogos", 22: "Pessoas e blogs", 23: "Comédia", 24: "Entretenimento",
    25: "Notícias e política", 26: "Guias e estilo", 27: "Educação", 28: "Ciência e tecnologia",
}


class Estrutura(BaseModel):
    gancho_3s: bool = True
    blocos: int = Field(3, ge=1, le=12)
    final: Literal["loop", "cta"] = "loop"
    cta: str = Field("", max_length=200)


class Voz(BaseModel):
    provedor: Literal["edge", "piper"] = "edge"
    voz: str = Field("pt-BR-AntonioNeural", max_length=80)
    velocidade: float = Field(1.0, ge=0.5, le=2.0)

    @model_validator(mode="before")
    @classmethod
    def _sem_voz_paga(cls, v):
        """Moldes antigos com voz paga (ElevenLabs/OpenAI) passam a usar o Edge, que é grátis."""
        if isinstance(v, dict) and v.get("provedor") not in (None, "edge", "piper"):
            v = {**v, "provedor": "edge", "voz": ""}
        return v


class LegendaMolde(BaseModel):
    fonte: str = Field("", max_length=60)  # vazio = fonte do estilo de edição
    posicao: Literal["topo", "centro", "baixo"] = "centro"
    caixa_alta: bool = True


class RegrasThumb(BaseModel):
    max_palavras: int = Field(4, ge=1, le=6)
    elemento: Literal["rosto", "objeto", "cena"] = "objeto"
    cores: list[str] = Field(default_factory=lambda: ["#FFD400", "#FFFFFF"])

    @field_validator("cores")
    @classmethod
    def _cores(cls, v):
        ruins = [c for c in v if not HEX.match(c)]
        if ruins:
            raise ValueError(f"cores inválidas: {', '.join(ruins)} (use #RRGGBB)")
        return [c.upper() for c in v][:5]


class Postagem(BaseModel):
    por_semana: int = Field(7, ge=0, le=70)
    horarios: list[str] = Field(default_factory=lambda: ["18:00"])
    fuso: str = "America/Sao_Paulo"

    @field_validator("horarios")
    @classmethod
    def _horarios(cls, v):
        ruins = [h for h in v if not HORA.match(h)]
        if ruins:
            raise ValueError(f"horários inválidos: {', '.join(ruins)} (use HH:MM)")
        return sorted(set(v))


class CanalIrmao(BaseModel):
    idioma: str = Field(min_length=2, max_length=5)
    nome_canal: str = Field(min_length=1, max_length=80)
    voz: str = ""


class Producao(BaseModel):
    """Como os vídeos do canal são acabados: perfil de exportação, cor e ritmo. Vale para todos os motores."""
    perfil: Literal["padrao", "cinematico", "alta"] = "padrao"
    resolucao_alta: Literal[1440, 2160] = 1440
    look: Literal["neutro", "quente", "frio", "preto_e_branco", "sepia", "alto_contraste", "desbotado", "noturno",
                  "medido"] = "neutro"
    cor_medida: dict[str, float] = Field(default_factory=dict, description="look 'medido': luz, contraste, "
                                         "saturacao e temperatura (vermelho - azul) que o vídeo final deve ter")
    curva_movimento: Literal["suave", "linear", "entrada", "saida"] = Field(
        "suave", description="aceleração da câmera: suave (começa e termina devagar), linear, entrada (acelera), "
                             "saida (freia)")
    receita: str = Field("", max_length=80, description="receita de estilo que deu origem a este Molde")
    granulacao: float = Field(0.0, ge=0, le=1)
    vinheta: bool = False
    barras_cinema: bool = False
    marca_dagua: str = Field("", max_length=40, description="texto discreto no canto (ex.: nome do canal)")
    ritmo_cena_s: float = Field(0.0, ge=0, le=60, description="duração média desejada da cena (0 = livre)")
    linguagem_visual: str = Field("", max_length=1500, description="direção de arte em texto: traço, cores, "
                                                                     "luz, câmera, tipografia; o agente segue isso")
    motores_preferidos: list[str] = Field(default_factory=list, description="ex.: ['personagem', 'grafico_barras', '3d']")
    estrutura_id: int | None = Field(None, description="estrutura narrativa aprendida que o roteiro segue")
    capacidades: list[str] = Field(default_factory=list, description="capacidades (nativas ou aprendidas) que este "
                                                                   "estilo usa, ex.: ['terminal_ascii', 'personagem_2d']")
    referencia_estudo_id: int | None = Field(None, description="estudo da referência que definiu este estilo")
    referencia_lock: bool = Field(False, description="máxima fidelidade à linguagem da referência (conteúdo original)")
    aprovado: bool = Field(True, description="Moldes criados por aprendizado nascem não aprovados até a pessoa ver")
    limitacoes: str = Field("", max_length=1500)
    exemplos: list[str] = Field(default_factory=list, description="vídeos de demonstração deste estilo")


class MoldeDados(BaseModel):
    nome_canal: str = Field(min_length=1, max_length=80)
    nicho: str = Field("", max_length=120)
    idioma: str = Field("pt", min_length=2, max_length=5)
    publico: str = Field("", max_length=200)
    tom_voz: str = Field("curioso, direto e animado", max_length=200)
    formato: Literal["short", "longo"] = "short"
    duracao_alvo_s: int = Field(45, ge=10, le=3600)
    estrutura: Estrutura = Estrutura()
    voz: Voz = Voz()
    estilo_edicao: str = "dinamico"
    paleta: list[str] = Field(default_factory=lambda: ["#FFD400", "#FFFFFF", "#111111"])
    legenda: LegendaMolde = LegendaMolde()
    clima_musica: str = Field("curiosa e animada", max_length=120)
    thumbnail: RegrasThumb = RegrasThumb()
    produto: str = Field("", max_length=200)
    link_afiliado: str = Field("", max_length=300)
    # 5.2: o molde em texto livre (o Hermes lê tudo isto antes de escrever)
    objetivo: str = Field("", max_length=800)
    estilo_edicao_texto: str = Field("", max_length=2000)
    estilo_thumb: str = Field("", max_length=1200)
    produto_preco: str = Field("", max_length=160)
    anuncio_produto_s: int = Field(0, ge=0, le=3600)  # 0 = só no fim; >0 = segundo em que o anúncio começa
    observacoes: str = Field("", max_length=2000)
    icone: str = Field("", max_length=8)
    cor: str = Field("#FF3B5C", max_length=7)
    palavras_proibidas: list[str] = Field(default_factory=list)
    postagem: Postagem = Postagem()
    feito_para_criancas: bool = False
    categoria_youtube: int = 27  # Educação
    canais_irmaos: list[CanalIrmao] = Field(default_factory=list)
    producao: Producao = Producao()

    @field_validator("paleta")
    @classmethod
    def _paleta(cls, v):
        ruins = [c for c in v if not HEX.match(c)]
        if ruins:
            raise ValueError(f"cores inválidas: {', '.join(ruins)} (use #RRGGBB)")
        return [c.upper() for c in v][:8]

    @field_validator("estilo_edicao")
    @classmethod
    def _estilo(cls, v):
        if estilos.obter(v) is None:
            raise ValueError(f"estilo de edição desconhecido: {v}")
        return v

    @field_validator("categoria_youtube")
    @classmethod
    def _categoria(cls, v):
        if v not in CATEGORIAS:
            raise ValueError("categoria do YouTube desconhecida")
        return v

    @field_validator("palavras_proibidas")
    @classmethod
    def _proibidas(cls, v):
        return [p.strip() for p in v if p.strip()][:100]

    @field_validator("cor")
    @classmethod
    def _cor(cls, v):
        return v.upper() if re.fullmatch(r"#[0-9A-Fa-f]{6}", v or "") else "#FF3B5C"

    @field_validator("link_afiliado")
    @classmethod
    def _link(cls, v):
        if v and not v.startswith(("http://", "https://")):
            raise ValueError("o link precisa começar com http:// ou https://")
        return v

    @model_validator(mode="after")
    def _coerencia(self):
        if self.formato == "short" and self.duracao_alvo_s > 180:
            raise ValueError("Short tem no máximo 180 segundos")
        idiomas = [c.idioma for c in self.canais_irmaos]
        if self.idioma in idiomas or len(set(idiomas)) != len(idiomas):
            raise ValueError("cada canal irmão precisa de um idioma diferente do principal")
        return self


def _minutos(texto: str) -> int:
    """'3:00', '3', '180s' ou '' -> segundos (0 = sem anúncio no meio)."""
    t = (texto or "").strip().lower().replace("min", "").strip()
    if not t:
        return 0
    try:
        if ":" in t:
            m, _, seg = t.partition(":")
            return max(0, min(3600, int(m) * 60 + int(seg or 0)))
        if t.endswith("s"):
            return max(0, min(3600, int(float(t[:-1]))))
        return max(0, min(3600, int(float(t.replace(",", ".")) * 60)))
    except ValueError:
        return 0


def padrao(nome_canal: str = "Meu canal", idioma: str = "pt", **extra) -> MoldeDados:
    voz = Voz(voz=VOZES_PADRAO.get(idioma, VOZES_PADRAO["pt"]))
    return MoldeDados(nome_canal=nome_canal, idioma=idioma, voz=voz, **extra)


def erros_legiveis(e: ValidationError) -> list[str]:
    saida = []
    for err in e.errors():
        campo = ".".join(str(p) for p in err["loc"]) or "molde"
        msg = err["msg"].removeprefix("Value error, ")
        saida.append(f"{campo}: {msg}")
    return saida


def dados_de(m: Molde) -> MoldeDados:
    return MoldeDados.model_validate_json(m.dados)


def _nova_versao(molde_id: int, dados: MoldeDados, motivo: str) -> None:
    with sessao() as s:
        ultima = s.exec(select(MoldeVersao).where(MoldeVersao.molde_id == molde_id)
                        .order_by(col(MoldeVersao.versao).desc())).first()
        s.add(MoldeVersao(molde_id=molde_id, versao=(ultima.versao + 1) if ultima else 1,
                          dados=dados.model_dump_json(), motivo=motivo[:200]))
        s.commit()


def versoes(molde_id: int) -> list[MoldeVersao]:
    with sessao() as s:
        return list(s.exec(select(MoldeVersao).where(MoldeVersao.molde_id == molde_id)
                           .order_by(col(MoldeVersao.versao).desc())))


def restaurar_versao(molde_id: int, versao: int) -> Molde:
    with sessao() as s:
        v = s.exec(select(MoldeVersao).where(MoldeVersao.molde_id == molde_id, MoldeVersao.versao == versao)).first()
    if v is None:
        raise ValueError("Versão não encontrada.")
    return atualizar(molde_id, MoldeDados.model_validate_json(v.dados), motivo=f"voltou para a versão {versao}")


CAMPOS_DE_ESTILO = ("estilo_edicao", "paleta", "legenda", "clima_musica", "thumbnail", "producao", "voz")


def combinar(base_id: int, estilo_de_id: int, nome_canal: str | None = None) -> Molde:
    """Novo Molde: conteúdo do primeiro (nicho, idioma, roteiro, postagem) + visual e som do segundo."""
    a, b = obter(base_id), obter(estilo_de_id)
    if a is None or b is None:
        raise ValueError("Molde não encontrado.")
    base, estilo = dados_de(a).model_dump(), dados_de(b).model_dump()
    novo = {**base, **{k: estilo[k] for k in CAMPOS_DE_ESTILO}}
    novo["nome_canal"] = nome_canal or f"{base['nome_canal']} × {estilo['nome_canal']}"
    return criar(MoldeDados.model_validate(novo), f"combinação: conteúdo de {a.nome}, estilo de {b.nome}")


def criar(dados: MoldeDados, motivo: str = "criado") -> Molde:
    m = Molde(nome=dados.nome_canal, dados=dados.model_dump_json())
    with sessao() as s:
        s.add(m)
        s.commit()
        s.refresh(m)
    _nova_versao(m.id, dados, motivo)
    return m


def atualizar(molde_id: int, dados: MoldeDados, motivo: str = "editado") -> Molde:
    with sessao() as s:
        m = s.get(Molde, molde_id)
        if m is None:
            raise ValueError("Molde não encontrado.")
        if m.dados == dados.model_dump_json():
            return m
        m.nome, m.dados, m.atualizado_em = dados.nome_canal, dados.model_dump_json(), agora()
        s.add(m)
        s.commit()
        s.refresh(m)
    _nova_versao(molde_id, dados, motivo)
    return m


def obter(molde_id: int) -> Molde | None:
    with sessao() as s:
        return s.get(Molde, molde_id)


def listar() -> list[Molde]:
    with sessao() as s:
        return list(s.exec(select(Molde).order_by(col(Molde.nome))))


def apagar(molde_id: int) -> None:
    with sessao() as s:
        m = s.get(Molde, molde_id)
        if m is None:
            return
        for ideia in s.exec(select(Ideia).where(Ideia.molde_id == molde_id)):
            ideia.molde_id, ideia.status = None, "aguardando_molde"
            s.add(ideia)
        s.delete(m)
        s.commit()


def exportar(molde_id: int) -> dict:
    m = obter(molde_id)
    if m is None:
        raise ValueError("Molde não encontrado.")
    return json.loads(m.dados)


def _mesclar(base: dict, novos: dict) -> dict:
    saida = dict(base)
    for k, v in novos.items():
        saida[k] = _mesclar(saida[k], v) if isinstance(v, dict) and isinstance(saida.get(k), dict) else v
    return saida


def mesclar_campos(dados: MoldeDados, campos: dict) -> MoldeDados:
    """Aplica só os campos enviados (ex.: {"voz": {"velocidade": 1.1}}) e valida tudo."""
    return MoldeDados.model_validate(_mesclar(json.loads(dados.model_dump_json()), campos))


def atualizar_campos(molde_id: int, campos: dict) -> Molde:
    m = obter(molde_id)
    if m is None:
        raise ValueError("Molde não encontrado.")
    return atualizar(molde_id, mesclar_campos(dados_de(m), campos), "campos: " + ", ".join(sorted(campos))[:150])


def ligar_ideia(ideia_id: int, molde_id: int) -> Ideia:
    """Leva uma ideia guardada para um Molde (fica pronta para produzir na Fase 4)."""
    with sessao() as s:
        ideia, molde = s.get(Ideia, ideia_id), s.get(Molde, molde_id)
        if ideia is None:
            raise ValueError("Ideia não encontrada.")
        if molde is None:
            raise ValueError("Molde não encontrado.")
        ideia.molde_id, ideia.status = molde_id, "pronta"
        s.add(ideia)
        s.commit()
        s.refresh(ideia)
        return ideia


# ---------- Formulário da tela ----------

def _lista(texto: str) -> list[str]:
    return [p.strip() for p in re.split(r"[,\n]", texto or "") if p.strip()]


def de_formulario(form: dict) -> dict:
    """Converte os campos do formulário web (texto) no dicionário do Molde."""
    g = lambda k, d="": str(form.get(k, d)).strip()  # noqa: E731
    irmaos = []
    for linha in (form.get("canais_irmaos") or "").splitlines():
        partes = [p.strip() for p in linha.split("|")]
        if len(partes) >= 2 and partes[0] and partes[1]:
            irmaos.append({"idioma": partes[0], "nome_canal": partes[1],
                           "voz": partes[2] if len(partes) > 2 else ""})

    def numero(k, d, tipo=int):
        try:
            return tipo(g(k, d).replace(",", "."))
        except ValueError:
            return d

    return {
        "nome_canal": g("nome_canal"), "nicho": g("nicho"), "idioma": g("idioma", "pt"),
        "publico": g("publico"), "tom_voz": g("tom_voz"), "formato": g("formato", "short"),
        "duracao_alvo_s": numero("duracao_alvo_s", 45),
        "estrutura": {"gancho_3s": bool(form.get("gancho_3s")), "blocos": numero("blocos", 3),
                      "final": g("final", "loop"), "cta": g("cta")},
        "voz": {"provedor": g("voz_provedor", "edge"), "voz": g("voz_voz"),
                "velocidade": numero("voz_velocidade", 1.0, float)},
        "estilo_edicao": g("estilo_edicao", "dinamico"),
        "paleta": _lista(g("paleta")),
        "legenda": {"fonte": g("legenda_fonte"), "posicao": g("legenda_posicao", "centro"),
                    "caixa_alta": bool(form.get("legenda_caixa_alta"))},
        "clima_musica": g("clima_musica"),
        "thumbnail": {"max_palavras": numero("thumb_max_palavras", 4),
                      "elemento": g("thumb_elemento", "objeto"), "cores": _lista(g("thumb_cores"))},
        "produto": g("produto"), "link_afiliado": g("link_afiliado"),
        "objetivo": g("objetivo"), "estilo_edicao_texto": g("estilo_edicao_texto"),
        "estilo_thumb": g("estilo_thumb"), "produto_preco": g("produto_preco"),
        "anuncio_produto_s": _minutos(g("anuncio_produto")), "observacoes": g("observacoes"),
        "icone": g("icone"), "cor": g("cor", "#FF3B5C"),
        "palavras_proibidas": _lista(g("palavras_proibidas")),
        "postagem": {"por_semana": numero("por_semana", 7), "horarios": _lista(g("horarios")),
                     "fuso": g("fuso", "America/Sao_Paulo")},
        "feito_para_criancas": bool(form.get("feito_para_criancas")),
        "categoria_youtube": numero("categoria_youtube", 27),
        "canais_irmaos": irmaos,
    }
