"""Banco SQLite local (SQLModel). Fica em <pasta de dados>/lampworks.db."""

from __future__ import annotations

from datetime import date, datetime, timezone
from functools import lru_cache
from typing import Optional

from sqlalchemy import Engine
from sqlmodel import Field, Session, SQLModel, create_engine, func, select

from lampworks.config import pasta_dados


def agora() -> datetime:
    return datetime.now(timezone.utc)


class Canal(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    nome: str
    youtube_id: Optional[str] = Field(default=None, index=True)
    idioma: str = "pt-BR"
    nicho: str = ""
    inscritos: int = 0
    ativo: bool = True
    criado_em: datetime = Field(default_factory=agora)
    # Fase 5: canal conectado por OAuth
    molde_id: Optional[int] = Field(default=None, foreign_key="molde.id", index=True)
    thumbnail: str = ""
    monetizado: bool = False
    conectado_em: Optional[datetime] = None


class Video(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    canal_id: Optional[int] = Field(default=None, foreign_key="canal.id", index=True)
    titulo: str = ""
    # na_fila, produzindo, pronto, enviando, agendado, publicado, erro
    status: str = "na_fila"
    views: int = 0
    agendado_para: Optional[datetime] = None
    criado_em: datetime = Field(default_factory=agora)


class CustoIA(SQLModel, table=True):
    """Quanto cada chamada de IA custou (princípio 5: custo visível)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    video_id: Optional[int] = Field(default=None, foreign_key="video.id", index=True)
    canal_id: Optional[int] = Field(default=None, foreign_key="canal.id", index=True)
    producao_id: Optional[int] = Field(default=None, foreign_key="producao.id", index=True)
    provedor: str
    tarefa: str  # texto, visao, voz, imagem
    valor_brl: float = 0.0
    criado_em: datetime = Field(default_factory=agora)


class UsoCota(SQLModel, table=True):
    """Unidades da API do YouTube gastas por dia."""

    id: Optional[int] = Field(default=None, primary_key=True)
    dia: date = Field(index=True)
    api: str = "youtube"
    unidades: int = 0


class CanalYT(SQLModel, table=True):
    """Canal do YouTube visto pelo caçador de ideias (cache de 24 h)."""

    id: str = Field(primary_key=True)  # channelId
    titulo: str = ""
    inscritos: int = 0
    thumbnail: str = ""
    playlist_uploads: str = ""
    mediana_views: float = 0.0
    atualizado_em: datetime = Field(default_factory=agora)


class VideoYT(SQLModel, table=True):
    """Vídeo de outro canal, com o multiplicador outlier calculado."""

    id: str = Field(primary_key=True)  # videoId
    canal_id: str = Field(index=True)
    titulo: str = ""
    thumbnail: str = ""
    views: int = 0
    publicado_em: datetime = Field(default_factory=agora)
    duracao_s: int = 0
    multiplicador: float = Field(default=0.0, index=True)
    velocidade: float = 0.0  # views por hora
    url: str = ""
    fonte: str = "youtube_api"
    atualizado_em: datetime = Field(default_factory=agora)


class Busca(SQLModel, table=True):
    """Uma caçada por nicho. Guarda os canais achados para reaproveitar por 24 h."""

    id: Optional[int] = Field(default=None, primary_key=True)
    nicho: str = Field(index=True)  # normalizado (minúsculas, sem espaços extras)
    idioma: str = "pt"
    canal_ids: str = "[]"  # JSON
    fonte: str = "youtube_api"  # youtube_api ou a fonte informada pelo agente (pesquisa web)
    criada_em: datetime = Field(default_factory=agora)


class Angulo(SQLModel, table=True):
    """Ideia nova criada pela IA a partir de um vídeo viral (sem copiar)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    video_id: str = Field(index=True)
    titulo: str
    gancho: str
    porque: str
    estrutura: str = ""  # 5.0: batidas na ordem da estrutura de edição do original
    diferente: str = ""  # 5.0: o que é novo em relação ao original
    criado_em: datetime = Field(default_factory=agora)


class Ideia(SQLModel, table=True):
    """Ideia escolhida pelo usuário, esperando um Molde para virar vídeo."""

    id: Optional[int] = Field(default=None, primary_key=True)
    angulo_id: Optional[int] = Field(default=None, foreign_key="angulo.id", index=True)
    titulo: str
    gancho: str = ""
    porque: str = ""
    estrutura: str = ""  # 5.0: batidas do roteiro novo na ordem da estrutura de edição do original
    nicho: str = ""
    idioma: str = "pt"
    video_origem: str = ""
    molde_id: Optional[int] = Field(default=None, foreign_key="molde.id", index=True)
    status: str = "aguardando_molde"  # aguardando_molde, pronta, em_producao, produzida
    criada_em: datetime = Field(default_factory=agora)


class Molde(SQLModel, table=True):
    """Perfil de um canal. Os campos ficam em JSON (ver lampworks/moldes.py)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    nome: str = Field(index=True)
    dados: str = "{}"  # JSON validado por moldes.MoldeDados
    criado_em: datetime = Field(default_factory=agora)
    atualizado_em: datetime = Field(default_factory=agora)


class Analise(SQLModel, table=True):
    """Análise de um vídeo de referência (roda em segundo plano)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    arquivo: str
    nome_original: str = ""
    status: str = "na_fila"  # na_fila, processando, pronta, erro
    etapa: str = ""
    resultado: str = ""  # JSON
    erro: str = ""
    criada_em: datetime = Field(default_factory=agora)


class Producao(SQLModel, table=True):
    """Um vídeo em produção. Os arquivos de cada etapa ficam na pasta do vídeo."""

    id: Optional[int] = Field(default=None, primary_key=True)
    molde_id: Optional[int] = Field(default=None, foreign_key="molde.id", index=True)
    ideia_id: Optional[int] = Field(default=None, foreign_key="ideia.id", index=True)
    origem_id: Optional[int] = Field(default=None, index=True)  # vídeo original (canal irmão)
    tema: str = ""
    idioma: str = "pt"
    titulo: str = ""
    demo: bool = False
    # na_fila, produzindo, pronto, erro, cancelado
    status: str = Field(default="na_fila", index=True)
    etapa: str = ""
    auto_agendar: bool = False  # agenda sozinho quando ficar pronto
    fora_da_fila: bool = False  # 5.2: "Tirar da fila" na aba Upload (o vídeo continua salvo)
    pasta: str = ""
    erro: str = ""
    custo_brl: float = 0.0
    duracao_s: float = 0.0
    criado_em: datetime = Field(default_factory=agora)
    atualizado_em: datetime = Field(default_factory=agora)


class Publicacao(SQLModel, table=True):
    """Um vídeo pronto na fila de upload/agendamento de um canal."""

    id: Optional[int] = Field(default=None, primary_key=True)
    producao_id: int = Field(foreign_key="producao.id", index=True)
    canal_id: int = Field(foreign_key="canal.id", index=True)
    titulo: str = ""
    descricao: str = ""
    tags: str = "[]"  # JSON
    categoria: int = 27
    idioma: str = "pt"
    para_criancas: bool = False
    sintetico: bool = False
    thumb: str = ""  # caminho da thumbnail escolhida
    agendado_para: Optional[datetime] = None  # UTC
    # na_fila, enviando, agendado, publicado, erro, cancelado
    status: str = Field(default="na_fila", index=True)
    youtube_id: str = ""
    erro: str = ""
    aviso: str = ""
    tentativas: int = 0
    adiado_ate: Optional[datetime] = None  # cota de uploads cheia
    criado_em: datetime = Field(default_factory=agora)
    enviado_em: Optional[datetime] = None


class MetricaDia(SQLModel, table=True):
    """Números de um canal num dia (YouTube Analytics)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    canal_id: int = Field(foreign_key="canal.id", index=True)
    dia: date = Field(index=True)
    views: int = 0
    minutos: float = 0.0
    inscritos_ganhos: int = 0
    inscritos_perdidos: int = 0
    receita_brl: Optional[float] = None  # só canal monetizado
    atualizado_em: datetime = Field(default_factory=agora)


class ReceitaManual(SQLModel, table=True):
    """Vendas de produto e parcerias, lançadas à mão."""

    id: Optional[int] = Field(default=None, primary_key=True)
    canal_id: int = Field(foreign_key="canal.id", index=True)
    tipo: str = "venda"  # venda, parceria
    descricao: str = ""
    valor_brl: float = 0.0
    dia: date = Field(index=True)
    criado_em: datetime = Field(default_factory=agora)


class MoldeVersao(SQLModel, table=True):
    """Cada mudança de Molde vira uma versão (dá para ver e voltar)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    molde_id: int = Field(index=True)
    versao: int
    dados: str  # JSON completo do Molde
    motivo: str = ""
    criada_em: datetime = Field(default_factory=agora)


class EstruturaNarrativa(SQLModel, table=True):
    """Estrutura de roteiro aprendida de vídeos (gancho, contexto, virada, revelação...)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    nome: str
    descricao: str = ""
    batidas: str  # JSON: [{nome, inicio_pct, fim_pct, objetivo, tecnica}]
    fontes: str = "[]"  # JSON: de onde foi aprendida (análises, vídeos)
    criada_em: datetime = Field(default_factory=agora)


class Estudo(SQLModel, table=True):
    """Estudo de uma referência (4.0): decomposição, áudio, timeline, metodologia e o que nasceu dele."""

    id: Optional[int] = Field(default=None, primary_key=True)
    titulo: str = ""
    arquivo: str  # vídeo estudado (cópia local)
    origem: str = ""  # URL ou descrição de onde veio (o agente informa)
    nicho: str = Field(default="", index=True)
    pasta: str = ""
    status: str = "na_fila"  # na_fila, estudando, pronto, erro
    etapa: str = ""
    erro: str = ""
    timeline: str = "[]"  # JSON: segmentos confirmados pelo agente
    metodologia: str = "{}"  # JSON: técnicas → como executar no LampWorks
    capacidades: str = "[]"  # JSON: slugs de capacidades criadas/usadas por causa deste estudo
    recursos: str = "[]"  # JSON: ids de recursos adquiridos
    skills: str = "[]"  # JSON: nomes das skills criadas
    molde_id: Optional[int] = None
    producao_id: Optional[int] = None
    comparacao: str = "{}"  # JSON: referência x resultado
    criado_em: datetime = Field(default_factory=agora)
    atualizado_em: datetime = Field(default_factory=agora)


class Capacidade(SQLModel, table=True):
    """O que o LampWorks sabe fazer. Nativa (motor do app) ou plugin (código aprendido, aprovado pela pessoa)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    slug: str = Field(index=True, unique=True)
    titulo: str
    categoria: str = ""  # animação 2D, 3D, motion graphics, áudio, edição, experimental...
    descricao: str = ""
    tipo: str = "plugin"  # nativa | plugin
    status: str = "pesquisando"  # pesquisando, experimental, validada, reprovada
    parametros: str = "{}"  # JSON: exemplo/esquema dos parâmetros
    dependencias: str = "[]"
    limitacoes: str = ""
    fontes: str = "[]"  # JSON: [{url, titulo, consultado_em}]
    testes: str = "[]"  # JSON: [{quando, ok, detalhe, arquivo}]
    demo: str = ""
    versao: int = 1
    codigo_hash: str = ""
    aprovada_hash: str = ""  # hash do código que a pessoa aprovou; código mudou = precisa aprovar de novo
    criado_em: datetime = Field(default_factory=agora)
    atualizado_em: datetime = Field(default_factory=agora)


class Recurso(SQLModel, table=True):
    """Asset ou ferramenta adquirida, com origem e licença registradas."""

    id: Optional[int] = Field(default=None, primary_key=True)
    tipo: str = "asset"  # asset (imagem, modelo 3D, textura, fonte, som, música) | ferramenta (pacote)
    nome: str
    arquivo: str = ""
    url_origem: str = ""
    pagina_origem: str = ""
    autor: str = ""
    licenca: str = ""
    atribuicao: str = ""
    restricoes: str = ""
    sha256: str = ""
    versao: str = ""
    status: str = "ok"  # ok, pendente_aprovacao, recusado
    criado_em: datetime = Field(default_factory=agora)


class Conhecimento(SQLModel, table=True):
    """Conhecimento persistente: referências, técnicas, metodologias, fatos, lições, ferramentas."""

    id: Optional[int] = Field(default=None, primary_key=True)
    tipo: str = Field(index=True)
    titulo: str
    conteudo: str = ""
    dados: str = "{}"
    fontes: str = "[]"  # JSON: [{url, titulo, consultado_em, confiabilidade}]
    natureza: str = "fato"  # fato, hipotese, medido
    nicho: str = Field(default="", index=True)
    estilo: str = ""
    tags: str = ""
    chave: str = Field(default="", index=True)  # para não duplicar (tipo + título normalizado)
    versao: int = 1
    origem: str = ""  # quem registrou (agente, estudo #, pessoa)
    criado_em: datetime = Field(default_factory=agora)
    atualizado_em: datetime = Field(default_factory=agora)


class ConhecimentoVersao(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    conhecimento_id: int = Field(index=True)
    versao: int
    conteudo: str
    dados: str = "{}"
    fontes: str = "[]"
    criada_em: datetime = Field(default_factory=agora)


class Tendencia(SQLModel, table=True):
    """Tendência acompanhada no tempo, com evidências em cada observação."""

    id: Optional[int] = Field(default=None, primary_key=True)
    nome: str
    chave: str = Field(index=True)
    descricao: str = ""
    nicho: str = ""
    status: str = "observada"  # observada, em_teste, validada, descartada
    observacoes: str = "[]"  # JSON: [{data, evidencias: [url], nota, metricas}]
    capacidade: str = ""
    molde_id: Optional[int] = None
    demo: str = ""
    primeira_vez: datetime = Field(default_factory=agora)
    atualizado_em: datetime = Field(default_factory=agora)


class PropostaMolde(SQLModel, table=True):
    """Mudança sugerida num Molde aprovado. Só vale depois que a pessoa aprova (nada muda em silêncio)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    molde_id: int = Field(index=True)
    campos: str  # JSON
    motivo: str = ""
    evidencias: str = "[]"
    status: str = "pendente"  # pendente, aprovada, recusada
    criada_em: datetime = Field(default_factory=agora)


def como_utc(dt: datetime) -> datetime:
    """O SQLite devolve datas sem fuso; todas são gravadas em UTC."""
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


@lru_cache(maxsize=None)
def _engine_para(url: str) -> Engine:
    engine = create_engine(url, connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    _migrar(engine)
    return engine


class Cacada(SQLModel, table=True):
    """5.2: caçada pedida em uma frase, com etapas e resultado salvo."""

    id: Optional[int] = Field(default=None, primary_key=True)
    pedido: str = ""
    nome: str = ""  # ex.: "Gatos 19/10"
    filtros: str = "{}"  # JSON: nicho, idioma, quantidade, outlier_min, max_inscritos, formato
    etapa: int = 0  # 1 pedido recebido … 5 carregando na página
    estado: str = Field(default="na_fila", index=True)  # na_fila, cacando, pronta, erro, cancelada
    texto: str = ""  # frase de estado ("Verificando outliers de 12 canais")
    video_ids: str = "[]"  # JSON, na ordem do maior outlier
    erro: str = ""
    criada_em: datetime = Field(default_factory=agora)
    terminada_em: Optional[datetime] = None


class ItemProducao(SQLModel, table=True):
    """5.2: aba Upload > Produção. Um vídeo de referência + o molde escolhido."""

    id: Optional[int] = Field(default=None, primary_key=True)
    video_id: str = Field(index=True)  # VideoYT (referência)
    titulo: str = ""
    thumbnail: str = ""
    canal: str = ""
    multiplicador: float = 0.0
    molde_id: Optional[int] = Field(default=None, index=True)
    estado: str = Field(default="escolha_molde", index=True)
    # escolha_molde, pronto, aguardando_hermes, produzindo, na_fila_upload, erro, removido
    producao_id: Optional[int] = Field(default=None, index=True)
    ideia_id: Optional[int] = Field(default=None, index=True)
    erro: str = ""
    criado_em: datetime = Field(default_factory=agora)
    atualizado_em: datetime = Field(default_factory=agora)


class Divisao(SQLModel, table=True):
    """5.2: Anotações > divisão (nome + cor)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    nome: str
    cor: str = "#FF3B5C"
    ordem: int = 0


class Anotacao(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    texto: str
    divisao_id: Optional[int] = Field(default=None, index=True)
    ordem: int = 0
    criada_em: datetime = Field(default_factory=agora)


class Venda(SQLModel, table=True):
    """5.2: venda importada (Kiwify por API ou CSV) ou lançada à mão."""

    id: Optional[int] = Field(default=None, primary_key=True)
    externo_id: str = Field(default="", index=True)
    fonte: str = "kiwify"  # kiwify, csv, manual
    produto: str = ""
    valor_brl: float = 0.0  # líquido para você
    status: str = "paga"
    dia: date = Field(index=True)
    canal_id: Optional[int] = Field(default=None, index=True)
    criada_em: datetime = Field(default_factory=agora)


def _migrar(engine: Engine) -> None:
    """Adiciona colunas novas em tabelas antigas (quem atualiza de uma fase anterior)."""
    from sqlalchemy import inspect, text

    insp = inspect(engine)
    with engine.begin() as con:
        for tabela in SQLModel.metadata.sorted_tables:
            existentes = {c["name"] for c in insp.get_columns(tabela.name)}
            for coluna in tabela.columns:
                if coluna.name in existentes:
                    continue
                tipo = coluna.type.compile(engine.dialect)
                padrao = ""
                if not coluna.nullable and coluna.default is not None and not callable(coluna.default.arg):
                    valor = coluna.default.arg
                    padrao = f" NOT NULL DEFAULT {int(valor) if isinstance(valor, bool) else repr(valor)}"
                con.execute(text(f'ALTER TABLE "{tabela.name}" ADD COLUMN "{coluna.name}" {tipo}{padrao}'))


def obter_engine() -> Engine:
    return _engine_para(f"sqlite:///{pasta_dados() / 'lampworks.db'}")


def sessao() -> Session:
    return Session(obter_engine())


def resumo_painel() -> dict:
    """Números do topo do Dashboard. Sem dados falsos: zero até existir algo real."""
    inicio_mes = agora().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    with sessao() as s:
        canais_ativos = s.exec(select(func.count()).select_from(Canal).where(Canal.ativo)).one()
        views = s.exec(select(func.coalesce(func.sum(Video.views), 0))).one()
        custo_mes = s.exec(
            select(func.coalesce(func.sum(CustoIA.valor_brl), 0.0)).where(
                CustoIA.criado_em >= inicio_mes
            )
        ).one()
        na_fila = s.exec(
            select(func.count())
            .select_from(Producao)
            .where(Producao.status.in_(["na_fila", "produzindo"]))
        ).one()
        canais = s.exec(select(Canal).where(Canal.ativo).order_by(Canal.inscritos.desc())).all()
    return {
        "canais_ativos": canais_ativos,
        "views": views,
        "receita": 0.0,  # vem da YouTube Analytics API na Fase 6
        "custo_mes": float(custo_mes),
        "na_fila": na_fila,
        "canais": canais,
    }
