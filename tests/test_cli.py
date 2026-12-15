import json

from typer.testing import CliRunner

from lampworks.cli import app
from lampworks.config import ler_chave

runner = CliRunner()


def test_versao_json():
    r = runner.invoke(app, ["versao", "--json"])
    assert r.exit_code == 0
    assert json.loads(r.stdout)["versao"]


def test_definir_e_listar():
    r = runner.invoke(app, ["chaves", "definir", "anthropic_api_key"], input="sk-ant-abc-WXYZ\n")
    assert r.exit_code == 0
    assert "sk-ant-abc" not in r.stdout
    assert ler_chave("ANTHROPIC_API_KEY") == "sk-ant-abc-WXYZ"
    dados = json.loads(runner.invoke(app, ["chaves", "listar", "--json"]).stdout)
    item = next(c for c in dados if c["nome"] == "ANTHROPIC_API_KEY")
    assert item == {**item, "configurada": True, "mascara": "••••WXYZ"}


def test_definir_chave_desconhecida():
    assert runner.invoke(app, ["chaves", "definir", "NADA"]).exit_code == 2


def test_testar_sem_chaves():
    r = runner.invoke(app, ["chaves", "testar", "--json"])
    assert r.exit_code == 0 and json.loads(r.stdout) == {}


# ---------- Fase 2 ----------

from lampworks.config import salvar_chave  # noqa: E402
from lampworks.provedores import texto  # noqa: E402
from tests.youtube_falso import YouTubeFalso  # noqa: E402


def test_cacar_json(monkeypatch):
    salvar_chave("YOUTUBE_API_KEY", "AIza-teste-123456")
    YouTubeFalso().instalar(monkeypatch)
    r = runner.invoke(app, ["cacar", "curiosidades", "--json"])
    assert r.exit_code == 0, r.output
    dados = json.loads(r.stdout)
    assert [v["id"] for v in dados["videos"]] == ["a_viral", "a_short"]
    assert dados["cota"]["unidades"] == 105
    texto_simples = runner.invoke(app, ["cacar", "curiosidades"]).stdout
    assert "15.0x" in texto_simples and "(do cache)" in texto_simples


def test_cacar_sem_chave_json():
    r = runner.invoke(app, ["cacar", "gatos", "--json"])
    assert r.exit_code == 1
    assert "YouTube Data API" in json.loads(r.stdout)["erro"]


def test_angulos_e_ideias(monkeypatch):
    salvar_chave("YOUTUBE_API_KEY", "AIza-teste-123456")
    YouTubeFalso().instalar(monkeypatch)
    runner.invoke(app, ["cacar", "gatos"])

    async def falso(sistema, pedido, formato, nivel="barato", esforco="low"):
        dados = formato(angulos=[{"titulo": f"Ideia {i}", "gancho": "G", "porque": "P"} for i in range(5)])
        return texto.RespostaIA(dados, "anthropic", "claude-haiku-5-5", 10, 10, 0.001)

    monkeypatch.setattr(texto, "gerar_estruturado", falso)
    angs = json.loads(runner.invoke(app, ["angulos", "a_viral", "--json"]).stdout)
    assert len(angs) == 5
    r = runner.invoke(app, ["ideias", "guardar", str(angs[0]["id"]), "--json"])
    assert json.loads(r.stdout)["status"] == "aguardando_molde"
    lista = json.loads(runner.invoke(app, ["ideias", "listar", "--json"]).stdout)
    assert [i["titulo"] for i in lista] == ["Ideia 0"]
    assert json.loads(runner.invoke(app, ["cota", "--json"]).stdout)["buscas"] == 1


# ---------- Fase 3 ----------

def test_molde_criar_listar_ver_e_ligar():
    r = runner.invoke(app, ["molde", "criar", "--nome", "Fatos", "--formato", "longo", "--estilo", "documentario", "--json"])
    assert r.exit_code == 0, r.output
    m = json.loads(r.stdout)
    assert m["duracao_alvo_s"] == 480 and m["estilo_edicao"] == "documentario"
    assert json.loads(runner.invoke(app, ["molde", "listar", "--json"]).stdout)[0]["nome_canal"] == "Fatos"
    assert json.loads(runner.invoke(app, ["molde", "ver", str(m["id"])]).stdout)["formato"] == "longo"
    ruim = runner.invoke(app, ["molde", "criar", "--nome", "X", "--estilo", "nada", "--json"])
    assert ruim.exit_code == 1 and "estilo" in json.loads(ruim.stdout)["erro"]

    from lampworks.db import Ideia, sessao
    with sessao() as s:
        i = Ideia(titulo="T")
        s.add(i)
        s.commit()
        s.refresh(i)
    r = runner.invoke(app, ["ideias", "molde", str(i.id), str(m["id"]), "--json"])
    assert json.loads(r.stdout)["status"] == "pronta"


def test_molde_de_arquivo(tmp_path):
    arq = tmp_path / "m.json"
    arq.write_text(json.dumps({"nome_canal": "Do Arquivo", "estilo_edicao": "neon"}))
    r = runner.invoke(app, ["molde", "criar", "--arquivo", str(arq), "--json"])
    assert json.loads(r.stdout)["nome_canal"] == "Do Arquivo"


def test_estilos_json():
    dados = json.loads(runner.invoke(app, ["estilos", "--json"]).stdout)
    assert len(dados) == 14 and dados[0]["slug"] == "dinamico"


def test_molde_aprender(tmp_path, monkeypatch):
    import subprocess

    from lampworks import referencia
    monkeypatch.setattr(referencia, "transcrever", lambda c: {"texto": "", "idioma": None})
    video = tmp_path / "Canal Bom.mp4"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "color=c=red:s=180x320:d=1.5:r=30", "-f", "lavfi", "-i", "color=c=blue:s=180x320:d=1.5:r=30",
                    "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]", "-map", "[v]",
                    "-c:v", "mpeg4", str(video)], check=True)
    r = runner.invoke(app, ["molde", "aprender", str(video), "--salvar", "--json"])
    assert r.exit_code == 0, r.output
    dados = json.loads(r.stdout)
    assert dados["metricas"]["cenas"] == 2 and dados["molde_id"]
    assert runner.invoke(app, ["molde", "aprender", str(tmp_path / "nada.mp4")]).exit_code == 1


# ---------- Fase 4 ----------

def test_produzir_demo_agora_e_fila(monkeypatch):
    monkeypatch.setenv("LAMPWORKS_VOZ_FORCADA", "teste")
    m = json.loads(runner.invoke(app, ["molde", "criar", "--nome", "Canal", "--duracao", "20", "--json"]).stdout)
    r = runner.invoke(app, ["produzir", "--molde", str(m["id"]), "--demo", "--agora", "--qualidade", "teste", "--json"])
    assert r.exit_code == 0, r.output
    v = json.loads(r.stdout)[0]
    assert v["status"] == "pronto" and v["custo_brl"] == 0
    info = json.loads(runner.invoke(app, ["video", str(v["id"]), "--json"]).stdout)
    assert info["arquivo_video"].endswith("video.mp4") and info["checagem"]["ok"]
    # Modo agente: tema livre sem roteiro do agente falha com mensagem clara.
    runner.invoke(app, ["produzir", "--molde", str(m["id"]), "--tema", "Céu azul", "--json"])
    r = runner.invoke(app, ["fila", "rodar", "--qualidade", "teste", "--json"])
    assert "modo agente" in json.loads(r.stdout)[0]["erro"]
    assert json.loads(runner.invoke(app, ["fila", "listar", "--json"]).stdout)["resumo"]["erro"] == 1
    assert json.loads(runner.invoke(app, ["custo", "--videos", "5", "--json"]).stdout)["estimativa"]["quantidade"] == 5
    assert runner.invoke(app, ["produzir", "--json"]).exit_code == 2


# ---------- Fase 5 ----------

def test_postar_e_upload(monkeypatch):
    from lampworks import google_oauth, upload
    from tests.google_falso import GoogleFalso
    from tests.test_upload import canal, molde, video_pronto

    monkeypatch.setattr(google_oauth, "token_de_acesso", lambda yid: "tok")
    monkeypatch.setattr(upload, "PEDACO", 256 * 1024)
    m = molde()
    c = canal(m.id)
    p = video_pronto(m.id)
    assert json.loads(runner.invoke(app, ["canais", "listar", "--json"]).stdout)[0]["id"] == c.id
    r = runner.invoke(app, ["postar", str(p.id), "--quando", "2031-05-02 09:00", "--json"])
    assert r.exit_code == 0, r.output
    pub = json.loads(r.stdout)
    assert pub["status"] == "na_fila" and pub["agendado_para"].startswith("2031-05-02T12:00")
    assert runner.invoke(app, ["postar", str(p.id), "--json"]).exit_code == 1  # já na fila
    assert runner.invoke(app, ["postar", str(p.id), "--quando", "amanhã"]).exit_code == 2
    g = GoogleFalso()
    real = upload.enviar
    monkeypatch.setattr(upload, "enviar", lambda pid, cliente=None: real(pid, g.cliente()))
    dados = json.loads(runner.invoke(app, ["upload", "rodar", "--json"]).stdout)
    assert dados["enviados"][0]["status"] == "agendado" and dados["enviados"][0]["youtube_id"] == "VID123"
    lista = json.loads(runner.invoke(app, ["upload", "listar", "--json"]).stdout)
    assert lista["resumo"]["agendado"] == 1


# ---------- Fase 6 ----------

def test_painel_custo_piloto_receita():
    from lampworks.db import Canal, sessao
    with sessao() as s:
        c = Canal(nome="Fatos", youtube_id="UC1")
        s.add(c)
        s.commit()
        s.refresh(c)
    assert runner.invoke(app, ["receita", str(c.id), "venda", "99.9", "--descricao", "ebook"]).exit_code == 0
    p = json.loads(runner.invoke(app, ["painel", "--json"]).stdout)
    assert p["vendas_brl"] == 99.9 and p["canais"][0]["nome"] == "Fatos"
    custo = json.loads(runner.invoke(app, ["custo", "--videos", "3", "--json"]).stdout)
    assert custo["estimativa"]["quantidade"] == 3 and "por_video" in custo
    m = json.loads(runner.invoke(app, ["molde", "criar", "--nome", "Fatos", "--nicho", "fatos", "--json"]).stdout)
    r = runner.invoke(app, ["piloto", "configurar", str(m["id"]), "--hora", "08:15", "--videos", "2"])
    assert r.exit_code == 0 and "08:15" in r.stdout
    assert runner.invoke(app, ["piloto", "configurar", str(m["id"]), "--ligar"]).exit_code == 1  # sem chave do Claude
    lista = json.loads(runner.invoke(app, ["piloto", "listar", "--json"]).stdout)
    assert lista[0]["videos_por_dia"] == 2 and not lista[0]["ativo"]


def test_hermes_instalar_cli(tmp_path, monkeypatch):
    (tmp_path / "h").mkdir()
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "h"))
    r = runner.invoke(app, ["hermes", "instalar", "--json"])
    assert r.exit_code == 0 and len(json.loads(r.stdout)["skills"]) == 5


# ---------- Modo agente ----------

def test_cli_modo_agente(tmp_path, monkeypatch):
    monkeypatch.setenv("LAMPWORKS_VOZ_FORCADA", "teste")
    m = json.loads(runner.invoke(app, ["molde", "criar", "--nome", "Canal", "--duracao", "15", "--json"]).stdout)
    inst = json.loads(runner.invoke(app, ["instrucoes", "--molde", str(m["id"]), "--tema", "Polvos"]).stdout)
    assert "formato_roteiro" in inst
    rot = tmp_path / "roteiro.json"
    rot.write_text(json.dumps({"titulo": "Do agente", "texto_thumb": "UAU", "cenas": [
        {"narracao": f"Frase {k} do agente.", "visual": "v", "busca_banco": "sea", "texto_tela": "", "duracao_s": 3}
        for k in range(3)]}))
    r = runner.invoke(app, ["produzir", "--molde", str(m["id"]), "--roteiro", str(rot), "--agora",
                            "--qualidade", "teste", "--json"])
    assert r.exit_code == 0, r.output
    assert json.loads(r.stdout)[0]["status"] == "pronto"
    ruim = tmp_path / "ruim.json"
    ruim.write_text('{"titulo": "x"}')
    assert runner.invoke(app, ["produzir", "--molde", str(m["id"]), "--roteiro", str(ruim)]).exit_code == 1
    r = runner.invoke(app, ["molde", "atualizar", str(m["id"]), "--campos", '{"nicho": "mar"}', "--json"])
    assert json.loads(r.stdout)["nicho"] == "mar"
