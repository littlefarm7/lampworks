"""Comando de terminal `lampworks` (porta 2 de 3: web, CLI e MCP)."""

from __future__ import annotations

import asyncio
import json
import threading
import time
import webbrowser
from typing import Optional

import typer

from lampworks import __version__
from lampworks.config import PORTA_PADRAO, pasta_dados, salvar_chave
from lampworks.provedores.chaves import POR_NOME, estado_chaves, testar_chave

app = typer.Typer(help="LampWorks: descubra, produza e publique vídeos automaticamente.",
                  no_args_is_help=True, add_completion=False)
chaves_app = typer.Typer(help="Ver, salvar e testar as chaves das IAs.", no_args_is_help=True)
app.add_typer(chaves_app, name="chaves")
ideias_app = typer.Typer(help="Ideias guardadas para produção.", no_args_is_help=True)
app.add_typer(ideias_app, name="ideias")


def _falhar(mensagem: str, como_json: bool, codigo: int = 1) -> None:
    if como_json:
        typer.echo(json.dumps({"erro": mensagem}, ensure_ascii=False))
    else:
        typer.echo(mensagem, err=True)
    raise typer.Exit(codigo)


def _imprimir(dados, como_json: bool, texto: str) -> None:
    typer.echo(json.dumps(dados, ensure_ascii=False, indent=2) if como_json else texto)


@app.command()
def versao(json_: bool = typer.Option(False, "--json", help="Saída em JSON.")):
    """Mostra a versão e a pasta de dados."""
    dados = {"versao": __version__, "pasta_dados": str(pasta_dados())}
    _imprimir(dados, json_, f"LampWorks {__version__}\nDados em: {dados['pasta_dados']}")


@app.command()
def iniciar(
    porta: int = typer.Option(PORTA_PADRAO, help="Porta do servidor local."),
    navegador: bool = typer.Option(False, "--navegador", help="Abrir no navegador, não numa janela própria."),
    sem_abrir: bool = typer.Option(False, "--sem-abrir", help="Só ligar o servidor, sem abrir nada."),
):
    """Abre o LampWorks numa janela própria (ou no navegador)."""
    import uvicorn

    from lampworks.web.app import create_app

    url = f"http://127.0.0.1:{porta}"
    config = uvicorn.Config(create_app(), host="127.0.0.1", port=porta, log_level="warning")
    servidor = uvicorn.Server(config)

    janela = None
    if not (navegador or sem_abrir):
        try:
            import webview  # pywebview (opcional)

            janela = webview
        except ImportError:
            typer.echo("Janela própria indisponível (pywebview não instalado). Abrindo no navegador.")

    typer.echo(f"LampWorks rodando em {url}  (Ctrl+C para fechar)")
    if janela:
        threading.Thread(target=servidor.run, daemon=True).start()
        while not servidor.started:
            time.sleep(0.05)
        janela.create_window("LampWorks", url, width=1360, height=860, background_color="#050b1a")
        janela.start()
        servidor.should_exit = True
        return
    if not sem_abrir:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    servidor.run()


@chaves_app.command("listar")
def chaves_listar(json_: bool = typer.Option(False, "--json", help="Saída em JSON.")):
    """Lista as chaves e se estão configuradas (nunca mostra o valor inteiro)."""
    estado = estado_chaves()
    dados = [{k: c[k] for k in ("nome", "rotulo", "grupo", "configurada", "mascara")} for c in estado]
    linhas = [f"{'✓' if c['configurada'] else '·'} {c['nome']:<27} {c['rotulo']:<26} {c['mascara']}"
              for c in dados]
    _imprimir(dados, json_, "\n".join(linhas))


@chaves_app.command("definir")
def chaves_definir(nome: str = typer.Argument(..., help="Ex.: ANTHROPIC_API_KEY")):
    """Salva uma chave. O valor é digitado escondido, nunca aparece na tela."""
    nome = nome.upper()
    if nome not in POR_NOME:
        typer.echo(f"Chave desconhecida. Use uma destas: {', '.join(POR_NOME)}", err=True)
        raise typer.Exit(2)
    escondido = POR_NOME[nome].tipo != "arquivo"
    valor = typer.prompt(f"Cole o valor de {nome}", hide_input=escondido)
    salvar_chave(nome, valor)
    typer.echo(f"{nome} salva em {pasta_dados() / '.env'}")


@chaves_app.command("testar")
def chaves_testar(
    nome: Optional[str] = typer.Argument(None, help="Testar só esta chave."),
    json_: bool = typer.Option(False, "--json", help="Saída em JSON."),
):
    """Testa as chaves configuradas com chamadas grátis."""
    if nome:
        nomes = [nome.upper()]
    else:
        nomes = [c["nome"] for c in estado_chaves() if c["configurada"]]

    async def rodar():
        return {n: await testar_chave(n) for n in nomes}

    resultados = asyncio.run(rodar()) if nomes else {}
    dados = {n: {"ok": r.ok, "mensagem": r.mensagem} for n, r in resultados.items()}
    texto = "\n".join(f"{'✓' if r.ok else '✕'} {n}: {r.mensagem}" for n, r in resultados.items())
    _imprimir(dados, json_, texto or "Nenhuma chave configurada. Use: lampworks chaves definir NOME")
    if any(not r.ok for r in resultados.values()):
        raise typer.Exit(1)


@app.command()
def cacar(
    nicho: str = typer.Argument(..., help='Ex.: "curiosidades sobre animais"'),
    idioma: str = typer.Option("pt", help="pt, en ou es."),
    formato: str = typer.Option("todos", help="todos, shorts ou longos."),
    forcar: bool = typer.Option(False, "--forcar", help="Ignorar o cache de 24 h."),
    limite: int = typer.Option(20, help="Quantos vídeos mostrar."),
    json_: bool = typer.Option(False, "--json", help="Saída em JSON."),
):
    """Caça vídeos virais (3x ou mais a mediana do canal) num nicho."""
    from lampworks import cota, ideias

    try:
        r = asyncio.run(ideias.cacar(nicho, idioma, formato, forcar=forcar, limite=limite))
    except (ideias.SemChave, ideias.CotaEsgotada, ideias.ErroYouTube, ValueError) as e:
        _falhar(str(e), json_)
    dados = {**r.para_dict(), "cota": cota.uso_hoje()}
    linhas = [f"{len(r.videos)} vídeos com 3x ou mais em {r.canais} canais"
              + (" (do cache)" if r.do_cache else "")]
    for v in r.videos:
        linhas.append(f"{v['multiplicador']:>6}x  {v['id']}  {v['titulo'][:70]}  "
                      f"[{v['canal']}, {v['views']} views, {v['idade_dias']}d]")
    uso = dados["cota"]
    linhas.append(f"Cota hoje: {uso['unidades']}/{uso['limite_unidades']} unidades, "
                  f"{uso['buscas']}/{uso['limite_buscas']} buscas")
    _imprimir(dados, json_, "\n".join(linhas))


@app.command()
def angulos(
    video_id: str = typer.Argument(..., help="ID do vídeo (da saída de 'lampworks cacar')."),
    novos: bool = typer.Option(False, "--novos", help="Gerar mais 5 mesmo se já existirem."),
    json_: bool = typer.Option(False, "--json", help="Saída em JSON."),
):
    """Cria 5 ideias novas inspiradas num vídeo viral (usa a IA de texto; custa centavos)."""
    from lampworks import ideias
    from lampworks.provedores import texto

    lista = ideias.angulos_salvos(video_id)
    if novos or not lista:
        try:
            asyncio.run(ideias.gerar_angulos(video_id))
        except (texto.SemProvedor, texto.ErroIA, ValueError) as e:
            _falhar(str(e), json_)
        lista = ideias.angulos_salvos(video_id)
    dados = [{"id": a.id, "titulo": a.titulo, "gancho": a.gancho, "porque": a.porque} for a in lista]
    texto_saida = "\n".join(f"[{a['id']}] {a['titulo']}\n      Gancho: {a['gancho']}" for a in dados)
    _imprimir(dados, json_, texto_saida)


@ideias_app.command("listar")
def ideias_listar(json_: bool = typer.Option(False, "--json", help="Saída em JSON.")):
    """Lista as ideias guardadas para produção."""
    from lampworks import ideias

    dados = [{"id": i.id, "titulo": i.titulo, "gancho": i.gancho, "nicho": i.nicho,
              "idioma": i.idioma, "status": i.status} for i in ideias.ideias_guardadas()]
    _imprimir(dados, json_, "\n".join(f"[{i['id']}] {i['titulo']} ({i['status']})" for i in dados)
              or "Nenhuma ideia guardada ainda.")


@ideias_app.command("guardar")
def ideias_guardar(
    angulo_id: int = typer.Argument(..., help="ID do ângulo (da saída de 'lampworks angulos')."),
    json_: bool = typer.Option(False, "--json", help="Saída em JSON."),
):
    """Manda um ângulo para produção (fica esperando um Molde)."""
    from lampworks import ideias

    try:
        i = ideias.guardar_ideia(angulo_id)
    except ValueError as e:
        _falhar(str(e), json_)
    _imprimir({"id": i.id, "titulo": i.titulo, "status": i.status}, json_,
              f"Ideia guardada: [{i.id}] {i.titulo}")


@app.command("cota")
def ver_cota(json_: bool = typer.Option(False, "--json", help="Saída em JSON.")):
    """Mostra quanto da cota do YouTube já foi usada hoje."""
    from lampworks import cota

    u = cota.uso_hoje()
    _imprimir(u, json_, f"Cota do YouTube hoje ({u['dia']}): {u['unidades']}/{u['limite_unidades']} "
              f"unidades, {u['buscas']}/{u['limite_buscas']} buscas")


if __name__ == "__main__":
    app()
