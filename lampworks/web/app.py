"""Interface web local (FastAPI + Jinja2 + HTMX, sem build de front-end)."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from lampworks import __version__
from lampworks.config import pasta_dados, salvar_chave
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
    "ideias": ("Ideias — Caçador de Oportunidades", 2,
               "Busca vídeos que performam muito acima da média do canal (outliers)."),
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
            ("Caçar a primeira ideia (Fase 2)", False),
        ]
        return pagina(request, "dashboard.html", "dashboard",
                      resumo=resumo_painel(), passos=passos,
                      primeira_vez=not all(feito for _, feito in passos[:2]))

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

