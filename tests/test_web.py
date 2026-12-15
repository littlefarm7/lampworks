import json
import pytest
from fastapi.testclient import TestClient

from lampworks.config import ler_chave, salvar_chave
from lampworks.db import Busca, Canal, CustoIA, Video, sessao
from lampworks.provedores import chaves as mod_chaves
from lampworks.web.app import EM_BREVE, create_app


@pytest.fixture
def cliente():
    return TestClient(create_app())


def test_dashboard_vazio_sem_dados_falsos(cliente):
    r = cliente.get("/")
    assert r.status_code == 200
    assert "Dashboard" in r.text
    assert "Bem-vindo ao LampWorks" in r.text
    assert "R$ 0,00" in r.text
    assert "Nenhum canal ainda" in r.text


def test_dashboard_com_dados(cliente):
    from datetime import date, timedelta
    from lampworks.db import MetricaDia
    with sessao() as s:
        canal = Canal(nome="Fatos Incríveis", youtube_id="UC1", inscritos=942_000)
        s.add(canal)
        s.commit()
        s.refresh(canal)
        for k in range(1, 31):
            s.add(MetricaDia(canal_id=canal.id, dia=date.today() - timedelta(days=k), views=90_000 + k * 100,
                             inscritos_ganhos=400))
            s.add(MetricaDia(canal_id=canal.id, dia=date.today() - timedelta(days=30 + k), views=80_000))
        s.add(CustoIA(provedor="anthropic", tarefa="texto", valor_brl=96.12))
        s.commit()
    r = cliente.get("/")
    assert "Fatos Incríveis" in r.text and "942K inscritos" in r.text
    assert "2.7M" in r.text  # 30 dias de ~91 mil views
    assert "R$ 96,12" in r.text and "↑ +14,4%" in r.text
    assert "<svg" in r.text and "Ver os números" in r.text


@pytest.mark.usefixtures("modo_api")
def test_boas_vindas_some_com_chaves(cliente):
    salvar_chave("ANTHROPIC_API_KEY", "sk-ant-1234567890")
    salvar_chave("YOUTUBE_API_KEY", "AIza1234567890")
    assert "Bem-vindo ao LampWorks" in cliente.get("/").text  # falta a 1ª caçada
    with sessao() as s:
        s.add(Busca(nicho="gatos"))
        s.commit()
    assert "Bem-vindo ao LampWorks" not in cliente.get("/").text


def test_configuracoes_salva_sem_vazar_chave(cliente):
    r = cliente.post("/configuracoes/salvar",
                     data={"ANTHROPIC_API_KEY": "sk-ant-segredo-XYZW", "OPENAI_API_KEY": ""},
                     follow_redirects=True)
    assert r.status_code == 200
    assert "Chaves salvas" in r.text
    assert ler_chave("ANTHROPIC_API_KEY") == "sk-ant-segredo-XYZW"
    assert "segredo" not in r.text
    assert "••••XYZW" in r.text


def test_campo_vazio_mantem_e_remover_apaga(cliente):
    salvar_chave("PEXELS_API_KEY", "pexels-1234567890")
    cliente.post("/configuracoes/salvar", data={"PEXELS_API_KEY": ""})
    assert ler_chave("PEXELS_API_KEY") == "pexels-1234567890"
    cliente.post("/configuracoes/salvar", data={"remover_PEXELS_API_KEY": "on"})
    assert ler_chave("PEXELS_API_KEY") == ""


def test_botao_testar(cliente, monkeypatch):
    async def falso(nome, cliente=None):
        return mod_chaves.Resultado(True, f"{nome} ok")

    monkeypatch.setattr("lampworks.web.app.testar_chave", falso)
    r = cliente.post("/configuracoes/testar/ANTHROPIC_API_KEY")
    assert r.status_code == 200
    assert "ANTHROPIC_API_KEY ok" in r.text and "res ok" in r.text


def test_paginas_das_proximas_fases(cliente):
    for chave, (_, fase, _) in EM_BREVE.items():
        r = cliente.get(f"/{chave}")
        assert r.status_code == 200
        assert f"Fase {fase}" in r.text


def test_api_status_sem_valores(cliente):
    salvar_chave("ANTHROPIC_API_KEY", "sk-ant-segredo-1234")
    dados = cliente.get("/api/status").json()
    assert dados["chaves"]["ANTHROPIC_API_KEY"] is True
    assert "segredo" not in str(dados)


def test_arquivos_estaticos(cliente):
    assert cliente.get("/static/estilo.css").status_code == 200
    assert cliente.get("/static/htmx.min.js").status_code == 200


# ---------- Fase 2: Ideias ----------

from lampworks import ideias as mod_ideias  # noqa: E402
from lampworks.provedores import texto  # noqa: E402
from tests.youtube_falso import YouTubeFalso  # noqa: E402


def test_pagina_ideias_sem_chave(cliente):
    r = cliente.get("/ideias")
    assert r.status_code == 200
    assert "Caçador de Oportunidades" in r.text
    assert "cole a chave da YouTube Data API" in r.text
    assert "Cota do YouTube hoje" in r.text


@pytest.mark.usefixtures("modo_api")
def test_cacar_pela_tela(cliente, monkeypatch):
    salvar_chave("YOUTUBE_API_KEY", "AIza-teste-123456")
    YouTubeFalso().instalar(monkeypatch)
    r = cliente.post("/ideias/cacar", data={"nicho": "curiosidades", "idioma": "pt", "formato": "todos"})
    assert r.status_code == 200
    assert "15.0x" in r.text and "Fatos Incríveis" in r.text
    assert "Outros vídeos de alto desempenho" in r.text
    assert 'hx-swap-oob="true"' in r.text and "105 / 10.000" in r.text
    # Sem chave do Claude, o botão de ângulos fica desligado.
    assert "Cole a chave do Claude" in r.text
    r2 = cliente.post("/ideias/cacar", data={"nicho": "curiosidades"})
    assert "do cache" in r2.text
    assert "curiosidades" in cliente.get("/ideias").text  # buscas recentes


def test_cacar_erro_aparece_na_tela(cliente):
    r = cliente.post("/ideias/cacar", data={"nicho": "gatos"})
    assert "aviso erro" in r.text and "YouTube Data API" in r.text


def test_angulos_e_guardar_pela_tela(cliente, monkeypatch):
    salvar_chave("YOUTUBE_API_KEY", "AIza-teste-123456")
    YouTubeFalso().instalar(monkeypatch)
    cliente.post("/ideias/cacar", data={"nicho": "gatos"})

    async def falso(sistema, pedido, formato, nivel="barato", esforco="low"):
        dados = formato(angulos=[{"titulo": f"Ideia {i}", "gancho": "G", "porque": "P"} for i in range(5)])
        return texto.RespostaIA(dados, "anthropic", "claude-haiku-5-5", 10, 10, 0.001)

    monkeypatch.setattr(texto, "gerar_estruturado", falso)
    r = cliente.post("/ideias/angulos/a_viral")
    assert r.text.count("Mandar para produção") == 5
    angulo_id = mod_ideias.angulos_salvos("a_viral")[0].id
    assert "Guardada" in cliente.post(f"/ideias/guardar/{angulo_id}").text
    # Ao abrir de novo, não gasta IA e mostra o que já foi guardado.
    assert "Guardada" in cliente.post("/ideias/angulos/a_viral").text
    assert len(mod_ideias.angulos_salvos("a_viral")) == 5
    assert "Ideia 0" in cliente.get("/ideias").text
    # "Gerar mais 5" soma às anteriores.
    assert cliente.post("/ideias/angulos/a_viral", data={"novos": "1"}).text.count("<li>") == 10


def test_angulos_sem_claude_mostra_erro(cliente, monkeypatch):
    salvar_chave("YOUTUBE_API_KEY", "AIza-teste-123456")
    YouTubeFalso().instalar(monkeypatch)
    cliente.post("/ideias/cacar", data={"nicho": "gatos"})
    assert "modo agente" in cliente.post("/ideias/angulos/a_viral").text


# ---------- Fase 3: Moldes ----------

from lampworks import estilos as mod_estilos  # noqa: E402
from lampworks import moldes as mod_moldes  # noqa: E402
from lampworks import referencia as mod_ref  # noqa: E402
from lampworks.db import Ideia  # noqa: E402

FORM_OK = {"nome_canal": "Fatos Incríveis", "nicho": "curiosidades", "idioma": "pt", "formato": "short",
           "duracao_alvo_s": "45", "blocos": "3", "final": "loop", "gancho_3s": "on", "voz_provedor": "edge",
           "voz_voz": "pt-BR-AntonioNeural", "voz_velocidade": "1", "estilo_edicao": "neon",
           "paleta": "#FF2BD6, #00E5FF", "legenda_posicao": "centro", "legenda_caixa_alta": "on",
           "thumb_max_palavras": "4", "thumb_elemento": "rosto", "thumb_cores": "#FFFFFF",
           "por_semana": "7", "horarios": "18:00", "fuso": "America/Sao_Paulo",
           "canais_irmaos": "en | Amazing Facts"}


def test_moldes_vazio_e_formulario(cliente):
    assert "Nenhum Molde ainda" in cliente.get("/moldes").text
    r = cliente.get("/moldes/novo")
    assert r.status_code == 200 and "Canais irmãos" in r.text and "Neon" in r.text


def test_criar_editar_exportar_apagar_molde(cliente):
    r = cliente.post("/moldes/salvar", data=FORM_OK, follow_redirects=True)
    assert "Molde salvo" in r.text and "Fatos Incríveis" in r.text and "+ en" in r.text
    m = mod_moldes.listar()[0]
    assert cliente.get(f"/moldes/{m.id}").status_code == 200
    cliente.post("/moldes/salvar", data={**FORM_OK, "molde_id": str(m.id), "nicho": "animais"})
    assert mod_moldes.dados_de(mod_moldes.obter(m.id)).nicho == "animais"
    exp = cliente.get(f"/moldes/{m.id}/exportar")
    assert exp.json()["estilo_edicao"] == "neon" and "attachment" in exp.headers["content-disposition"]
    cliente.post(f"/moldes/{m.id}/apagar")
    assert mod_moldes.listar() == []


def test_erros_aparecem_e_valores_ficam(cliente):
    r = cliente.post("/moldes/salvar", data={**FORM_OK, "duracao_alvo_s": "900", "horarios": "25:00"})
    assert r.status_code == 422
    assert "Short tem no máximo 180" in r.text or "horários inválidos" in r.text
    assert 'value="Fatos Incríveis"' in r.text
    assert mod_moldes.listar() == []


def test_galeria_e_previas(cliente):
    r = cliente.get("/estilos")
    assert r.text.count('class="cartao estilo"') == 14
    img = cliente.get("/estilos/pixel-rpg/previa.jpg")
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"
    assert cliente.get("/estilos/nao-existe/previa.jpg").status_code == 404
    assert cliente.get("/estilos/keynote/clipe.mp4").headers["content-type"] == "video/mp4"


def test_aprender_pela_tela(cliente, monkeypatch, tmp_path):
    import subprocess
    video = tmp_path / "ref.mp4"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "color=c=red:s=320x180:d=1.5:r=30", "-f", "lavfi", "-i", "color=c=blue:s=320x180:d=1.5:r=30",
                    "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]", "-map", "[v]",
                    "-c:v", "mpeg4", str(video)], check=True)
    # roda a análise na mesma thread para o teste ser previsível
    original = mod_ref.iniciar
    monkeypatch.setattr(mod_ref, "iniciar", lambda c, nome_original="", copiar=True, em_segundo_plano=True:
                        original(c, nome_original, copiar, em_segundo_plano=False))
    with video.open("rb") as f:
        r = cliente.post("/aprender", files={"arquivo": ("Meu Canal Favorito.mp4", f, "video/mp4")},
                         follow_redirects=True)
    assert r.status_code == 200 and "O que foi medido" in r.text and "Revisar e salvar" in r.text
    aid = mod_ref.recentes()[0].id
    assert cliente.get(f"/aprender/{aid}/quadro/quadro_00.jpg").status_code == 200
    assert cliente.get(f"/aprender/{aid}/quadro/..%2F..%2Fsegredo").status_code == 404
    estado = cliente.get(f"/aprender/{aid}/estado")
    assert estado.headers.get("HX-Refresh") == "true"
    form = cliente.get(f"/moldes/novo?analise={aid}").text
    assert "Estilo aprendido deste vídeo" in form and "Meu Canal Favorito" in form
    dados = {**FORM_OK, "nome_canal": "Meu Canal Favorito", "estilo_edicao": "__aprendido__",
             "analise_id": str(aid), "canais_irmaos": ""}
    r = cliente.post("/moldes/salvar", data=dados, follow_redirects=True)
    assert "Molde salvo" in r.text
    slug = mod_moldes.dados_de(mod_moldes.listar()[0]).estilo_edicao
    assert mod_estilos.obter(slug).personalizado
    assert cliente.get("/estilos").text.count('class="cartao estilo"') == 15


def test_aprender_formato_invalido(cliente):
    r = cliente.post("/aprender", files={"arquivo": ("foto.png", b"x", "image/png")})
    assert r.status_code == 400


def test_levar_ideia_ao_molde(cliente):
    m = mod_moldes.criar(mod_moldes.padrao("Canal X"))
    with sessao() as s:
        i = Ideia(titulo="Polvos têm 3 corações")
        s.add(i)
        s.commit()
        s.refresh(i)
    assert "Levar ao Molde" in cliente.get("/ideias").text
    r = cliente.post(f"/ideias/{i.id}/molde", data={"molde_id": str(m.id)})
    assert "pronta para produzir" in r.text


# ---------- Fase 4: Produção ----------

from lampworks import producao as mod_prod  # noqa: E402
from lampworks.producao import fila as mod_fila  # noqa: E402


def test_producao_sem_molde(cliente):
    assert "crie primeiro um Molde" in cliente.get("/producao").text


@pytest.mark.usefixtures("modo_api")
def test_producao_demo_pela_tela(cliente, monkeypatch):
    monkeypatch.setenv("LAMPWORKS_VOZ_FORCADA", "teste")
    monkeypatch.setenv("LAMPWORKS_QUALIDADE", "teste")
    m = mod_moldes.criar(mod_moldes.padrao("Canal Demo", duracao_alvo_s=25))
    r = cliente.get("/producao")
    assert "Vídeo de demonstração" in r.text and "Sem a chave do Claude" in r.text
    r = cliente.post("/producao/criar", data={"molde_id": str(m.id), "demo": "1"}, follow_redirects=True)
    assert "1 vídeo na fila" in r.text and "A produção está parada" in r.text
    mod_fila.rodar_ate_esvaziar()
    p = mod_prod.listar()[0]
    pagina_video = cliente.get(f"/producao/{p.id}").text
    assert "Checagem final ✓" in pagina_video and "Polvos têm três corações" in pagina_video
    assert cliente.get(f"/producao/{p.id}/arquivo/video.mp4").headers["content-type"] == "video/mp4"
    assert cliente.get(f"/producao/{p.id}/arquivo/thumb_2.jpg").status_code == 200
    assert cliente.get(f"/producao/{p.id}/arquivo/roteiro.json").status_code == 404
    cliente.post(f"/producao/{p.id}/escolher", data={"titulo": "1", "thumb": "2"})
    assert mod_prod.arquivos(mod_prod.obter(p.id))["metadados"]["thumb_escolhida"] == 2
    cliente.post(f"/producao/{p.id}/refazer", data={"desde": "montagem"})
    assert mod_prod.obter(p.id).status == "na_fila"
    assert "Canal Demo" in cliente.get("/producao/fila").text


def test_estimativa_e_temas(cliente):
    salvar_chave("ANTHROPIC_API_KEY", "sk-ant-teste-123456")
    m = mod_moldes.criar(mod_moldes.padrao("Canal"))
    r = cliente.post("/producao/estimar", data={"molde_id": str(m.id), "temas": "Tema 1\nTema 2\n\n"})
    assert "2 vídeos" in r.text and "R$" in r.text
    r = cliente.post("/producao/criar", data={"molde_id": str(m.id), "temas": "Tema 1\nTema 2"}, follow_redirects=True)
    assert "2 vídeos na fila" in r.text
    assert [p.tema for p in mod_prod.listar()] == ["Tema 2", "Tema 1"]
    cliente.post(f"/producao/{mod_prod.listar()[0].id}/cancelar")
    assert mod_prod.listar()[0].status == "cancelado"


def test_dashboard_conta_fila(cliente):
    m = mod_moldes.criar(mod_moldes.padrao("Canal"))
    mod_prod.criar(m.id, demo=True)
    assert "1 vídeo em processamento" in cliente.get("/").text


# ---------- Fase 5: Upload ----------

from lampworks import google_oauth as mod_oauth  # noqa: E402
from lampworks import upload as mod_upload  # noqa: E402
from tests.google_falso import GoogleFalso  # noqa: E402
from tests.test_upload import canal as novo_canal  # noqa: E402
from tests.test_upload import molde as molde_up  # noqa: E402
from tests.test_upload import video_pronto  # noqa: E402


def test_upload_sem_arquivo_oauth(cliente):
    r = cliente.get("/upload")
    assert r.status_code == 200 and "Nenhum canal conectado" in r.text
    assert "crie o arquivo OAuth do Google" in r.text and "auditoria" in r.text


def test_conectar_canal_pela_tela(cliente, monkeypatch, tmp_path):
    arq = tmp_path / "client_secret.json"
    arq.write_text('{"installed": {"client_id": "x"}}')
    salvar_chave("GOOGLE_CLIENT_SECRET_FILE", str(arq))
    m = molde_up()
    monkeypatch.setattr(mod_oauth, "conectar", lambda monetizado=False: novo_canal(m.id))
    r = cliente.post("/canais/conectar", data={"monetizado": "1"})
    assert r.status_code == 200
    import time
    for _ in range(50):
        if mod_oauth.estado_login()["status"] != "aguardando":
            break
        time.sleep(0.05)
    estado = cliente.get("/canais/conectar/estado")
    assert "Canal conectado" in estado.text and estado.headers.get("HX-Refresh") == "true"
    pagina_up = cliente.get("/upload").text
    assert "Fatos Incríveis" in pagina_up and "Desconectar" in pagina_up


def test_agendar_pela_tela_e_fila(cliente, monkeypatch):
    monkeypatch.setattr(mod_oauth, "token_de_acesso", lambda yid: "tok")
    monkeypatch.setattr(mod_upload, "PEDACO", 256 * 1024)
    m = molde_up()
    p = video_pronto(m.id)
    assert "Conecte o canal do YouTube" in cliente.get(f"/producao/{p.id}").text
    c = novo_canal(m.id)
    pagina_video = cliente.get(f"/producao/{p.id}").text
    assert "Agendar no YouTube" in pagina_video and f'value="{c.id}" selected' in pagina_video
    r = cliente.post(f"/producao/{p.id}/agendar", data={"canal_id": str(c.id), "quando": "2031-03-10T18:30"},
                     follow_redirects=True)
    assert "Título escolhido" in r.text and "10/03/2031 às 18:30" in r.text and "na fila" in r.text
    pub = mod_upload.listar()[0]
    assert pub.agendado_para.hour == 21  # 18:30 em Brasília = 21:30 UTC
    assert cliente.get(f"/upload/{pub.id}/thumb").status_code == 200
    cliente.post(f"/upload/{pub.id}/editar", data={"titulo": "Outro título", "descricao": "Nova"})
    assert mod_upload.obter(pub.id).titulo == "Outro título"
    r = cliente.post(f"/upload/{pub.id}/reagendar", data={"quando": "2020-01-01T10:00"}, follow_redirects=True)
    assert "20 minutos no futuro" in r.text
    mod_upload.enviar_fila(GoogleFalso().cliente())
    assert "agendado" in cliente.get("/upload/fila").text
    assert "abrir no Studio" in cliente.get("/upload/fila").text
    r = cliente.post(f"/producao/{p.id}/agendar", data={}, follow_redirects=True)
    assert "já está na fila" in r.text


def test_canal_ligar_molde_e_desconectar(cliente):
    m = molde_up()
    c = novo_canal(None)
    cliente.post(f"/canais/{c.id}/molde", data={"molde_id": str(m.id), "idioma": "en"})
    from lampworks.db import Canal
    with sessao() as s:
        x = s.get(Canal, c.id)
        assert (x.molde_id, x.idioma) == (m.id, "en")
    cliente.post(f"/canais/{c.id}/desconectar")
    with sessao() as s:
        assert not s.get(Canal, c.id).ativo


# ---------- Fase 6 ----------

def test_analytics_custos_e_receita(cliente):
    from lampworks.db import Canal
    with sessao() as s:
        c = Canal(nome="Fatos", youtube_id="UC1", inscritos=10)
        s.add(c)
        s.commit()
        s.refresh(c)
    r = cliente.get("/analytics")
    assert r.status_code == 200 and "Receita total do mês" in r.text and "Fatos" in r.text
    r = cliente.post("/analytics/receita", data={"canal_id": str(c.id), "tipo": "venda", "valor": "1.234,50",
                                                 "descricao": "ebook"}, follow_redirects=True)
    assert "R$ 1.234,50" in r.text
    r = cliente.post("/analytics/receita", data={"canal_id": str(c.id), "tipo": "venda", "valor": "abc"},
                     follow_redirects=True)
    assert "Valor ou data inválidos" in r.text
    assert "Por vídeo" in cliente.get("/custos").text
    assert cliente.get("/analytics?mes=2026-02").status_code == 200


@pytest.mark.usefixtures("modo_api")
def test_skills_mcp_e_piloto(cliente, tmp_path, monkeypatch):
    m = mod_moldes.criar(mod_moldes.padrao("Fatos", nicho="curiosidades"))
    r = cliente.get("/skills")
    assert r.status_code == 200 and "claude mcp add lampworks" in r.text and "ferramentas do servidor MCP" in r.text
    r = cliente.post(f"/skills/piloto/{m.id}", data={"hora": "08:30", "videos_por_dia": "2", "nicho": ""},
                     follow_redirects=True)
    assert "Piloto salvo" in r.text and 'value="08:30"' in r.text
    r = cliente.post(f"/skills/piloto/{m.id}", data={"hora": "08:30", "videos_por_dia": "2", "ativo": "1"},
                     follow_redirects=True)
    assert "chave do Claude" in r.text  # não liga sem a chave
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "sem-hermes"))
    assert "Instale o Hermes" in cliente.post("/skills/hermes", data={}, follow_redirects=True).text


def test_fechar_o_app(cliente):
    from lampworks.web.app import create_app
    from fastapi.testclient import TestClient
    app = create_app()
    chamado = []
    app.state.ao_sair = lambda: chamado.append(1)
    c = TestClient(app)
    assert "Fechar o app" in c.get("/").text
    assert "LampWorks fechado" in c.post("/sair").text
    import time
    time.sleep(0.8)
    assert chamado == [1]
    assert "Ctrl+C" in cliente.post("/sair").text  # aberto pelo terminal: não fecha


def test_ffmpeg_embutido(tmp_path, monkeypatch):
    from lampworks import midia
    (tmp_path / "ffmpeg").write_text("")
    monkeypatch.setenv("LAMPWORKS_FFMPEG_DIR", str(tmp_path))
    assert midia._binario("ffmpeg") == str(tmp_path / "ffmpeg")


# ---------- Modo agente ----------

def test_telas_do_modo_agente(cliente):
    r = cliente.get("/configuracoes")
    assert "Quem escreve os textos" in r.text and 'value="agente" checked' in r.text
    assert "Conectar o LampWorks ao Hermes" in cliente.get("/").text
    m = mod_moldes.criar(mod_moldes.padrao("Canal X"))
    p = cliente.get("/producao").text
    assert "Modo agente" in p and "Produzir com um roteiro pronto" in p
    roteiro = json.dumps({"titulo": "Colado", "texto_thumb": "UAU", "cenas": [
        {"narracao": "Frase colada.", "visual": "v", "busca_banco": "sea", "texto_tela": "", "duracao_s": 3}]})
    r = cliente.post("/producao/roteiro", data={"molde_id": str(m.id), "roteiro_json": roteiro}, follow_redirects=True)
    assert "1 vídeo na fila" in r.text and mod_prod.listar()[0].titulo == "Colado"
    r = cliente.post("/producao/roteiro", data={"molde_id": str(m.id), "roteiro_json": '{"titulo": 1}'}, follow_redirects=True)
    assert "formato inválido" in r.text
    assert "tarefa agendada do Hermes" in cliente.get("/skills").text
    cliente.post("/configuracoes/salvar", data={"modo_ia": "api"})
    assert 'value="api" checked' in cliente.get("/configuracoes").text
