import json
import pytest
from fastapi.testclient import TestClient

from lampworks.config import ler_chave, salvar_chave
from lampworks.db import Canal, sessao
from lampworks.provedores import chaves as mod_chaves
from lampworks.web.app import create_app


@pytest.fixture
def cliente():
    return TestClient(create_app())


def test_dashboard_vazio_sem_dados_falsos(cliente, tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "sem-hermes"))  # começa do zero, sem o Hermes do sistema
    r = cliente.get("/")
    assert r.status_code == 200
    assert "Início" in r.text
    assert "Faltam 3 passos para começar" in r.text
    assert "R$ 0,00" in r.text
    assert "Nenhum canal vinculado ainda" in r.text
    assert "Peça ao Hermes" in r.text and "lwCopiar" in r.text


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
        s.commit()
    r = cliente.get("/")
    assert "Fatos Incríveis" in r.text and "942K inscritos" in r.text
    assert "2.7M" in r.text  # 30 dias de ~91 mil views
    assert "↑ +14,4%" in r.text and "<svg" in r.text
    assert "Custo de IA" not in r.text


def test_comecar_e_os_tres_passos(cliente, tmp_path, monkeypatch):
    from lampworks import moldes as m_
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "hermes"))
    r = cliente.get("/comecar")
    assert r.status_code == 200 and r.text.count('<li class="etapa') == 3
    assert "Ligar o Hermes" in r.text and "Fazer agora" in r.text
    (tmp_path / "hermes").mkdir()
    assert "Hermes+ligado" in cliente.post("/hermes/instalar", follow_redirects=False).headers["location"]
    with sessao() as s:
        s.add(Canal(nome="Meu canal", youtube_id="UC9"))
        s.commit()
    m_.criar(m_.padrao("Meu canal"))
    assert "passo" not in cliente.get("/").text.split("<main", 1)[1].split("metricas", 1)[0]
    assert cliente.get("/comecar").text.count('<li class="etapa feita') == 3


def test_configuracoes_salva_sem_vazar_chave(cliente):
    r = cliente.post("/configuracoes/salvar",
                     data={"PEXELS_API_KEY": "px-segredo-XYZW", "PIXABAY_API_KEY": ""},
                     follow_redirects=True)
    assert r.status_code == 200
    assert "Ajustes salvos" in r.text and "Nada aqui é obrigatório" in r.text
    assert ler_chave("PEXELS_API_KEY") == "px-segredo-XYZW"
    assert "Claude" not in r.text.split("<main", 1)[1]  # nenhuma chave de IA paga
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
    r = cliente.post("/configuracoes/testar/PEXELS_API_KEY")
    assert r.status_code == 200
    assert "PEXELS_API_KEY ok" in r.text and "res ok" in r.text


def test_todas_as_paginas_do_menu_abrem(cliente):
    from lampworks.web.app import MENU
    for _, rotulo, url, _ in MENU:
        r = cliente.get(url)
        assert r.status_code == 200, url
        assert rotulo in r.text
    assert cliente.get("/custos", follow_redirects=False).headers["location"] == "/analytics"
    assert cliente.get("/skills", follow_redirects=False).headers["location"] == "/hermes"
    assert cliente.get("/fontes/Montserrat-ExtraBold.ttf").status_code == 200
    assert cliente.get("/fontes/..%2F__init__.py").status_code == 404


def test_api_status_sem_valores(cliente):
    salvar_chave("PEXELS_API_KEY", "px-segredo-1234")
    dados = cliente.get("/api/status").json()
    assert dados["chaves"]["PEXELS_API_KEY"] is True
    assert "segredo" not in str(dados)


def test_arquivos_estaticos(cliente):
    assert cliente.get("/static/estilo.css").status_code == 200
    assert cliente.get("/static/htmx.min.js").status_code == 200


# ---------- Fase 2: Ideias ----------

from lampworks import ideias as mod_ideias  # noqa: E402
from tests.youtube_falso import YouTubeFalso  # noqa: E402


def test_pagina_ideias_sem_chave(cliente):
    r = cliente.get("/ideias")
    assert r.status_code == 200
    assert "<h1>Ideias</h1>" in r.text
    assert "vincule um canal do YouTube" in r.text
    assert "Cota do YouTube hoje" in r.text


def test_cacar_pela_tela(cliente, monkeypatch):
    salvar_chave("YOUTUBE_API_KEY", "AIza-teste-123456")
    YouTubeFalso().instalar(monkeypatch)
    r = cliente.post("/ideias/cacar", data={"nicho": "curiosidades", "idioma": "pt", "formato": "todos"})
    assert r.status_code == 200
    assert "15.0x" in r.text and "Fatos Incríveis" in r.text
    assert "Outros vídeos de alto desempenho" in r.text
    assert 'hx-swap-oob="true"' in r.text and "105 / 10.000" in r.text
    assert "Criar ideias com o Hermes" in r.text
    r2 = cliente.post("/ideias/cacar", data={"nicho": "curiosidades"})
    assert "do cache" in r2.text
    assert "curiosidades" in cliente.get("/ideias").text  # buscas recentes


def test_cacar_erro_aparece_na_tela(cliente):
    r = cliente.post("/ideias/cacar", data={"nicho": "gatos"})
    assert "aviso erro" in r.text and "Vincule um canal" in r.text


def test_angulos_e_guardar_pela_tela(cliente, monkeypatch):
    salvar_chave("YOUTUBE_API_KEY", "AIza-teste-123456")
    YouTubeFalso().instalar(monkeypatch)
    cliente.post("/ideias/cacar", data={"nicho": "gatos"})

    # Antes do Hermes escrever: mostra o pedido pronto para copiar.
    r = cliente.post("/ideias/angulos/a_viral")
    assert "Quem cria as ideias é o Hermes" in r.text and "Vídeo a_viral" in r.text and "Copiar" in r.text
    mod_ideias.salvar_angulos("a_viral", [{"titulo": f"Ideia {i}", "gancho": "G", "porque": "P"} for i in range(5)])
    r = cliente.post("/ideias/angulos/a_viral")
    assert r.text.count("Guardar para fazer") == 5
    angulo_id = mod_ideias.angulos_salvos("a_viral")[0].id
    assert "Guardada" in cliente.post(f"/ideias/guardar/{angulo_id}").text
    assert "Guardada" in cliente.post("/ideias/angulos/a_viral").text
    assert "Ideia 0" in cliente.get("/ideias").text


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
    assert "crie primeiro um Molde" in cliente.get("/producao/classico").text


def test_producao_demo_pela_tela(cliente, monkeypatch):
    monkeypatch.setenv("LAMPWORKS_VOZ_FORCADA", "teste")
    monkeypatch.setenv("LAMPWORKS_QUALIDADE", "teste")
    m = mod_moldes.criar(mod_moldes.padrao("Canal Demo", duracao_alvo_s=25))
    r = cliente.get("/producao/classico")
    assert "Fazer vídeo de demonstração" in r.text and "Copiar" in r.text and "Canal Demo" in r.text
    r = cliente.post("/producao/criar", data={"molde_id": str(m.id)}, follow_redirects=True)
    assert "Vídeo na fila" in r.text and "A produção está parada" in r.text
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


def test_cancelar_pela_tela(cliente):
    m = mod_moldes.criar(mod_moldes.padrao("Canal"))
    p = mod_prod.criar(m.id, demo=True)
    cliente.post(f"/producao/{p.id}/cancelar")
    assert mod_prod.obter(p.id).status == "cancelado"


def test_dashboard_conta_fila(cliente):
    m = mod_moldes.criar(mod_moldes.padrao("Canal"))
    mod_prod.criar(m.id, demo=True)
    assert 'Vídeos sendo feitos</div>\n    <div class="valor">1<' in cliente.get("/").text


# ---------- Fase 5: Upload ----------

from lampworks import google_oauth as mod_oauth  # noqa: E402
from lampworks import upload as mod_upload  # noqa: E402
from tests.google_falso import GoogleFalso  # noqa: E402
from tests.test_upload import canal as novo_canal  # noqa: E402
from tests.test_upload import molde as molde_up  # noqa: E402
from tests.test_upload import video_pronto  # noqa: E402


def test_publicacao_sem_canal(cliente):
    r = cliente.get("/upload")
    assert r.status_code == 200 and "vincule primeiro um canal" in r.text and "auditoria" in r.text
    assert cliente.get("/canais", follow_redirects=False).headers["location"] == "/canais/vincular"


def test_assistente_de_vincular_canal(cliente):
    r = cliente.get("/canais/vincular")
    assert r.status_code == 200 and r.text.count('<li class="etapa') == 5
    assert "youtube.googleapis.com" in r.text and "youtubeanalytics.googleapis.com" in r.text
    assert "Escolher o arquivo baixado" in r.text and "Disponível depois do passo 4" in r.text
    # arquivo errado: erro claro, nada salvo
    r = cliente.post("/canais/arquivo", files={"arquivo": ("x.json", b"oi", "application/json")}, follow_redirects=True)
    assert "não é um JSON" in r.text and not mod_oauth.tem_arquivo_cliente()
    web = json.dumps({"web": {"client_id": "a", "client_secret": "b"}}).encode()
    r = cliente.post("/canais/arquivo", files={"arquivo": ("x.json", web, "application/json")}, follow_redirects=True)
    assert "App para computador" in r.text
    ok = json.dumps({"installed": {"client_id": "a.apps.googleusercontent.com", "client_secret": "b"}}).encode()
    r = cliente.post("/canais/arquivo", files={"arquivo": ("client_secret_1.json", ok, "application/json")},
                     follow_redirects=True)
    assert "Arquivo recebido e conferido" in r.text and "Conectar canal do YouTube" in r.text
    assert mod_oauth.tem_arquivo_cliente() and ler_chave("GOOGLE_CLIENT_SECRET_FILE").endswith("client_secret.json")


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
    pagina = cliente.get("/canais").text
    assert "Fatos Incríveis" in pagina and "Desconectar" in pagina


def test_agendar_pela_tela_e_fila(cliente, monkeypatch):
    monkeypatch.setattr(mod_oauth, "token_de_acesso", lambda yid: "tok")
    monkeypatch.setattr(mod_upload, "PEDACO", 256 * 1024)
    m = molde_up()
    p = video_pronto(m.id)
    assert "para agendar" in cliente.get(f"/producao/{p.id}").text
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

def test_resultados_e_receita(cliente):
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
    assert "Custo" not in cliente.get("/analytics").text
    assert cliente.get("/analytics?mes=2026-02").status_code == 200


def test_pagina_do_hermes(cliente, tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "sem-hermes"))
    r = cliente.get("/hermes")
    assert r.status_code == 200 and "Instale o Hermes primeiro" in r.text
    assert "claude mcp add lampworks" in r.text and "ferramentas que o agente pode usar" in r.text
    assert "Instale o Hermes" in cliente.post("/hermes/instalar", data={}, follow_redirects=True).text
    (tmp_path / "sem-hermes").mkdir()
    assert "Ligar o Hermes" in cliente.get("/hermes").text
    r = cliente.post("/hermes/instalar", data={}, follow_redirects=True)
    assert "O Hermes está ligado" in r.text and "Rotina diária" in r.text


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


# ---------- Roteiro colado ----------

def test_roteiro_colado(cliente):
    m = mod_moldes.criar(mod_moldes.padrao("Canal X"))
    p = cliente.get("/producao/classico").text
    assert "Avançado: colar um roteiro pronto" in p
    roteiro = json.dumps({"titulo": "Colado", "texto_thumb": "UAU", "cenas": [
        {"narracao": "Frase colada.", "visual": "v", "busca_banco": "sea", "texto_tela": "", "duracao_s": 3}]})
    r = cliente.post("/producao/roteiro", data={"molde_id": str(m.id), "roteiro_json": roteiro}, follow_redirects=True)
    assert "Vídeo na fila" in r.text and mod_prod.listar()[0].titulo == "Colado"
    r = cliente.post("/producao/roteiro", data={"molde_id": str(m.id), "roteiro_json": '{"titulo": 1}'}, follow_redirects=True)
    assert "formato inválido" in r.text
