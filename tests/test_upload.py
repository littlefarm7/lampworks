import json
from datetime import datetime, timedelta, timezone

import pytest
from PIL import Image

from lampworks import cota, google_oauth, moldes, upload
from lampworks.config import pasta_dados, salvar_chave
from lampworks.db import Canal, Producao, Publicacao, agora, sessao
from tests.google_falso import GoogleFalso


@pytest.fixture(autouse=True)
def rapido(monkeypatch):
    monkeypatch.setattr(upload, "PEDACO", 256 * 1024)
    monkeypatch.setattr(upload, "ESPERA_BASE", 0)
    monkeypatch.setattr(google_oauth, "token_de_acesso", lambda yid: "tok")


def molde(**postagem):
    pst = {"por_semana": 3, "horarios": ["09:00", "18:00"], "fuso": "America/Sao_Paulo", **postagem}
    return moldes.criar(moldes.padrao("Fatos Incríveis", postagem=pst, categoria_youtube=28))


def canal(molde_id, idioma="pt"):
    with sessao() as s:
        c = Canal(nome="Fatos Incríveis", youtube_id=f"UC{idioma}", molde_id=molde_id, idioma=idioma)
        s.add(c)
        s.commit()
        s.refresh(c)
        return c


def video_pronto(molde_id, sintetico=False, tamanho=700_000, ok=True):
    pasta = pasta_dados() / "videos" / f"teste-{datetime.now().timestamp()}"
    pasta.mkdir(parents=True)
    (pasta / "video.mp4").write_bytes(b"\0" * tamanho)
    Image.new("RGB", (1280, 720)).save(pasta / "thumb_2.jpg")
    (pasta / "checagem.json").write_text(json.dumps({"ok": ok}))
    (pasta / "metadados.json").write_text(json.dumps({
        "titulos": ["T1", "Título escolhido", "T3"], "titulo_escolhido": 1, "descricao": "Desc",
        "tags": ["a", "b"], "idioma": "pt", "feito_para_criancas": False, "midia_sintetica": sintetico,
        "thumb_escolhida": 2}))
    with sessao() as s:
        p = Producao(molde_id=molde_id, status="pronto", pasta=str(pasta), titulo="T")
        s.add(p)
        s.commit()
        s.refresh(p)
        return p


# ---------- Tokens ----------

def test_token_cifrado(tmp_path):
    google_oauth.salvar_token("UCx", json.dumps({"refresh_token": "segredo-123"}))
    bruto = (pasta_dados() / "tokens" / "UCx.bin").read_bytes()
    assert b"segredo" not in bruto
    assert google_oauth.ler_token("UCx")["refresh_token"] == "segredo-123"
    google_oauth.apagar_token("UCx")
    assert google_oauth.ler_token("UCx") is None


def test_conectar_canal(monkeypatch):
    m = molde()

    class Cred:
        token = "tok"

        def to_json(self):
            return json.dumps({"token": "tok", "refresh_token": "r"})

    escopos_pedidos = []
    monkeypatch.setattr(google_oauth, "novas_credenciais", lambda escopos: escopos_pedidos.extend(escopos) or Cred())
    g = GoogleFalso()
    c = google_oauth.conectar(monetizado=True, cliente=g.cliente())
    assert (c.nome, c.youtube_id, c.inscritos, c.molde_id, c.monetizado) == ("Fatos Incríveis", "UCmeu", 1200, m.id, True)
    assert google_oauth.ESCOPO_RECEITA in escopos_pedidos
    assert google_oauth.ler_token("UCmeu")["refresh_token"] == "r"
    assert [x.nome for x in google_oauth.canais()] == ["Fatos Incríveis"]
    google_oauth.desconectar(c.id)
    assert google_oauth.ler_token("UCmeu") is None


def test_login_sem_arquivo_oauth():
    with pytest.raises(google_oauth.ErroLogin):
        google_oauth.iniciar_login()


# ---------- Agenda ----------

def test_proximo_horario_respeita_fuso_e_semana():
    m = molde()
    c = canal(m.id)
    dados = moldes.dados_de(m)
    segunda = datetime(2030, 1, 7, 0, 0, tzinfo=timezone.utc)  # domingo 21h em Brasília
    h = upload.proximo_horario(dados, c.id, depois=segunda)
    assert h == datetime(2030, 1, 7, 12, 0, tzinfo=timezone.utc)  # segunda 09:00 em Brasília
    with sessao() as s:
        for hora in [h, h + timedelta(hours=9), h + timedelta(days=1)]:
            s.add(Publicacao(producao_id=video_pronto(m.id).id, canal_id=c.id, agendado_para=hora))
        s.commit()
    # 3 por semana já ocupados: vai para a segunda seguinte
    assert upload.proximo_horario(dados, c.id, depois=segunda) == datetime(2030, 1, 14, 12, 0, tzinfo=timezone.utc)


def test_molde_sem_postagem():
    m = molde(por_semana=0)
    with pytest.raises(upload.ErroUpload):
        upload.proximo_horario(moldes.dados_de(m), canal(m.id).id)


def test_agendar_pega_escolhas_e_canal():
    m = molde()
    canal(m.id, "en")
    c_pt = canal(m.id, "pt")
    pub = upload.agendar(video_pronto(m.id, sintetico=True).id)
    assert pub.canal_id == c_pt.id and pub.titulo == "Título escolhido" and pub.categoria == 28
    assert pub.thumb.endswith("thumb_2.jpg") and pub.sintetico
    from lampworks.db import como_utc
    assert como_utc(pub.agendado_para) > agora() and pub.status == "na_fila"
    with pytest.raises(upload.ErroUpload):
        upload.agendar(pub.producao_id)  # já está na fila


def test_agendar_exige_video_aprovado_e_canal():
    m = molde()
    with pytest.raises(upload.ErroUpload, match="checagem"):
        upload.agendar(video_pronto(m.id, ok=False).id)
    with pytest.raises(upload.ErroUpload, match="Vincule o canal"):
        upload.agendar(video_pronto(m.id).id)
    canal(m.id)
    with pytest.raises(upload.ErroUpload, match="20 minutos"):
        upload.agendar(video_pronto(m.id).id, quando=agora() + timedelta(minutes=5))


# ---------- Envio ----------

def test_envio_resumivel_agenda_privado():
    m = molde()
    canal(m.id)
    pub = upload.agendar(video_pronto(m.id, sintetico=True).id)
    g = GoogleFalso()
    pub = upload.enviar(pub.id, g.cliente())
    assert pub.status == "agendado" and pub.youtube_id == "VID123", pub.erro
    st = g.corpo_video["status"]
    assert st["privacyStatus"] == "private" and st["publishAt"].endswith(".000Z")
    assert st["containsSyntheticMedia"] is True and st["selfDeclaredMadeForKids"] is False
    sn = g.corpo_video["snippet"]
    assert sn["title"] == "Título escolhido" and sn["categoryId"] == "28" and sn["defaultAudioLanguage"] == "pt"
    assert len(g.recebido) == 700_000 and g.pedacos == 3
    assert "POST /upload/youtube/v3/thumbnails/set" in g.pedidos
    uso = cota.uso_hoje()
    assert uso["uploads"] == 1 and uso["unidades"] == 50


def test_internet_cai_e_continua_de_onde_parou():
    m = molde()
    canal(m.id)
    pub = upload.agendar(video_pronto(m.id).id)
    g = GoogleFalso(cair_no_pedaco=2)
    pub = upload.enviar(pub.id, g.cliente())
    assert pub.status == "agendado", pub.erro
    assert len(g.recebido) == 700_000  # nada repetido, nada faltando


def test_thumbnail_sem_canal_verificado_so_avisa():
    m = molde()
    canal(m.id)
    pub = upload.enviar(upload.agendar(video_pronto(m.id).id).id, GoogleFalso(thumb_status=403).cliente())
    assert pub.status == "agendado" and "verificado" in pub.aviso


def test_limite_de_uploads_adia_para_amanha():
    salvar_chave("LAMPWORKS_COTA_UPLOADS", "0")
    m = molde()
    canal(m.id)
    pub = upload.enviar(upload.agendar(video_pronto(m.id).id).id, GoogleFalso().cliente())
    assert pub.status == "na_fila" and pub.adiado_ate is not None and "amanhã" in pub.aviso
    assert upload.proxima_da_fila() is None


def test_horario_vencido_e_reagendado_sozinho():
    m = molde()
    c = canal(m.id)
    pub = upload.agendar(video_pronto(m.id).id)
    with sessao() as s:
        p = s.get(Publicacao, pub.id)
        p.agendado_para = agora() - timedelta(hours=2)
        s.add(p)
        s.commit()
    pub = upload.enviar(pub.id, GoogleFalso().cliente())
    assert pub.status == "agendado" and "já tinha passado" in pub.aviso


def test_erro_do_google_fica_gravado():
    m = molde()
    canal(m.id)
    pub = upload.agendar(video_pronto(m.id).id)

    def ruim(req):
        return __import__("httpx").Response(400, text="invalidTitle")

    import httpx
    pub = upload.enviar(pub.id, httpx.Client(transport=httpx.MockTransport(ruim)))
    assert pub.status == "erro" and "invalidTitle" in pub.erro


def test_editar_reagendar_cancelar_e_sincronizar():
    m = molde()
    canal(m.id)
    g = GoogleFalso()
    pub = upload.enviar(upload.agendar(video_pronto(m.id).id).id, g.cliente())
    upload.editar(pub.id, titulo="Novo título", cliente=g.cliente())
    assert g.atualizacoes[-1]["part"] == "snippet" and g.atualizacoes[-1]["snippet"]["title"] == "Novo título"
    novo = agora() + timedelta(days=3)
    upload.reagendar(pub.id, novo, cliente=g.cliente())
    assert g.atualizacoes[-1]["status"]["publishAt"].startswith(novo.strftime("%Y-%m-%dT%H:%M"))
    # passou do horário: sincronizar marca como publicado
    with sessao() as s:
        p = s.get(Publicacao, pub.id)
        p.agendado_para = agora() - timedelta(minutes=5)
        s.add(p)
        s.commit()
    assert upload.sincronizar(g.cliente()) == 1 and upload.obter(pub.id).status == "publicado"
    # outro vídeo: cancelar depois de enviado tira a data (fica privado)
    pub2 = upload.enviar(upload.agendar(video_pronto(m.id).id).id, GoogleFalso().cliente())
    g2 = GoogleFalso()
    assert upload.cancelar(pub2.id, g2.cliente()).status == "cancelado"
    assert "publishAt" not in g2.atualizacoes[-1]["status"]


def test_continua_privado_avisa_auditoria():
    m = molde()
    canal(m.id)
    g = GoogleFalso(privacidade="private")
    pub = upload.enviar(upload.agendar(video_pronto(m.id).id).id, g.cliente())
    with sessao() as s:
        p = s.get(Publicacao, pub.id)
        p.agendado_para = agora() - timedelta(hours=1)
        s.add(p)
        s.commit()
    assert upload.sincronizar(g.cliente()) == 0
    assert "auditoria" in upload.obter(pub.id).aviso


def test_fila_envia_na_ordem():
    m = molde()
    canal(m.id)
    a = upload.agendar(video_pronto(m.id).id)
    b = upload.agendar(video_pronto(m.id).id)
    g = GoogleFalso()
    assert upload.enviar_fila(g.cliente()) == [a.id, b.id]
    assert upload.resumo()["agendado"] == 2
