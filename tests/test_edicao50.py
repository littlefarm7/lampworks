"""5.0: roteiro de edição, Editor automático, compositor HyperFrames, reverse-engineer-video, QA e skills."""
import json
from types import SimpleNamespace as NS

import pytest

from lampworks.producao import edicao, voz


def _cenas(n=4):
    return [NS(narracao=f"Frase número {k} com palavras para cortar bem. Depois vem a virada que importa aqui.",
               texto_tela="TÍTULO" if k == 0 else "", duracao_s=5) for k in range(n)]


def _tempos(cenas):
    return [voz.tempos_estimados(c.narracao, 4.6) for c in cenas]


def test_editor_cria_roteiro_de_edicao_valido():
    cenas = _cenas()
    tempos = _tempos(cenas)
    momentos = edicao.editar(cenas, tempos, "short")
    assert {m.cena for m in momentos} == set(range(4))
    assert momentos[0].texto and momentos[0].som == ["impacto"]  # gancho no quadro 0
    for a, b in zip(momentos, momentos[1:]):
        assert a.camera != b.camera  # nunca a mesma câmera seguida
    inicios = [0.0, 5.2, 10.4, 15.6]
    edl = edicao.resolver(momentos, tempos, inicios, 21.0)
    assert edl[0]["inicio_s"] == 0 and edl[-1]["fim_s"] == 21.0
    assert all(a["fim_s"] == b["inicio_s"] for a, b in zip(edl, edl[1:]))
    val = edicao.validar(edl, 21.0, "short")
    assert val["ok"], val
    md = edicao.tabela_md(edl, "Teste")
    assert "| Tempo |" in md and "power2.inOut" in md


def test_corte_cai_na_palavra():
    cenas = _cenas(1)
    tempos = _tempos(cenas)
    m = edicao.Momento(cena=0, na_palavra=5)
    edl = edicao.resolver([edicao.Momento(cena=0), m], tempos, [1.0], 6.0, entrada=0.1)
    assert abs(edl[1]["inicio_s"] - (1.0 + 0.1 + tempos[0][5].ini - 1 / 30)) < 1e-3


def test_editor_respeita_momentos_do_agente_e_numero():
    cenas = [NS(narracao="Todo ano, a Lua se afasta 3,8 centímetros da Terra. Isso muda tudo no futuro.",
                texto_tela="", duracao_s=5)]
    tempos = [voz.tempos_estimados(cenas[0].narracao, 5.5)]
    auto = edicao.editar(cenas, tempos, "short")
    num = next(m for m in auto if m.visual == "numero")
    assert num.numero.valor == 3.8 and num.numero.casas == 1 and "centímetros" in num.numero.sufixo
    assert num.numero.rotulo == "a Lua se afasta" and "pop" in num.som
    meu = [edicao.Momento(cena=0, camera="tremor", transicao="corte", porque="meu")]
    assert edicao.editar(cenas, tempos, "short", ja_feitos=meu) == meu


def test_validar_reprova_texto_sem_tempo_e_trecho_morto():
    base = edicao.Momento(cena=0).model_dump()
    tx = {"conteudo": "UM TEXTO BEM LONGO DEMAIS AQUI", "estilo": "impacto", "posicao": "centro", "destaque": ""}
    edl = [dict(base, inicio_s=0.0, fim_s=0.5, texto=tx),
           dict(base, inicio_s=0.5, fim_s=9.0, camera="parada", texto=None),
           dict(base, inicio_s=9.0, fim_s=11.0, camera="push_in", texto=dict(tx, conteudo="FIM"))]
    edl[0]["fim_s"], edl[1]["inicio_s"] = 0.5, 0.5
    edl.insert(1, dict(base, inicio_s=0.5, fim_s=0.5, camera="push_in", texto=dict(tx, conteudo="OUTRO")))
    val = edicao.validar(edl, 11.0, "short")
    assert not val["ok"] and len(val["graves"]) == 2  # texto sem tempo (o próximo vem em 0,5 s) + trecho morto


def test_casar_palavras_com_reconhecimento_diferente():
    ref = [voz.Palavra("todo", 0.1, 0.3), voz.Palavra("ano", 0.3, 0.5), voz.Palavra("três", 0.6, 0.8),
           voz.Palavra("vírgula", 0.8, 1.0), voz.Palavra("oito", 1.0, 1.2), voz.Palavra("metros", 1.2, 1.6)]
    out = voz._casar("Todo ano 3,8 metros.".split(), ref)
    assert [p.texto for p in out] == ["Todo", "ano", "3,8", "metros."]
    assert abs(out[3].ini - 1.2) < 0.1 and 0.5 <= out[2].ini < out[2].fim <= out[3].ini


def test_compositor_escreve_projeto_dentro_das_regras(tmp_path):
    from PIL import Image

    from lampworks.producao import hf_compositor

    img = tmp_path / "a.jpg"
    Image.new("RGB", (1200, 2000), (240, 240, 240)).save(img)
    cenas = _cenas(2)
    tempos = _tempos(cenas)
    edl = edicao.resolver(edicao.editar(cenas, tempos, "short"), tempos, [0.0, 5.0], 10.0)
    pal = [(p.texto, 0.1 + k * 5 + p.ini, 0.1 + k * 5 + p.fim) for k, t in enumerate(tempos) for p in t]
    idx = hf_compositor.compor(tmp_path / "hf", edl, [{"tipo": "imagem", "arquivo": img, "inicio_s": 0.0},
                                                      {"tipo": "imagem", "arquivo": img, "inicio_s": 5.0}],
                               pal, 10.0, 1080, 1920, 30, {"cor_destaque": "#FFD400"})
    html = idx.read_text(encoding="utf-8")
    assert 'data-composition-id="main"' in html and "window.__timelines[\"main\"]" in html
    assert "http://" not in html and "https://" not in html  # nada da internet
    assert "assets/vendor/gsap.min.js" in html
    dados = json.loads((tmp_path / "hf" / "edicao_compositor.json").read_text())
    assert len(dados["shots"]) == len(edl) and dados["legendas"]
    assert 'class="leg tinta"' in html  # fundo claro e liso (papel): legenda em tinta escura, sem caixa
    # grupos de legenda respeitam tempo de leitura quando a fala deixa
    for g in dados["legendas"]:
        assert g["fim"] > g["ini"]


def test_grupos_de_legenda_quebram_em_frase_e_pausa():
    from lampworks.producao.hf_compositor import grupos_de_legenda

    ws = [("Olá", 0.0, 0.4), ("mundo.", 0.4, 0.9), ("Tudo", 1.3, 1.6), ("bem", 1.6, 1.9), ("por", 1.9, 2.1),
          ("aqui", 2.1, 2.5)]
    gs = grupos_de_legenda(ws, 3)
    assert [w[0] for w in gs[0]] == ["Olá", "mundo."]
    assert all(len(g) <= 5 for g in gs)


def test_alvo_da_estrutura_medida():
    from lampworks import engenharia_edicao

    est = {"titulo": "Ref", "estudo_id": 9,
           "pulso": {"plano_mediano_s": 2.0, "plano_corpo_mediano_s": 1.8, "plano_p25_s": 1.2, "plano_p75_s": 2.6},
           "transicoes_pct": {"corte": 60.0, "blur_swap": 25.0, "whip": 15.0},
           "camera_pct": {"push_in": 50.0, "parada": 30.0, "pan_direita": 20.0},
           "texto": {"planos_com_texto_pct": 80.0}}
    a = engenharia_edicao.alvo_de(est, "short")
    assert a.plano_s == 1.8 and a.cortes_secos_max == 0.6 and "Ref" in a.origem
    assert set(a.transicoes) == {"blur_swap", "whip"} and a.texto_freq == 0.8
    cenas = _cenas(8)
    ms = edicao.editar(cenas, _tempos(cenas), "short", a)
    emendas = [m.transicao for m in ms if m.na_palavra == 0 and m.cena > 0]
    assert set(emendas) <= {"corte", "blur_swap", "whip"}


def test_qa_classifica_achados_do_check():
    from lampworks import qa_video

    chk = {"craft": {"findings": [
        {"severity": "warning", "code": "line_unread", "message": "x", "selector": "#g3", "seconds": 0.6,
         "floorSeconds": 1.0, "time": 2.0},
        {"severity": "warning", "code": "line_unread", "message": "The film's last line", "selector": "#t5",
         "time": 9.0}]},
        "contrast": {"findings": [
            {"severity": "warning", "code": "contrast_aa_failure", "message": "baixo", "selector": "#t0w1", "time": 0.2},
            {"severity": "warning", "code": "contrast_aa_failure", "message": "baixo", "selector": "#t0w1", "time": 3.0}]},
        "layout": {"findings": [{"severity": "warning", "code": "outside_safe_zone",
                                 "message": "outside the safe area: TikTok (right edge).", "selector": "#g1", "time": 1}]}}
    comp = {"textos": [{"i": 0, "entra": 0.1, "n": 3}], "legendas": []}
    niveis = [n["nivel"] for n in qa_video._do_check(chk, comp)]
    assert niveis == ["P2", "P2", "P0", "P2", "P0"]  # layout, contraste (entrada, pousado), legenda, última linha


def test_critica_registra_veredito(tmp_path):
    from lampworks import qa_video

    (tmp_path / "qa" / "critica-1").mkdir(parents=True)
    (tmp_path / "qa" / "critica-1" / "gabarito.json").write_text(json.dumps({"nosso": {"1": "B"}}))
    notas = {"paleta": 8, "formas": 7, "personagens": 7, "tipografia": 8, "luz": 7, "composicao": 7}
    r = qa_video.registrar_critica(tmp_path, {"pares": [{"par": 1, "referencia": "A", "notas": notas,
                                                         "legivel": "sim"}], "consertos": [], "resumo": "ok"})
    assert r["veredito"] == "PASSA" and r["acertou_qual_era_a_referencia"] == 1
    ruim = qa_video.registrar_critica(tmp_path, {"pares": [{"par": 1, "notas": {k: 2 for k in notas}}]})
    assert ruim["veredito"] == "PARAR"
    with pytest.raises(ValueError):
        qa_video.registrar_critica(tmp_path, {"pares": []})


def test_skills_catalogo_fixo_com_licenca():
    from lampworks import hermes, skills_catalogo

    lst = skills_catalogo.listar()
    nomes = {s["nome"] for s in lst["embutidas"]}
    assert {"hyperframes-pro", "motion-design", "reverse-engineer-video"} <= nomes <= set(hermes.SKILLS)
    for s in lst["catalogo"]:
        assert ("MIT" in s["licenca"] or "Apache" in s["licenca"] or "sem licença" in s["licenca"]) and "@" in s["origem"]
    cat = json.loads((hermes.pasta_skills() / "catalogo.json").read_text())
    assert all(len(a["sha256"]) == 64 for b in cat["baixaveis"] for a in b["arquivos"])
    for pasta in ("hyperframes-pro", "motion-design", "reverse-engineer-video"):
        assert list((hermes.pasta_skills() / pasta).glob("LICENSE*")), pasta


def test_prompt_de_ideias_copia_estrutura_e_pede_roteiro_novo():
    from lampworks import ideias

    p = ideias.SISTEMA_ANGULOS
    assert "ESTRUTURA DE EDIÇÃO" in p and "SEMPRE NOVO" in p and "Nunca reaproveite" in p and "COPIAM TUDO" in p
    campos = ideias.AngulosIA.model_json_schema()["$defs"]["AnguloIA"]["properties"]
    assert {"estrutura", "diferente"} <= set(campos)


def test_mcp_tem_as_ferramentas_50():
    import anyio

    from lampworks.mcp_servidor import criar_servidor

    nomes = {t.name for t in anyio.run(criar_servidor().list_tools)}
    assert {"ver_roteiro_edicao", "estrutura_de_edicao", "estrutura_para_roteiro", "qa_do_video", "critica_cega",
            "registrar_critica", "skills_de_producao", "preparar_skills"} <= nomes


def test_pesquisa_de_midia_filtra_licenca_e_mistura_fontes():
    import httpx

    from lampworks import midia_busca

    def resp(req):
        if "openverse" in req.url.host:
            return httpx.Response(200, json={"results": [
                {"id": "a", "title": "Lua", "url": "https://x/a.jpg", "foreign_landing_url": "https://x/a",
                 "creator": "Fulano", "license": "by", "width": 2000, "height": 3000, "source": "flickr"},
                {"id": "b", "title": "Lua NC", "url": "https://x/b.jpg", "license": "by-nc", "width": 4000,
                 "height": 4000}]})
        if "nasa" in req.url.host:
            return httpx.Response(200, json={"collection": {"items": [
                {"data": [{"nasa_id": "PIA1", "title": "Moon", "center": "JPL"}],
                 "links": [{"rel": "preview", "href": "https://x/p.jpg"}]}]}})
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(resp)) as cli:
        r = midia_busca.buscar("moon", "imagem", fontes=["openverse", "nasa"], vertical=True, cliente=cli)
    ids = [x["id"] for x in r["resultados"]]
    assert ids == ["a", "PIA1"]  # NC ficou de fora; fontes intercaladas
    a = r["resultados"][0]
    assert a["licenca"] == "by" and a["precisa_credito"] and "Fulano" in a["credito"]
    assert midia_busca._lic("CC BY-NC-SA 4.0") == "proibida" and midia_busca._lic("Public domain") == "pdm"
    assert midia_busca._lic("CC BY-SA 4.0") == "by-sa" and midia_busca._lic("cc0") == "cc0"


def test_navegador_so_abre_site_publico():
    from lampworks import navegador

    for url in ("file:///etc/passwd", "http://127.0.0.1:8000", "http://localhost/", "ftp://x.org"):
        with pytest.raises(navegador.ErroNavegador):
            navegador._publica(url)
    p = navegador._Texto()
    p.feed("<html><head><title>T</title><style>x{}</style></head><body><p>Oi <a href='https://a.b'>link</a></p>"
           "<script>no()</script></body></html>")
    assert p.titulo == "T" and "Oi" in " ".join(p.partes) and "no()" not in " ".join(p.partes)
    assert p.links == ["https://a.b"]


def test_copiar_estrutura_plano_a_plano():
    cenas = _cenas(3)
    tempos = _tempos(cenas)
    slots = [{"inicio_s": 0.0, "papel": "gancho", "transicao": "corte", "camera": "push_in", "curva": "suave",
              "texto_na_tela": True},
             {"inicio_s": 5.6, "papel": "desenvolvimento", "transicao": "whip", "camera": "pan_direita",
              "curva": "suave", "texto_na_tela": True},
             {"inicio_s": 12.0, "papel": "fecho", "transicao": "blur_swap", "camera": "parada", "curva": "freia",
              "texto_na_tela": False}]
    ms = edicao.seguir_estrutura(slots, cenas, tempos, [0.0, 5.2, 10.4], 16.0)
    assert ms[0].cena == 0 and ms[0].na_palavra == 0 and ms[0].som == ["impacto"]
    assert {(m.cena, m.na_palavra) for m in ms} >= {(0, 0), (1, 0), (2, 0)}  # toda cena corta junto com a fala
    copiados = [m for m in ms if m.porque.startswith("copiado")]
    assert len(copiados) == 3
    assert any(m.transicao in ("whip", "punch_in") and set(m.som) & {"whoosh", "swoosh"} for m in copiados)
    assert ms[0].texto and ms[0].texto.conteudo == "TÍTULO"  # o título da cena entra com a cena
    assert copiados[-1].camera == "deriva"  # parada da referência vira deriva leve
