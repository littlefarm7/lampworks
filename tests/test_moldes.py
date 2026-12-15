import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, inspect, text

from lampworks import moldes
from lampworks.db import Ideia, _migrar, sessao


def test_padrao_valido_e_voz_por_idioma():
    assert moldes.padrao("X", "en").voz.voz == "en-US-GuyNeural"
    d = moldes.padrao("X")
    assert d.formato == "short" and d.estrutura.gancho_3s and d.estilo_edicao == "dinamico"


@pytest.mark.parametrize("campo,valor,trecho", [
    ("estilo_edicao", "inexistente", "estilo de edição desconhecido"),
    ("paleta", ["azul"], "cores inválidas"),
    ("link_afiliado", "site.com", "http"),
    ("duracao_alvo_s", 600, "Short tem no máximo 180"),
])
def test_validacao(campo, valor, trecho):
    with pytest.raises(ValidationError) as e:
        moldes.MoldeDados(nome_canal="X", **{campo: valor})
    assert trecho in " ".join(moldes.erros_legiveis(e.value))


def test_canal_irmao_precisa_de_outro_idioma():
    with pytest.raises(ValidationError):
        moldes.MoldeDados(nome_canal="X", canais_irmaos=[{"idioma": "pt", "nome_canal": "Y"}])
    ok = moldes.MoldeDados(nome_canal="X", canais_irmaos=[{"idioma": "en", "nome_canal": "Amazing Facts"}])
    assert ok.canais_irmaos[0].nome_canal == "Amazing Facts"


def test_crud_e_exportar():
    m = moldes.criar(moldes.padrao("Fatos Incríveis", nicho="curiosidades"))
    assert moldes.exportar(m.id)["nicho"] == "curiosidades"
    novo = moldes.dados_de(m).model_copy(update={"formato": "longo", "duracao_alvo_s": 600})
    moldes.atualizar(m.id, novo)
    assert moldes.dados_de(moldes.obter(m.id)).duracao_alvo_s == 600
    assert [x.nome for x in moldes.listar()] == ["Fatos Incríveis"]
    moldes.apagar(m.id)
    assert moldes.listar() == []


def test_ligar_ideia_e_apagar_molde_solta_ideia():
    m = moldes.criar(moldes.padrao("Canal"))
    with sessao() as s:
        ideia = Ideia(titulo="Gatos e pepinos")
        s.add(ideia)
        s.commit()
        s.refresh(ideia)
    assert moldes.ligar_ideia(ideia.id, m.id).status == "pronta"
    moldes.apagar(m.id)
    with sessao() as s:
        i = s.get(Ideia, ideia.id)
        assert (i.molde_id, i.status) == (None, "aguardando_molde")
    with pytest.raises(ValueError):
        moldes.ligar_ideia(ideia.id, 999)


def test_formulario():
    form = {"nome_canal": "Canal", "formato": "short", "duracao_alvo_s": "50", "gancho_3s": "on",
            "blocos": "4", "final": "cta", "voz_provedor": "edge", "voz_voz": "pt-BR-FranciscaNeural",
            "voz_velocidade": "1,1", "estilo_edicao": "neon", "paleta": "#ff00aa, #00e5ff",
            "legenda_posicao": "baixo", "thumb_cores": "#ffffff", "horarios": "18:00, 09:30",
            "palavras_proibidas": "morte\nsangue", "canais_irmaos": "en | Amazing Facts | en-US-GuyNeural\n\nes|Datos",
            "idioma": "pt", "por_semana": "14"}
    d = moldes.MoldeDados.model_validate(moldes.de_formulario(form))
    assert d.voz.velocidade == 1.1 and d.paleta == ["#FF00AA", "#00E5FF"]
    assert d.postagem.horarios == ["09:30", "18:00"] and d.estrutura.final == "cta"
    assert d.palavras_proibidas == ["morte", "sangue"] and not d.legenda.caixa_alta
    assert [c.idioma for c in d.canais_irmaos] == ["en", "es"]


def test_migracao_adiciona_coluna_nova(tmp_path):
    """Quem vem da Fase 2 tem a tabela 'ideia' sem a coluna molde_id."""
    engine = create_engine(f"sqlite:///{tmp_path / 'velho.db'}")
    with engine.begin() as con:
        con.execute(text("CREATE TABLE ideia (id INTEGER PRIMARY KEY, titulo VARCHAR NOT NULL)"))
        con.execute(text("INSERT INTO ideia (titulo) VALUES ('antiga')"))
    from sqlmodel import SQLModel
    SQLModel.metadata.create_all(engine)
    _migrar(engine)
    colunas = {c["name"] for c in inspect(engine).get_columns("ideia")}
    assert {"molde_id", "status", "gancho"} <= colunas
    with engine.connect() as con:
        assert con.execute(text("SELECT status FROM ideia")).scalar() == "aguardando_molde"
