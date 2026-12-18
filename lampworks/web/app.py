"""Interface web local (FastAPI + Jinja2 + HTMX, sem build de front-end)."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

import json
from urllib.parse import quote
import re
import shutil
import uuid

from fastapi import File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import ValidationError

from lampworks import __version__, cota, estilos, google_oauth, ideias, midia, moldes, painel, producao, referencia, upload
from lampworks import pedidos, trabalhos
from lampworks.web import graficos
from lampworks.db import Ideia as IdeiaDB
from lampworks.db import sessao as sessao_db
from lampworks.producao import fila
from lampworks.config import pasta_dados, salvar_chave
from lampworks.db import obter_engine, resumo_painel
from lampworks.provedores.chaves import POR_NOME, estado_chaves, testar_chave

AQUI = Path(__file__).parent

# 5.2: as 4 abas do dia a dia ficam no topo, grandes; o resto fica em "Mais".
PRINCIPAL = [
    ("ideias", "Ideias", "/ideias", "lampada"),
    ("moldes", "Moldes", "/moldes", "peca"),
    ("upload", "Upload", "/upload", "caixa"),
    ("painel", "Painel", "/painel", "barras"),
]
MENU = [
    ("comecar", "Começar", "/comecar", "bandeira"),
    ("dashboard", "Início", "/", "casa"),
    ("hermes", "Hermes", "/hermes", "agente"),
    ("canais", "Canais", "/canais", "tv"),
    ("producao", "Vídeos", "/producao", "play"),
    ("estudio", "Estúdio", "/estudio", "camadas"),
    ("lab", "Lab", "/lab", "frasco"),
    ("analytics", "Resultados", "/analytics", "tendencia"),
    ("configuracoes", "Ajustes", "/configuracoes", "engrenagem"),
]

# Links diretos do Google Cloud para o assistente de vincular canal.
GOOGLE = {
    "projeto": "https://console.cloud.google.com/projectcreate",
    "api_dados": "https://console.cloud.google.com/apis/library/youtube.googleapis.com",
    "api_analytics": "https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com",
    "consentimento": "https://console.cloud.google.com/auth/branding",
    "publico": "https://console.cloud.google.com/auth/audience",
    "clientes": "https://console.cloud.google.com/auth/clients/create",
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
    templates.env.globals.update(menu=MENU, principal=PRINCIPAL, versao=__version__)

    obter_engine()  # cria o banco na primeira vez

    def pagina(request: Request, nome: str, ativo: str, **ctx) -> HTMLResponse:
        return templates.TemplateResponse(request, nome, {"ativo": ativo, **ctx})

    def _passos() -> list[dict]:
        from lampworks import hermes

        canais_ = [c for c in google_oauth.canais() if c.ativo]
        lista = moldes.listar()
        return [
            {"titulo": "Ligar o Hermes", "feito": hermes.instalado(), "url": "/hermes",
             "texto": "O Hermes (com o Claude) é quem pensa e escreve. Um clique liga ele ao LampWorks."},
            {"titulo": "Vincular o canal do YouTube", "feito": bool(canais_), "url": "/canais/vincular",
             "texto": "Um assistente guia você no Google. É grátis e leva uns 10 minutos, uma vez só."},
            {"titulo": "Criar o Molde do canal", "feito": bool(lista), "url": "/moldes/novo",
             "texto": "O Molde guarda o jeito do canal: nicho, voz, estilo, legendas e horários."},
        ]

    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request):
        passos = _passos()
        res = painel.resumo()
        canais_top = sorted(res["canais"], key=lambda c: -c["inscritos"])[:4]
        lista = moldes.listar()
        d0 = moldes.dados_de(lista[0]) if lista else None
        return pagina(request, "dashboard.html", "dashboard",
                      resumo=resumo_painel(), passos=passos, painel=res, canais_top=canais_top,
                      g_views=graficos.linha(res["serie_total"]),
                      pedidos_hermes=pedidos.gerais(d0.nome_canal if d0 else "", d0.nicho if d0 else "")[:3],
                      primeira_vez=not all(p["feito"] for p in passos))

    @app.get("/comecar", response_class=HTMLResponse)
    def comecar(request: Request):
        passos = _passos()
        proximo = next((i for i, p in enumerate(passos) if not p["feito"]), None)
        lista = moldes.listar()
        d0 = moldes.dados_de(lista[0]) if lista else None
        return pagina(request, "comecar.html", "comecar", passos=passos, proximo=proximo,
                      pedidos_hermes=pedidos.gerais(d0.nome_canal if d0 else "", d0.nicho if d0 else ""))

    @app.get("/configuracoes", response_class=HTMLResponse)
    def configuracoes(request: Request, salvo: int = 0):
        chaves = estado_chaves()
        grupos: dict[str, list[dict]] = {}
        for c in chaves:
            grupos.setdefault(c["grupo"], []).append(c)
        return pagina(request, "configuracoes.html", "configuracoes",
                      grupos=grupos, salvo=salvo, pasta=str(pasta_dados()))

    @app.post("/configuracoes/salvar")
    async def salvar(request: Request):
        form = await request.form()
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

    @app.get("/ideias/simples", response_class=HTMLResponse)
    def pagina_ideias(request: Request):
        return pagina(request, "ideias.html", "ideias",
                      pode_cacar=ideias.pode_cacar(), pesquisas_web=_pesquisas_web(),
                      uso=cota.uso_hoje(), recentes=ideias.buscas_recentes(),
                      guardadas=ideias.ideias_guardadas(), idiomas=ideias.IDIOMAS,
                      lista_moldes=moldes.listar())

    def _pesquisas_web() -> list[dict]:
        from sqlmodel import col, select

        from lampworks.db import Busca

        with sessao_db() as s:
            buscas = list(s.exec(select(Busca).where(Busca.fonte != "youtube_api").order_by(col(Busca.criada_em).desc())))
        vistos, saida = set(), []
        for b in buscas:
            if b.nicho not in vistos:
                vistos.add(b.nicho)
                saida.append({"nicho": b.nicho, "fonte": b.fonte, "quando": b.criada_em})
        return saida[:12]

    @app.post("/ideias/cacar", response_class=HTMLResponse)
    async def cacar(request: Request, nicho: str = Form(""), idioma: str = Form("pt"),
                    formato: str = Form("todos"), forcar: str = Form("")):
        erro, resultado = None, None
        try:
            resultado = await ideias.cacar(nicho, idioma, formato, forcar=bool(forcar))
        except (ideias.SemChave, ideias.CotaEsgotada, ideias.ErroYouTube, ValueError) as e:
            erro = str(e)
        return templates.TemplateResponse(request, "_resultados.html", {
            "r": resultado, "erro": erro, "uso": cota.uso_hoje()})

    @app.post("/ideias/angulos/{video_id}", response_class=HTMLResponse)
    def angulos(request: Request, video_id: str):
        """Mostra os ângulos que o Hermes já escreveu, ou o pedido pronto para copiar."""
        from lampworks.db import VideoYT

        with sessao_db() as s:
            v = s.get(VideoYT, video_id)
        guardados = {i.angulo_id for i in ideias.ideias_guardadas()}
        return templates.TemplateResponse(request, "_angulos.html", {
            "angulos": ideias.angulos_salvos(video_id), "video_id": video_id, "guardados": guardados,
            "pedido_pronto": pedidos.angulos(v.titulo if v else video_id)})

    @app.post("/ideias/estudar/{video_id}")
    async def ideias_estudar(video_id: str, arquivo: UploadFile = File(...), titulo: str = Form("")):
        """Copiar tudo: estuda o arquivo do vídeo viral no Lab, ligado ao link dele (a produção acha sozinha)."""
        from lampworks import estudos

        if not re.match(r"^[A-Za-z0-9_-]{6,20}$", video_id):
            raise HTTPException(400, "Vídeo inválido.")
        nome = arquivo.filename or "video.mp4"
        sufixo = ("." + nome.rsplit(".", 1)[-1].lower()) if "." in nome else ""
        if sufixo not in estudos.EXTENSOES:
            raise HTTPException(400, "Formato não suportado. Envie MP4, MOV, MKV, WEBM, AVI ou M4V.")
        tmp = pasta_dados() / "cache" / f"envio-{uuid.uuid4().hex}{sufixo}"
        tmp.parent.mkdir(parents=True, exist_ok=True)
        with tmp.open("wb") as f:
            shutil.copyfileobj(arquivo.file, f)
        try:
            eid = estudos.iniciar(tmp, (titulo or video_id)[:200], f"https://www.youtube.com/watch?v={video_id}", "")
        finally:
            tmp.unlink(missing_ok=True)
        return RedirectResponse(f"/lab/estudo/{eid}", status_code=303)

    @app.post("/lab/estudo/{eid}/copiar-tudo")
    def lab_copiar_tudo(eid: int, nome_canal: str = Form("")):
        from lampworks import engenharia_edicao, estudos

        e = estudos.obter(eid)
        if e is None:
            raise HTTPException(404, "Estudo não encontrado.")
        try:
            r = engenharia_edicao.molde_que_copia(eid, (nome_canal or f"Cópia de {e.titulo}")[:80])
        except ValueError as err:
            raise HTTPException(400, str(err)) from err
        return RedirectResponse(f"/moldes/{r['molde_id']}", status_code=303)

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

    @app.get("/moldes/classico", response_class=HTMLResponse)
    def lista_moldes(request: Request, salvo: int = 0):
        itens = []
        for m in moldes.listar():
            d = moldes.dados_de(m)
            itens.append({"id": m.id, "d": d, "estilo": estilos.obter(d.estilo_edicao)})
        return pagina(request, "moldes.html", "moldes", itens=itens, salvo=salvo,
                      analises=referencia.recentes(), pedido_molde=pedidos.criar_molde())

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
                      pedido_pronto=pedidos.molde_de_video())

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
                      res=referencia.resultado(analise_id), pedido_pronto=pedidos.molde_de_video())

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
        lista = moldes.listar()
        d0 = moldes.dados_de(lista[0]) if lista else None
        return pagina(request, "producao.html", "producao", lista_moldes=lista,
                      prontas=_ideias_prontas(), nomes_moldes={m.id: m.nome for m in lista}, criados=criados,
                      itens=producao.listar(), resumo=fila.resumo(), etapas=producao.ETAPAS, erro=erro,
                      pedido_pronto=pedidos.gerais(d0.nome_canal if d0 else "", d0.nicho if d0 else "")[1]["texto"])

    @app.get("/producao/fila", response_class=HTMLResponse)
    def parcial_fila(request: Request):
        return templates.TemplateResponse(request, "_fila.html", {
            "itens": producao.listar(), "resumo": fila.resumo(),
            "nomes_moldes": {m.id: m.nome for m in moldes.listar()}})

    @app.post("/producao/criar")
    async def criar_producao(request: Request):
        form = await request.form()
        try:
            producao.criar(int(form["molde_id"]), demo=True)  # vídeo de demonstração (grátis)
        except (KeyError, ValueError) as e:
            raise HTTPException(400, str(e) or "Escolha o Molde.")
        criados = 1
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
                      erro=request.query_params.get("erro", ""), insp=producao.inspecionar(pid),
                      fuso=moldes.dados_de(molde).postagem.fuso if molde else "America/Sao_Paulo")

    # ---------- Estúdio: storyboard, timeline, prévia e aprovação ----------

    # ---------- Viral Learning Lab (4.0) ----------

    @app.get("/lab", response_class=HTMLResponse)
    def lab(request: Request, q: str = "", ok: str = "", erro: str = ""):
        from lampworks import aprendizado, capacidades, conhecimento, estudos

        lista_estudos = [{"e": e, "progresso": estudos.progresso(e)} for e in estudos.listar(30)]
        pendentes = []
        for m in moldes.listar():
            d = moldes.dados_de(m)
            if not d.producao.aprovado:
                pendentes.append({"id": m.id, "nome": m.nome, "capacidades": d.producao.capacidades,
                                  "estudo": d.producao.referencia_estudo_id, "limitacoes": d.producao.limitacoes})
        return pagina(request, "lab.html", "lab", estudos=lista_estudos,
                      caps=[capacidades.para_dict(c) for c in capacidades.listar()],
                      skills=aprendizado.listar_skills(), moldes_pendentes=pendentes,
                      propostas=aprendizado.propostas(), tendencias=conhecimento.relatorio_tendencias()["tendencias"],
                      recursos=aprendizado.listar_recursos()[:30], q=q,
                      achados=conhecimento.buscar(q, limite=30), ok=ok, erro=erro, hf=_hf_status())

    def _hf_status() -> dict:
        from lampworks import hyperframes

        st = hyperframes.status()
        pasta = hyperframes.pasta_projetos()
        st["projetos"] = sorted(p.name for p in pasta.iterdir() if (p / "index.html").exists()) if pasta.exists() else []
        return st

    @app.post("/lab/estudo")
    async def lab_novo_estudo(arquivo: UploadFile = File(...), titulo: str = Form(""), origem: str = Form(""),
                              nicho: str = Form("")):
        from lampworks import estudos

        nome = arquivo.filename or "video.mp4"
        sufixo = ("." + nome.rsplit(".", 1)[-1].lower()) if "." in nome else ""
        if sufixo not in estudos.EXTENSOES:
            raise HTTPException(400, "Formato não suportado. Envie MP4, MOV, MKV, WEBM, AVI ou M4V.")
        tmp = pasta_dados() / "cache" / f"envio-{uuid.uuid4().hex}{sufixo}"
        tmp.parent.mkdir(parents=True, exist_ok=True)
        with tmp.open("wb") as f:
            shutil.copyfileobj(arquivo.file, f)
        try:
            eid = estudos.iniciar(tmp, titulo or Path(nome).stem, origem, nicho)
        finally:
            tmp.unlink(missing_ok=True)
        return RedirectResponse(f"/lab/estudo/{eid}", status_code=303)

    @app.get("/lab/estudo/{eid}", response_class=HTMLResponse)
    def lab_estudo(request: Request, eid: int):
        from lampworks import estudos

        try:
            d = estudos.detalhes(eid, completo=True)
        except ValueError:
            raise HTTPException(404, "Estudo não encontrado.")
        dur = (d.get("visual") or {}).get("duracao_s") or 1
        return pagina(request, "lab_estudo.html", "lab", d=d, dur=dur)

    def _arquivo_do_estudo(eid: int, rel: str) -> Path:
        from lampworks import estudos

        e = estudos.obter(eid)
        if e is None or not e.pasta:
            raise HTTPException(404)
        base = Path(e.pasta).resolve()
        alvo = (base / rel).resolve()
        if base not in alvo.parents or not alvo.is_file():
            raise HTTPException(404)
        return alvo

    @app.get("/lab/estudo/{eid}/arquivo/{rel:path}")
    def lab_arquivo(eid: int, rel: str):
        alvo = _arquivo_do_estudo(eid, rel)
        tipo = {".jpg": "image/jpeg", ".png": "image/png", ".mp4": "video/mp4"}.get(alvo.suffix.lower())
        if tipo is None:
            raise HTTPException(404)
        return FileResponse(alvo, media_type=tipo)

    @app.get("/lab/estudo/{eid}/comparacao.jpg")
    def lab_comparacao(eid: int):
        from lampworks import estudos

        e = estudos.obter(eid)
        caminho = json.loads(e.comparacao or "{}").get("lado_a_lado") if e else None
        if not caminho or not Path(caminho).is_file():
            raise HTTPException(404)
        return FileResponse(caminho, media_type="image/jpeg")

    @app.get("/lab/capacidade/{slug}", response_class=HTMLResponse)
    def lab_capacidade(request: Request, slug: str, ok: str = ""):
        from lampworks import capacidades

        c = capacidades.obter(slug)
        if c is None:
            raise HTTPException(404, "Capacidade não encontrada.")
        return pagina(request, "lab_capacidade.html", "lab", c=capacidades.para_dict(c, codigo=True), ok=ok)

    @app.get("/lab/capacidade/{slug}/demo.mp4")
    def lab_capacidade_demo(slug: str):
        from lampworks import capacidades

        c = capacidades.obter(slug)
        if c is None or not c.demo or not Path(c.demo).is_file():
            raise HTTPException(404)
        alvo = Path(c.demo).resolve()
        if capacidades.pasta_capacidades().resolve() not in alvo.parents:
            raise HTTPException(404)
        return FileResponse(alvo, media_type="video/mp4")

    @app.post("/lab/capacidade/{slug}/aprovar")
    def lab_aprovar_capacidade(slug: str):
        from lampworks import capacidades

        try:
            capacidades.aprovar(slug)
        except ValueError as e:
            return RedirectResponse(f"/lab?erro={quote(str(e))}", status_code=303)
        return RedirectResponse(f"/lab/capacidade/{slug}?ok={quote('Código aprovado. Agora o Hermes pode testar.')}",
                                status_code=303)

    @app.post("/lab/molde/{mid}/aprovar")
    def lab_aprovar_molde(mid: int):
        try:
            moldes.atualizar_campos(mid, {"producao": {"aprovado": True}})
        except ValueError as e:
            return RedirectResponse(f"/lab?erro={quote(str(e))}", status_code=303)
        return RedirectResponse(f"/lab?ok={quote('Molde aprovado.')}#moldes", status_code=303)

    @app.post("/lab/proposta/{pid}/{decisao}")
    def lab_proposta(pid: int, decisao: str):
        from lampworks import aprendizado

        try:
            aprendizado.decidir_proposta(pid, decisao == "aprovar")
        except ValueError as e:
            return RedirectResponse(f"/lab?erro={quote(str(e))}", status_code=303)
        return RedirectResponse(f"/lab?ok={quote('Proposta ' + ('aprovada' if decisao == 'aprovar' else 'recusada') + '.')}#moldes",
                                status_code=303)

    @app.get("/estudio", response_class=HTMLResponse)
    def estudio_lista(request: Request):
        itens = [p for p in producao.listar(60) if p.pasta and (Path(p.pasta) / "roteiro.json").exists()]
        return pagina(request, "estudio_lista.html", "estudio", itens=itens)

    @app.get("/producao/{pid}/estudio", response_class=HTMLResponse)
    def estudio(request: Request, pid: int, ok: str = ""):
        p = _producao_ou_404(pid)
        insp = producao.inspecionar(pid)
        soma = sum(c.get("duracao_s") or 0 for c in insp["cenas"]) or 1
        # as transições sobrepõem as cenas: a linha do tempo segue a duração real do vídeo final
        total = p.duracao_s or soma
        escala = total / soma
        inicio, faixa = 0.0, []
        for c in insp["cenas"]:
            d = (c.get("duracao_s") or 0) * escala
            faixa.append({"cena": c["cena"], "ini_pct": 100 * inicio / total, "larg_pct": 100 * d / total})
            inicio += d
        molde = moldes.obter(p.molde_id) if p.molde_id else None
        return pagina(request, "estudio.html", "estudio", p=p, insp=insp, faixa=faixa, total=total, ok=ok,
                      molde=molde, prod=moldes.dados_de(molde).producao if molde else None,
                      perfis=__import__("lampworks.producao.montagem", fromlist=["x"]).PERFIS)

    @app.post("/producao/{pid}/cena/{n}/revisar")
    def revisar(pid: int, n: int, decisao: str = Form(...), nota: str = Form("")):
        _producao_ou_404(pid)
        try:
            producao.revisar_cena(pid, n, decisao, nota)
        except ValueError as e:
            raise HTTPException(400, str(e))
        from urllib.parse import quote

        msg = f"Cena {n} aprovada." if decisao == "aprovada" else f"Cena {n} rejeitada: o Hermes vê o pedido."
        return RedirectResponse(f"/producao/{pid}/estudio?ok={quote(msg)}#cena-{n}", status_code=303)

    @app.get("/producao/{pid}/cena/{k}.mp4")
    def clipe_cena(pid: int, k: int):
        caminho = Path(_producao_ou_404(pid).pasta) / "cenas" / f"cena_{k:02d}.mp4"
        if not caminho.exists():
            raise HTTPException(404)
        return FileResponse(caminho, media_type="video/mp4")

    @app.get("/moldes/{molde_id}/versoes", response_class=HTMLResponse)
    def versoes_molde(request: Request, molde_id: int):
        m = moldes.obter(molde_id)
        if m is None:
            raise HTTPException(404, "Molde não encontrado.")
        return pagina(request, "molde_versoes.html", "moldes", m=m, versoes=moldes.versoes(molde_id),
                      outros=[x for x in moldes.listar() if x.id != molde_id])

    @app.post("/moldes/{molde_id}/versoes/{versao}/restaurar")
    def restaurar(molde_id: int, versao: int):
        try:
            moldes.restaurar_versao(molde_id, versao)
        except ValueError as e:
            raise HTTPException(404, str(e))
        return RedirectResponse(f"/moldes/{molde_id}/versoes", status_code=303)

    @app.post("/moldes/{molde_id}/combinar")
    def combinar(molde_id: int, estilo_de: int = Form(...), nome: str = Form("")):
        try:
            novo = moldes.combinar(molde_id, estilo_de, nome.strip() or None)
        except ValueError as e:
            raise HTTPException(400, str(e))
        return RedirectResponse(f"/moldes/{novo.id}", status_code=303)

    @app.get("/ideias/pesquisa", response_class=HTMLResponse)
    def pesquisa_web(request: Request, nicho: str):
        from lampworks import pesquisa

        return pagina(request, "pesquisa.html", "ideias", r=pesquisa.relatorio_viral(nicho))

    @app.get("/producao/{pid}/cena/{k}.jpg")
    def quadro_cena(pid: int, k: int):
        caminho = Path(_producao_ou_404(pid).pasta) / "visuais" / f"cena_{k:02d}.jpg"
        if not caminho.exists():
            raise HTTPException(404)
        return FileResponse(caminho, media_type="image/jpeg")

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

        sep = "&" if "?" in url else "?"
        return RedirectResponse(url + (f"{sep}erro={quote(erro)}" if erro else ""), status_code=303)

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

    @app.get("/upload/publicacoes", response_class=HTMLResponse)
    def pagina_upload(request: Request, erro: str = ""):
        return pagina(request, "upload.html", "upload", canais=[c for c in google_oauth.canais() if c.ativo],
                      erro=erro, **_ctx_fila())

    # ---------- Canais (vincular pelo assistente) ----------

    @app.get("/canais", response_class=HTMLResponse)
    def pagina_canais(request: Request, erro: str = "", ok: str = ""):
        canais_ = google_oauth.canais()
        if not canais_ and not erro and not ok:
            return RedirectResponse("/canais/vincular", status_code=303)
        return pagina(request, "canais.html", "canais", canais=canais_, lista_moldes=moldes.listar(),
                      erro=erro, ok=ok)

    @app.get("/canais/vincular", response_class=HTMLResponse)
    def vincular(request: Request, erro: str = "", arquivo: int = 0):
        return pagina(request, "vincular.html", "canais", google=GOOGLE, erro=erro, arquivo_ok=arquivo,
                      tem_cliente=google_oauth.tem_arquivo_cliente(), login=google_oauth.estado_login(),
                      canais=[c for c in google_oauth.canais() if c.ativo], lista_moldes=moldes.listar())

    @app.post("/canais/arquivo")
    async def enviar_arquivo_google(arquivo: UploadFile = File(...)):
        conteudo = await arquivo.read(200_000)
        try:
            google_oauth.salvar_arquivo_cliente(conteudo)
        except google_oauth.ErroLogin as e:
            return _volta("/canais/vincular", str(e))
        return RedirectResponse("/canais/vincular?arquivo=1#passo-5", status_code=303)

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
            return _volta("/canais", str(e))
        return RedirectResponse("/canais?ok=Canal+salvo.", status_code=303)

    @app.post("/canais/{canal_id}/desconectar")
    def canal_desconectar(canal_id: int):
        google_oauth.desconectar(canal_id)
        return RedirectResponse("/canais?ok=Canal+desconectado.", status_code=303)

    @app.post("/producao/{pid}/agendar")
    def agendar(pid: int, canal_id: str = Form(""), quando: str = Form("")):
        p = _producao_ou_404(pid)
        try:
            upload.agendar(pid, int(canal_id) if canal_id else None, _quando(quando, p.molde_id))
        except upload.ErroUpload as e:
            return _volta(f"/producao/{pid}", str(e))
        trabalhos.iniciar_tudo()
        return _volta("/upload?aba=agendados")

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
            return _volta("/upload?aba=agendados", str(e))
        return _volta("/upload?aba=agendados")

    @app.post("/upload/{pub_id}/cancelar")
    def cancelar_pub(pub_id: int):
        _pub_ou_404(pub_id)
        try:
            upload.cancelar(pub_id)
        except (upload.ErroUpload, google_oauth.ErroLogin, cota.CotaEsgotada) as e:
            return _volta("/upload?aba=agendados", str(e))
        return _volta("/upload?aba=agendados")

    @app.post("/upload/{pub_id}/tentar")
    def tentar_pub(pub_id: int):
        pub = _pub_ou_404(pub_id)
        if pub.status == "erro":
            from lampworks.upload import _atualizar as atualizar_pub

            atualizar_pub(pub_id, status="na_fila", erro="", adiado_ate=None)
            trabalhos.iniciar_tudo()
        return _volta("/upload?aba=agendados")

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

    @app.get("/custos")
    def pagina_custos():
        return RedirectResponse("/analytics", status_code=303)  # o app não tem mais custo de IA

    # ---------- Hermes (o agente) e MCP ----------

    @app.get("/skills")
    def skills_antigo():
        return RedirectResponse("/hermes", status_code=303)

    @app.get("/hermes", response_class=HTMLResponse)
    async def pagina_hermes(request: Request, erro: str = "", ok: str = ""):
        from lampworks import hermes
        from lampworks.mcp_servidor import criar_servidor

        ferramentas = [{"nome": t.name, "descricao": t.description} for t in await criar_servidor().list_tools()]
        comando, args = hermes.comando_mcp()
        lista = moldes.listar()
        d0 = moldes.dados_de(lista[0]) if lista else None
        return pagina(request, "hermes.html", "hermes", ferramentas=ferramentas,
                      comando=" ".join([comando, *args]), skills=hermes.SKILLS, erro=erro, ok=ok,
                      instalado=hermes.instalado(), existe=hermes.home_hermes().exists(),
                      pedidos_hermes=pedidos.gerais(d0.nome_canal if d0 else "", d0.nicho if d0 else ""),
                      pedido_molde=pedidos.criar_molde())

    @app.post("/hermes/instalar")
    @app.post("/skills/hermes")
    def instalar_hermes(perfil: str = Form("")):
        from lampworks import hermes

        try:
            hermes.instalar(perfil.strip() or None)
        except hermes.ErroHermes as e:
            return _volta("/hermes", str(e))
        return RedirectResponse("/hermes?ok=" + "Hermes+ligado+ao+LampWorks.+Abra+uma+conversa+nova+no+Hermes.",
                                status_code=303)

    # ---------- Fontes do próprio app (títulos da interface) ----------

    @app.get("/fontes/{nome}")
    def fonte_app(nome: str):
        if nome not in ("Montserrat-ExtraBold.ttf", "Poppins-SemiBold.ttf"):
            raise HTTPException(404)
        from lampworks import fontes

        return FileResponse(Path(fontes.__file__).parent / nome, media_type="font/ttf",
                            headers={"Cache-Control": "max-age=86400"})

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
                            '<body style="background:#080808;color:#f2f2f2;font-family:system-ui;padding:40px"><img src="/static/marca/splash.svg" alt="LampWorks" style="width:360px;display:block;margin-bottom:24px">'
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

    from lampworks.web import rotas52

    rotas52.registrar(app, templates, pagina, _volta, _quando)
    return app

