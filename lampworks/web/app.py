"""Interface web local (FastAPI + Jinja2 + HTMX, sem build de front-end)."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

import json
import re
import shutil
import uuid

from fastapi import File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import ValidationError

from lampworks import __version__, cota, estilos, google_oauth, ideias, midia, moldes, painel, producao, referencia, upload
from lampworks import trabalhos
from lampworks.web import graficos
from lampworks.db import Ideia as IdeiaDB
from lampworks.db import sessao as sessao_db
from lampworks.producao import fila
from lampworks.provedores import texto
from lampworks.config import ler_chave, pasta_dados, salvar_chave
from lampworks.db import obter_engine, resumo_painel
from lampworks.provedores.chaves import POR_NOME, estado_chaves, testar_chave

AQUI = Path(__file__).parent

MENU = [
    ("dashboard", "Dashboard", "/", "casa"),
    ("ideias", "Ideias", "/ideias", "lupa"),
    ("moldes", "Moldes", "/moldes", "camadas"),
    ("producao", "Produção", "/producao", "play"),
    ("upload", "Upload", "/upload", "nuvem"),
    ("analytics", "Analytics", "/analytics", "barras"),
    ("custos", "Custos de IA", "/custos", "moeda"),
    ("configuracoes", "Configurações", "/configuracoes", "engrenagem"),
    ("skills", "Skills & MCP", "/skills", "agente"),
]

EM_BREVE = {
}


def _brl(valor: float) -> str:
    texto = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


def _compacto(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M".replace(".0M", "M")
    if n >= 1_000:
        return f"{n / 1_000:.1f}K".replace(".0K", "K")
    return str(n)


def _data_local(dt, fuso: str | None = None) -> str:
    """Data em horário local do canal: '20/12 às 18:00'."""
    if dt is None:
        return "—"
    from zoneinfo import ZoneInfo

    from lampworks.db import como_utc

    try:
        z = ZoneInfo(fuso or "America/Sao_Paulo")
    except Exception:
        z = ZoneInfo("America/Sao_Paulo")
    return como_utc(dt).astimezone(z).strftime("%d/%m/%Y às %H:%M")


def create_app() -> FastAPI:
    app = FastAPI(title="LampWorks", version=__version__, docs_url="/api/docs")
    app.mount("/static", StaticFiles(directory=AQUI / "static"), name="static")
    templates = Jinja2Templates(directory=AQUI / "templates")
    templates.env.filters["brl"] = _brl
    templates.env.filters["compacto"] = _compacto
    templates.env.filters["data_local"] = _data_local
    templates.env.globals.update(menu=MENU, versao=__version__)
    templates.env.globals["modo_ia"] = texto.modo_ia

    obter_engine()  # cria o banco na primeira vez

    def pagina(request: Request, nome: str, ativo: str, **ctx) -> HTMLResponse:
        return templates.TemplateResponse(request, nome, {"ativo": ativo, **ctx})

    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request):
        from lampworks import hermes

        chaves = {c["nome"]: c for c in estado_chaves()}
        primeiro = (("Conectar o LampWorks ao Hermes (Skills & MCP)", hermes.instalado())
                    if texto.modo_ia() == "agente" else
                    ("Colar a chave do Claude", chaves["ANTHROPIC_API_KEY"]["configurada"]))
        passos = [
            primeiro,
            ("Colar a chave da YouTube Data API", chaves["YOUTUBE_API_KEY"]["configurada"]),
            ("Caçar a primeira ideia", ideias.ja_cacou()),
        ]
        res = painel.resumo()
        canais_top = sorted(res["canais"], key=lambda c: -c["inscritos"])[:4]
        return pagina(request, "dashboard.html", "dashboard",
                      resumo=resumo_painel(), passos=passos, painel=res, canais_top=canais_top,
                      g_views=graficos.linha(res["serie_total"]),
                      primeira_vez=not all(feito for _, feito in passos))

    @app.get("/configuracoes", response_class=HTMLResponse)
    def configuracoes(request: Request, salvo: int = 0):
        chaves = estado_chaves()
        grupos: dict[str, list[dict]] = {}
        for c in chaves:
            grupos.setdefault(c["grupo"], []).append(c)
        return pagina(request, "configuracoes.html", "configuracoes",
                      grupos=grupos, salvo=salvo, pasta=str(pasta_dados()), modo_ia=texto.modo_ia())

    @app.post("/configuracoes/salvar")
    async def salvar(request: Request):
        form = await request.form()
        if form.get("modo_ia") in ("agente", "api"):
            salvar_chave("LAMPWORKS_MODO_IA", str(form["modo_ia"]))
        for nome in POR_NOME:
            valor = str(form.get(nome, "")).strip()
            if valor:  # campo vazio = manter a chave atual
                salvar_chave(nome, valor)
            if form.get(f"remover_{nome}"):
                salvar_chave(nome, "")
        return RedirectResponse("/configuracoes?salvo=1", status_code=303)

    @app.post("/configuracoes/testar/{nome}", response_class=HTMLResponse)
    async def testar(request: Request, nome: str):
        resultado = await testar_chave(nome)
        return templates.TemplateResponse(request, "_resultado_teste.html",
                                          {"r": resultado})

    @app.get("/api/status")
    def status():
        """Estado do app para agentes. Nunca devolve o valor das chaves."""
        return {
            "versao": __version__,
            "pasta_dados": str(pasta_dados()),
            "chaves": {c["nome"]: c["configurada"] for c in estado_chaves()},
            "painel": {k: v for k, v in resumo_painel().items() if k != "canais"},
        }

    # ---------- Ideias ----------

    @app.get("/ideias", response_class=HTMLResponse)
    def pagina_ideias(request: Request):
        return pagina(request, "ideias.html", "ideias",
                      tem_chave=bool(ler_chave("YOUTUBE_API_KEY")),
                      tem_ia=texto.provedor_disponivel() is not None,
                      uso=cota.uso_hoje(), recentes=ideias.buscas_recentes(),
                      guardadas=ideias.ideias_guardadas(), idiomas=ideias.IDIOMAS,
                      lista_moldes=moldes.listar())

    @app.post("/ideias/cacar", response_class=HTMLResponse)
    async def cacar(request: Request, nicho: str = Form(""), idioma: str = Form("pt"),
                    formato: str = Form("todos"), forcar: str = Form("")):
        erro, resultado = None, None
        try:
            resultado = await ideias.cacar(nicho, idioma, formato, forcar=bool(forcar))
        except (ideias.SemChave, ideias.CotaEsgotada, ideias.ErroYouTube, ValueError) as e:
            erro = str(e)
        return templates.TemplateResponse(request, "_resultados.html", {
            "r": resultado, "erro": erro, "uso": cota.uso_hoje(),
            "tem_ia": texto.provedor_disponivel() is not None})

    @app.post("/ideias/angulos/{video_id}", response_class=HTMLResponse)
    async def angulos(request: Request, video_id: str, novos: str = Form("")):
        erro, lista = None, ideias.angulos_salvos(video_id)
        if novos or not lista:
            try:
                await ideias.gerar_angulos(video_id)
                lista = ideias.angulos_salvos(video_id)
            except (texto.SemProvedor, texto.ErroIA, ValueError) as e:
                erro = str(e)
        guardados = {i.angulo_id for i in ideias.ideias_guardadas()}
        return templates.TemplateResponse(request, "_angulos.html", {
            "angulos": lista, "erro": erro, "video_id": video_id, "guardados": guardados})

    @app.post("/ideias/guardar/{angulo_id}", response_class=HTMLResponse)
    def guardar(request: Request, angulo_id: int):
        try:
            ideias.guardar_ideia(angulo_id)
        except ValueError as e:
            return HTMLResponse(f'<span class="res erro">{e}</span>')
        return templates.TemplateResponse(request, "_guardada.html", {
            "guardadas": ideias.ideias_guardadas(), "oob": True, "lista_moldes": moldes.listar()})

    @app.post("/ideias/{ideia_id}/molde", response_class=HTMLResponse)
    def ligar_molde(request: Request, ideia_id: int, molde_id: int = Form(...)):
        erro = None
        try:
            moldes.ligar_ideia(ideia_id, molde_id)
        except ValueError as e:
            erro = str(e)
        return templates.TemplateResponse(request, "_guardadas.html", {
            "guardadas": ideias.ideias_guardadas(), "lista_moldes": moldes.listar(), "erro": erro})

    # ---------- Moldes ----------

    def _form_molde(request: Request, d: dict, molde_id=None, analise=None, erros=None,
                    status_code: int = 200):
        return templates.TemplateResponse(request, "molde_form.html", {
            "ativo": "moldes", "d": d, "molde_id": molde_id, "analise": analise,
            "erros": erros or [], "estilos": estilos.listar(), "categorias": moldes.CATEGORIAS,
            "provedores_voz": moldes.PROVEDORES_VOZ}, status_code=status_code)

    def _analise_ctx(analise_id: int | None) -> dict | None:
        if analise_id is None:
            return None
        a, res = referencia.obter(analise_id), referencia.resultado(analise_id)
        return {"id": analise_id, "nome": a.nome_original, **res} if a and res else None

    @app.get("/moldes", response_class=HTMLResponse)
    def lista_moldes(request: Request, salvo: int = 0):
        itens = []
        for m in moldes.listar():
            d = moldes.dados_de(m)
            itens.append({"id": m.id, "d": d, "estilo": estilos.obter(d.estilo_edicao)})
        return pagina(request, "moldes.html", "moldes", itens=itens, salvo=salvo,
                      analises=referencia.recentes())

    @app.get("/moldes/novo", response_class=HTMLResponse)
    def novo_molde(request: Request, analise: int | None = None):
        if analise is not None:
            ctx = _analise_ctx(analise)
            if ctx is None:
                raise HTTPException(404, "Análise não encontrada ou ainda não terminou.")
            return _form_molde(request, {**ctx["molde"], "estilo_edicao": "__aprendido__"}, analise=ctx)
        return _form_molde(request, moldes.padrao("Meu canal").model_dump())

    @app.get("/moldes/{molde_id}", response_class=HTMLResponse)
    def editar_molde(request: Request, molde_id: int):
        m = moldes.obter(molde_id)
        if m is None:
            raise HTTPException(404, "Molde não encontrado.")
        return _form_molde(request, json.loads(m.dados), molde_id=molde_id)

    @app.post("/moldes/salvar")
    async def salvar_molde(request: Request):
        form = dict(await request.form())
        bruto = moldes.de_formulario(form)
        molde_id = int(form["molde_id"]) if form.get("molde_id") else None
        analise_id = int(form["analise_id"]) if form.get("analise_id") else None
        aprendido = bruto["estilo_edicao"] == "__aprendido__"
        validar = {**bruto, "estilo_edicao": "dinamico"} if aprendido else bruto
        analise = _analise_ctx(analise_id)
        try:
            dados = moldes.MoldeDados.model_validate(validar)
            if aprendido:
                if analise is None:
                    raise ValueError("A análise do vídeo não existe mais.")
                referencia.salvar_molde(analise_id, dados, usar_estilo_aprendido=True)
            elif molde_id:
                moldes.atualizar(molde_id, dados)
            else:
                moldes.criar(dados)
        except ValidationError as e:
            return _form_molde(request, bruto, molde_id, analise, moldes.erros_legiveis(e), 422)
        except ValueError as e:
            return _form_molde(request, bruto, molde_id, analise, [str(e)], 422)
        return RedirectResponse("/moldes?salvo=1", status_code=303)

    @app.post("/moldes/{molde_id}/apagar")
    def apagar_molde(molde_id: int):
        moldes.apagar(molde_id)
        return RedirectResponse("/moldes", status_code=303)

    @app.get("/moldes/{molde_id}/exportar")
    def exportar_molde(molde_id: int):
        try:
            dados = moldes.exportar(molde_id)
        except ValueError:
            raise HTTPException(404, "Molde não encontrado.")
        nome = estilos.slug_de(dados["nome_canal"])
        return JSONResponse(dados, headers={"Content-Disposition": f'attachment; filename="molde-{nome}.json"'})

    # ---------- Aprender com vídeo de referência ----------

    @app.get("/aprender", response_class=HTMLResponse)
    def pagina_aprender(request: Request):
        return pagina(request, "aprender.html", "moldes", analises=referencia.recentes(),
                      tem_ia=texto.provedor_disponivel() is not None)

    @app.post("/aprender")
    async def enviar_referencia(arquivo: UploadFile = File(...)):
        nome = arquivo.filename or "video.mp4"
        sufixo = ("." + nome.rsplit(".", 1)[-1].lower()) if "." in nome else ""
        if sufixo not in referencia.EXTENSOES:
            raise HTTPException(400, "Formato não suportado. Envie MP4, MOV, MKV, WEBM, AVI ou M4V.")
        destino = referencia.pasta_referencias() / f"{uuid.uuid4().hex}{sufixo}"
        with destino.open("wb") as f:
            shutil.copyfileobj(arquivo.file, f)
        analise_id = referencia.iniciar(destino, nome_original=nome, copiar=False)
        return RedirectResponse(f"/aprender/{analise_id}", status_code=303)

    @app.get("/aprender/{analise_id}", response_class=HTMLResponse)
    def ver_analise(request: Request, analise_id: int):
        a = referencia.obter(analise_id)
        if a is None:
            raise HTTPException(404, "Análise não encontrada.")
        return pagina(request, "analise.html", "moldes", a=a, etapas=referencia.ETAPAS,
                      res=referencia.resultado(analise_id))

    @app.get("/aprender/{analise_id}/estado", response_class=HTMLResponse)
    def estado_analise(request: Request, analise_id: int):
        a = referencia.obter(analise_id)
        if a is None:
            raise HTTPException(404, "Análise não encontrada.")
        resp = templates.TemplateResponse(request, "_analise_estado.html", {
            "a": a, "etapas": referencia.ETAPAS, "res": referencia.resultado(analise_id)})
        if a.status in ("pronta", "erro"):
            resp.headers["HX-Refresh"] = "true"  # recarrega a página com o resultado
        return resp

    @app.get("/aprender/{analise_id}/quadro/{nome}")
    def quadro(analise_id: int, nome: str):
        if not re.fullmatch(r"quadro_\d{2}\.jpg", nome):
            raise HTTPException(404)
        caminho = referencia.pasta_quadros(analise_id) / nome
        if not caminho.exists():
            raise HTTPException(404)
        return FileResponse(caminho, media_type="image/jpeg")

    # ---------- Produção ----------

    def _ideias_prontas() -> list:
        from sqlmodel import select

        with sessao_db() as s:
            return list(s.exec(select(IdeiaDB).where(IdeiaDB.status == "pronta")))

    @app.get("/producao", response_class=HTMLResponse)
    def pagina_producao(request: Request, criados: int = 0, erro: str = ""):
        return pagina(request, "producao.html", "producao", lista_moldes=moldes.listar(),
                      prontas=_ideias_prontas(), nomes_moldes={m.id: m.nome for m in moldes.listar()},
                      tem_ia=texto.provedor_disponivel() is not None, criados=criados,
                      itens=producao.listar(), resumo=fila.resumo(), etapas=producao.ETAPAS, erro=erro)

    @app.get("/producao/fila", response_class=HTMLResponse)
    def parcial_fila(request: Request):
        return templates.TemplateResponse(request, "_fila.html", {
            "itens": producao.listar(), "resumo": fila.resumo(),
            "nomes_moldes": {m.id: m.nome for m in moldes.listar()}})

    @app.post("/producao/estimar", response_class=HTMLResponse)
    async def estimar(request: Request):
        form = await request.form()
        n = len(form.getlist("ideias")) + len([t for t in str(form.get("temas", "")).splitlines() if t.strip()])
        molde_id = int(form["molde_id"]) if form.get("molde_id") else None
        est = fila.estimar_custo(max(n, 1), molde_id)
        return templates.TemplateResponse(request, "_estimativa.html", {"e": est, "n": n})

    @app.post("/producao/criar")
    async def criar_producao(request: Request):
        form = await request.form()
        criados = 0
        try:
            if form.get("demo"):
                molde_id = int(form["molde_id"])
                producao.criar(molde_id, demo=True)
                criados = 1
            else:
                for ideia_id in form.getlist("ideias"):
                    with sessao_db() as s:
                        ideia = s.get(IdeiaDB, int(ideia_id))
                    if ideia and ideia.molde_id:
                        producao.criar(ideia.molde_id, ideia_id=ideia.id)
                        criados += 1
                temas = [t.strip() for t in str(form.get("temas", "")).splitlines() if t.strip()]
                if temas:
                    if not form.get("molde_id"):
                        raise ValueError("Escolha o Molde para os temas.")
                    for t in temas[:50]:
                        producao.criar(int(form["molde_id"]), tema=t)
                        criados += 1
        except ValueError as e:
            raise HTTPException(400, str(e))
        trabalhos.iniciar_tudo()
        return RedirectResponse(f"/producao?criados={criados}", status_code=303)

    @app.post("/producao/roteiro")
    async def produzir_roteiro_colado(molde_id: int = Form(...), roteiro_json: str = Form(...),
                                      metadados_json: str = Form("")):
        from pydantic import ValidationError

        from lampworks.producao import roteiro as mod_roteiro

        try:
            rot = mod_roteiro.Roteiro.model_validate_json(roteiro_json)
            meta = mod_roteiro.Metadados.model_validate_json(metadados_json) if metadados_json.strip() else None
            producao.criar(molde_id, roteiro_pronto=rot, metadados_prontos=meta)
        except ValidationError as e:
            erros = "; ".join(f"{'.'.join(str(x) for x in err['loc'])}: {err['msg']}" for err in e.errors()[:4])
            return _volta("/producao", f"Roteiro em formato inválido ({erros}).")
        except ValueError as e:
            return _volta("/producao", str(e))
        trabalhos.iniciar_tudo()
        return RedirectResponse("/producao?criados=1", status_code=303)

    @app.post("/producao/ligar")
    def ligar_fila():
        trabalhos.iniciar_tudo()
        return RedirectResponse("/producao", status_code=303)

    def _producao_ou_404(pid: int):
        p = producao.obter(pid)
        if p is None:
            raise HTTPException(404, "Vídeo não encontrado.")
        return p

    @app.get("/producao/{pid}", response_class=HTMLResponse)
    def ver_producao(request: Request, pid: int):
        p = _producao_ou_404(pid)
        molde = moldes.obter(p.molde_id) if p.molde_id else None
        from lampworks.db import Publicacao
        from sqlmodel import col, select

        with sessao_db() as s:
            pub = s.exec(select(Publicacao).where(Publicacao.producao_id == pid)
                         .order_by(col(Publicacao.id).desc())).first()
        padrao = upload.canal_para(p) if p.status == "pronto" else None
        return pagina(request, "producao_ver.html", "producao", p=p, arq=producao.arquivos(p), molde=molde,
                      formato=moldes.dados_de(molde).formato if molde else "longo", etapas=producao.ETAPAS,
                      pub=pub, canais=[c for c in google_oauth.canais() if c.ativo], canal_padrao=padrao,
                      erro=request.query_params.get("erro", ""),
                      fuso=moldes.dados_de(molde).postagem.fuso if molde else "America/Sao_Paulo")

    @app.get("/producao/{pid}/arquivo/{nome}")
    def arquivo_producao(pid: int, nome: str):
        if nome not in ("video.mp4", "thumb_1.jpg", "thumb_2.jpg"):
            raise HTTPException(404)
        caminho = Path(_producao_ou_404(pid).pasta) / nome
        if not caminho.exists():
            raise HTTPException(404)
        return FileResponse(caminho, media_type="video/mp4" if nome.endswith(".mp4") else "image/jpeg")

    @app.post("/producao/{pid}/escolher")
    def escolher(pid: int, titulo: int | None = Form(None), thumb: int | None = Form(None)):
        _producao_ou_404(pid)
        producao.escolher(pid, titulo, thumb)
        return RedirectResponse(f"/producao/{pid}", status_code=303)

    @app.post("/producao/{pid}/refazer")
    def refazer(pid: int, desde: str = Form("montagem")):
        _producao_ou_404(pid)
        producao.refazer(pid, desde)
        trabalhos.iniciar_tudo()
        return RedirectResponse(f"/producao/{pid}", status_code=303)

    @app.post("/producao/{pid}/cancelar")
    def cancelar(pid: int):
        fila.cancelar(pid)
        return RedirectResponse("/producao", status_code=303)

    # ---------- Upload ----------

    def _quando(texto_: str, molde_id: int | None):
        """'2026-12-20T18:00' no fuso do Molde -> datetime UTC (vazio = próximo horário)."""
        from datetime import datetime
        from zoneinfo import ZoneInfo

        if not texto_:
            return None
        fuso = "America/Sao_Paulo"
        if molde_id and moldes.obter(molde_id):
            fuso = moldes.dados_de(moldes.obter(molde_id)).postagem.fuso
        try:
            return datetime.fromisoformat(texto_).replace(tzinfo=ZoneInfo(fuso))
        except ValueError:
            raise HTTPException(400, "Data inválida.")

    def _volta(url: str, erro: str = ""):
        from urllib.parse import quote

        return RedirectResponse(url + (f"?erro={quote(erro)}" if erro else ""), status_code=303)

    def _ctx_fila():
        from lampworks.db import Canal, Producao
        from sqlmodel import select

        with sessao_db() as s:
            canais_ = {c.id: c for c in s.exec(select(Canal))}
            prods = {p.id: p for p in s.exec(select(Producao))}
        pubs = upload.listar()
        fusos = {}
        for pub in pubs:
            p = prods.get(pub.producao_id)
            if p and p.molde_id and p.molde_id not in fusos and moldes.obter(p.molde_id):
                fusos[p.molde_id] = moldes.dados_de(moldes.obter(p.molde_id)).postagem.fuso
        return {"pubs": pubs, "canais_por_id": canais_, "producoes": prods, "fusos": fusos,
                "resumo_up": upload.resumo(), "uso": cota.uso_hoje()}

    @app.get("/upload", response_class=HTMLResponse)
    def pagina_upload(request: Request, erro: str = ""):
        return pagina(request, "upload.html", "upload", canais=google_oauth.canais(), lista_moldes=moldes.listar(),
                      tem_cliente=bool(ler_chave("GOOGLE_CLIENT_SECRET_FILE")), login=google_oauth.estado_login(),
                      erro=erro, **_ctx_fila())

    @app.get("/upload/fila", response_class=HTMLResponse)
    def parcial_upload(request: Request):
        return templates.TemplateResponse(request, "_publicacoes.html", _ctx_fila())

    @app.post("/canais/conectar", response_class=HTMLResponse)
    def conectar_canal(request: Request, monetizado: str = Form("")):
        try:
            estado = google_oauth.iniciar_login(bool(monetizado))
        except google_oauth.ErroLogin as e:
            estado = {"status": "erro", "mensagem": str(e)}
        return templates.TemplateResponse(request, "_login.html", {"login": estado})

    @app.get("/canais/conectar/estado", response_class=HTMLResponse)
    def estado_conexao(request: Request):
        estado = google_oauth.estado_login()
        resp = templates.TemplateResponse(request, "_login.html", {"login": estado})
        if estado["status"] == "ok":
            resp.headers["HX-Refresh"] = "true"
        return resp

    @app.post("/canais/{canal_id}/molde")
    def canal_molde(canal_id: int, molde_id: str = Form(""), idioma: str = Form("")):
        try:
            google_oauth.ligar_molde(canal_id, int(molde_id) if molde_id else None, idioma or None)
        except ValueError as e:
            return _volta("/upload", str(e))
        return _volta("/upload")

    @app.post("/canais/{canal_id}/desconectar")
    def canal_desconectar(canal_id: int):
        google_oauth.desconectar(canal_id)
        return _volta("/upload")

    @app.post("/producao/{pid}/agendar")
    def agendar(pid: int, canal_id: str = Form(""), quando: str = Form("")):
        p = _producao_ou_404(pid)
        try:
            upload.agendar(pid, int(canal_id) if canal_id else None, _quando(quando, p.molde_id))
        except upload.ErroUpload as e:
            return _volta(f"/producao/{pid}", str(e))
        trabalhos.iniciar_tudo()
        return _volta("/upload")

    def _pub_ou_404(pub_id: int):
        pub = upload.obter(pub_id)
        if pub is None:
            raise HTTPException(404, "Publicação não encontrada.")
        return pub

    @app.post("/upload/{pub_id}/editar")
    def editar_pub(pub_id: int, titulo: str = Form(...), descricao: str = Form(...)):
        _pub_ou_404(pub_id)
        try:
            upload.editar(pub_id, titulo, descricao)
        except (upload.ErroUpload, google_oauth.ErroLogin, cota.CotaEsgotada) as e:
            return _volta("/upload", str(e))
        return _volta("/upload")

    @app.post("/upload/{pub_id}/reagendar")
    def reagendar_pub(pub_id: int, quando: str = Form(...)):
        pub = _pub_ou_404(pub_id)
        prod = producao.obter(pub.producao_id)
        try:
            upload.reagendar(pub_id, _quando(quando, prod.molde_id if prod else None))
        except (upload.ErroUpload, google_oauth.ErroLogin, cota.CotaEsgotada) as e:
            return _volta("/upload", str(e))
        return _volta("/upload")

    @app.post("/upload/{pub_id}/cancelar")
    def cancelar_pub(pub_id: int):
        _pub_ou_404(pub_id)
        try:
            upload.cancelar(pub_id)
        except (upload.ErroUpload, google_oauth.ErroLogin, cota.CotaEsgotada) as e:
            return _volta("/upload", str(e))
        return _volta("/upload")

    @app.post("/upload/{pub_id}/tentar")
    def tentar_pub(pub_id: int):
        pub = _pub_ou_404(pub_id)
        if pub.status == "erro":
            from lampworks.upload import _atualizar as atualizar_pub

            atualizar_pub(pub_id, status="na_fila", erro="", adiado_ate=None)
            trabalhos.iniciar_tudo()
        return _volta("/upload")

    @app.get("/upload/{pub_id}/thumb")
    def thumb_pub(pub_id: int):
        pub = _pub_ou_404(pub_id)
        if not pub.thumb or not Path(pub.thumb).exists():
            raise HTTPException(404)
        return FileResponse(pub.thumb, media_type="image/jpeg")

    # ---------- Painel (Analytics) e custos ----------

    @app.get("/analytics", response_class=HTMLResponse)
    def pagina_analytics(request: Request, mes: str = "", erro: str = "", atualizado: int = 0):
        from datetime import date

        if mes and not re.fullmatch(r"\d{4}-\d{2}", mes):
            mes = ""
        res = painel.resumo(mes or None)
        for c in res["canais"]:
            c["grafico"] = graficos.linha(c["serie"], largura=480, altura=180)
        canais_ = google_oauth.canais()
        return pagina(request, "analytics.html", "analytics", r=res, erro=erro, atualizado=atualizado,
                      canais=canais_, nomes={c.id: c.nome for c in canais_},
                      manuais=painel.receitas_manuais(), hoje=date.today().isoformat())

    @app.post("/analytics/atualizar")
    def atualizar_analytics():
        resultados = painel.atualizar_todos()
        erros = "; ".join(f"{r['canal']}: {r['erro']}" for r in resultados if r.get("erro"))
        avisos = "; ".join(f"{r['canal']}: {r['aviso']}" for r in resultados if r.get("aviso"))
        if erros or avisos:
            return _volta("/analytics", " ".join(x for x in (erros, avisos) if x))
        return RedirectResponse(f"/analytics?atualizado={len(resultados)}", status_code=303)

    @app.post("/analytics/receita")
    def nova_receita(canal_id: int = Form(...), tipo: str = Form(...), valor: str = Form(...),
                     descricao: str = Form(""), dia: str = Form("")):
        from datetime import date

        try:
            painel.registrar_receita(canal_id, tipo, float(valor.replace(".", "").replace(",", ".")
                                                         if "," in valor else valor), descricao,
                                     date.fromisoformat(dia) if dia else None)
        except (painel.ErroPainel, ValueError) as e:
            return _volta("/analytics", str(e) if isinstance(e, painel.ErroPainel) else "Valor ou data inválidos.")
        return _volta("/analytics")

    @app.post("/analytics/receita/{receita_id}/apagar")
    def apagar_receita(receita_id: int):
        painel.apagar_receita(receita_id)
        return _volta("/analytics")

    @app.get("/custos", response_class=HTMLResponse)
    def pagina_custos(request: Request, mes: str = ""):
        if mes and not re.fullmatch(r"\d{4}-\d{2}", mes):
            mes = ""
        res = painel.resumo(mes or None)
        return pagina(request, "custos.html", "custos", r=res, nomes={c.id: c.nome for c in google_oauth.canais()},
                      estimativa=fila.estimar_custo(1), modelo_roteiro=texto.modelo_roteiro(),
                      modelo_barato=texto.modelo("barato"), cotacao=texto.cotacao_dolar())

    # ---------- Skills & MCP (piloto automático e agentes) ----------

    @app.get("/skills", response_class=HTMLResponse)
    async def pagina_skills(request: Request, erro: str = "", ok: str = ""):
        from lampworks import hermes, piloto
        from lampworks.mcp_servidor import criar_servidor

        pilotos = []
        for m in moldes.listar():
            p = piloto.obter(m.id)
            pilotos.append({"m": m, "p": p, "custo": piloto.custo_por_dia(m.id),
                            "nicho_molde": moldes.dados_de(m).nicho, "fuso": moldes.dados_de(m).postagem.fuso})
        ferramentas = [{"nome": t.name, "descricao": t.description} for t in await criar_servidor().list_tools()]
        comando, args = hermes.comando_mcp()
        return pagina(request, "skills.html", "skills", pilotos=pilotos, ferramentas=ferramentas,
                      comando=" ".join([comando, *args]), skills=hermes.SKILLS, erro=erro, ok=ok,
                      execucoes={j["id"]: j["quando"] for j in piloto.proximas_execucoes()},
                      tem_ia=texto.provedor_disponivel() is not None)

    @app.post("/skills/piloto/{molde_id}")
    def salvar_piloto(molde_id: int, hora: str = Form("07:00"), nicho: str = Form(""),
                      videos_por_dia: int = Form(1), ativo: str = Form("")):
        from lampworks import piloto

        try:
            piloto.configurar(molde_id, bool(ativo), hora, nicho, videos_por_dia)
        except piloto.ErroPiloto as e:
            return _volta("/skills", str(e))
        trabalhos.iniciar_tudo()
        return RedirectResponse("/skills?ok=Piloto+salvo.", status_code=303)

    @app.post("/skills/piloto/{molde_id}/rodar")
    def rodar_piloto(molde_id: int):
        import threading

        from lampworks import piloto

        threading.Thread(target=piloto._rodar_seguro, args=(molde_id,), daemon=True).start()
        return RedirectResponse("/skills?ok=Piloto+rodando.+Os+vídeos+aparecem+em+Produção.", status_code=303)

    @app.post("/skills/hermes")
    def instalar_hermes(perfil: str = Form("")):
        from lampworks import hermes

        try:
            r = hermes.instalar(perfil.strip() or None)
        except hermes.ErroHermes as e:
            return _volta("/skills", str(e))
        from urllib.parse import quote

        return RedirectResponse("/skills?ok=" + quote(f"Hermes configurado em {r['config']}. Abra uma conversa nova."),
                                status_code=303)

    # ---------- Fechar o app (versão de desktop) ----------

    @app.post("/sair", response_class=HTMLResponse)
    def sair(request: Request):
        if request.client is None or request.client.host not in ("127.0.0.1", "::1", "localhost", "testclient"):
            raise HTTPException(403)
        parar = getattr(request.app.state, "ao_sair", None)
        if parar is None:
            return HTMLResponse("<p>Este LampWorks foi aberto pelo terminal: feche com Ctrl+C.</p>")
        import threading

        threading.Timer(0.5, parar).start()
        return HTMLResponse('<!DOCTYPE html><meta charset="utf-8"><title>LampWorks</title>'
                            '<body style="background:#050b1a;color:#e8eefc;font-family:system-ui;padding:40px">'
                            '<h1>LampWorks fechado</h1><p>Pode fechar esta aba.</p></body>')

    # ---------- Estilos ----------

    @app.get("/estilos", response_class=HTMLResponse)
    def galeria(request: Request):
        return pagina(request, "estilos.html", "moldes", lista=estilos.listar())

    def _estilo_ou_404(slug: str) -> estilos.EstiloPacote:
        e = estilos.obter(slug)
        if e is None:
            raise HTTPException(404, "Estilo não encontrado.")
        return e

    @app.get("/estilos/{slug}/previa.jpg")
    def previa(slug: str, formato: str = "longo"):
        try:
            caminho = estilos.previa_imagem(_estilo_ou_404(slug), "short" if formato == "short" else "longo")
        except midia.ErroMidia as e:
            raise HTTPException(500, str(e))
        return FileResponse(caminho, media_type="image/jpeg", headers={"Cache-Control": "max-age=3600"})

    @app.get("/estilos/{slug}/clipe.mp4")
    def clipe(slug: str):
        try:
            caminho = estilos.previa_clipe(_estilo_ou_404(slug))
        except midia.ErroMidia as e:
            raise HTTPException(500, str(e))
        return FileResponse(caminho, media_type="video/mp4")

    def _em_breve(chave: str):
        titulo, fase, texto = EM_BREVE[chave]

        def rota(request: Request):
            return pagina(request, "em_breve.html", chave,
                          titulo=titulo, fase=fase, texto=texto)

        return rota

    for chave in EM_BREVE:
        app.add_api_route(f"/{chave}", _em_breve(chave), response_class=HTMLResponse,
                          methods=["GET"], name=chave)

    return app

