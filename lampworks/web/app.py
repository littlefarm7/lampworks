"""Interface web local (FastAPI + Jinja2 + HTMX, sem build de front-end)."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from lampworks import __version__, cota, ideias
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
    "moldes": ("Moldes", 3, "Perfil de cada canal e 14 estilos de edição prontos."),
    "producao": ("Produção", 4, "Roteiro, voz, edição, thumbnail e metadados com um clique."),
    "upload": ("Upload — Fila de Publicações", 5, "Envio e agendamento no YouTube por OAuth."),
    "analytics": ("Analytics", 6, "Views, inscritos e receita de cada canal, todo dia."),
    "custos": ("Custos de IA", 6, "Quanto cada vídeo e cada canal gastou em IA."),
    "skills": ("Skills & MCP", 6, "CLI, servidor MCP e integração com o Hermes Agent."),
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


def create_app() -> FastAPI:
    app = FastAPI(title="LampWorks", version=__version__, docs_url="/api/docs")
    app.mount("/static", StaticFiles(directory=AQUI / "static"), name="static")
    templates = Jinja2Templates(directory=AQUI / "templates")
    templates.env.filters["brl"] = _brl
    templates.env.filters["compacto"] = _compacto
    templates.env.globals.update(menu=MENU, versao=__version__)

    obter_engine()  # cria o banco na primeira vez

    def pagina(request: Request, nome: str, ativo: str, **ctx) -> HTMLResponse:
        return templates.TemplateResponse(request, nome, {"ativo": ativo, **ctx})

    @app.get("/", response_class=HTMLResponse)
    def dashboard(request: Request):
        chaves = {c["nome"]: c for c in estado_chaves()}
        passos = [
            ("Colar a chave do Claude", chaves["ANTHROPIC_API_KEY"]["configurada"]),
            ("Colar a chave da YouTube Data API", chaves["YOUTUBE_API_KEY"]["configurada"]),
            ("Caçar a primeira ideia", ideias.ja_cacou()),
        ]
        return pagina(request, "dashboard.html", "dashboard",
                      resumo=resumo_painel(), passos=passos,
                      primeira_vez=not all(feito for _, feito in passos))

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

    @app.get("/ideias", response_class=HTMLResponse)
    def pagina_ideias(request: Request):
        return pagina(request, "ideias.html", "ideias",
                      tem_chave=bool(ler_chave("YOUTUBE_API_KEY")),
                      tem_ia=texto.provedor_disponivel() is not None,
                      uso=cota.uso_hoje(), recentes=ideias.buscas_recentes(),
                      guardadas=ideias.ideias_guardadas(), idiomas=ideias.IDIOMAS)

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
            "guardadas": ideias.ideias_guardadas(), "oob": True})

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

