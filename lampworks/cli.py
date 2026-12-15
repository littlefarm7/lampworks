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
molde_app = typer.Typer(help="Moldes: o perfil de cada canal.", no_args_is_help=True)
app.add_typer(molde_app, name="molde")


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


@ideias_app.command("molde")
def ideias_molde(
    ideia_id: int = typer.Argument(..., help="ID da ideia (de 'lampworks ideias listar')."),
    molde_id: int = typer.Argument(..., help="ID do Molde (de 'lampworks molde listar')."),
    json_: bool = typer.Option(False, "--json", help="Saída em JSON."),
):
    """Leva uma ideia guardada para um Molde (fica pronta para produzir)."""
    from lampworks import moldes

    try:
        i = moldes.ligar_ideia(ideia_id, molde_id)
    except ValueError as e:
        _falhar(str(e), json_)
    _imprimir({"id": i.id, "molde_id": i.molde_id, "status": i.status}, json_,
              f"Ideia [{i.id}] pronta para produzir no Molde {i.molde_id}.")


# ---------- Moldes (Fase 3) ----------

def _resumo_molde(m) -> dict:
    from lampworks import moldes

    d = moldes.dados_de(m)
    return {"id": m.id, "nome_canal": d.nome_canal, "nicho": d.nicho, "idioma": d.idioma,
            "formato": d.formato, "duracao_alvo_s": d.duracao_alvo_s, "estilo_edicao": d.estilo_edicao,
            "canais_irmaos": [c.idioma for c in d.canais_irmaos]}


@molde_app.command("listar")
def molde_listar(json_: bool = typer.Option(False, "--json", help="Saída em JSON.")):
    """Lista os Moldes."""
    from lampworks import moldes

    dados = [_resumo_molde(m) for m in moldes.listar()]
    _imprimir(dados, json_, "\n".join(
        f"[{d['id']}] {d['nome_canal']} · {d['formato']} {d['duracao_alvo_s']}s · {d['estilo_edicao']}"
        for d in dados) or "Nenhum Molde ainda. Use: lampworks molde criar --nome 'Meu canal'")


@molde_app.command("criar")
def molde_criar(
    nome: Optional[str] = typer.Option(None, "--nome", help="Nome do canal."),
    nicho: str = typer.Option("", help="Nicho do canal."),
    idioma: str = typer.Option("pt", help="pt, en ou es."),
    formato: str = typer.Option("short", help="short ou longo."),
    duracao: Optional[int] = typer.Option(None, help="Duração alvo em segundos."),
    estilo: str = typer.Option("dinamico", help="Slug do estilo (veja 'lampworks estilos')."),
    arquivo: Optional[str] = typer.Option(None, "--arquivo", help="Criar a partir de um JSON exportado."),
    json_: bool = typer.Option(False, "--json", help="Saída em JSON."),
):
    """Cria um Molde (pelos campos principais ou por um arquivo JSON)."""
    from pathlib import Path

    from pydantic import ValidationError

    from lampworks import moldes

    try:
        if arquivo:
            dados = moldes.MoldeDados.model_validate_json(Path(arquivo).expanduser().read_text(encoding="utf-8"))
        else:
            if not nome:
                _falhar("Informe --nome ou --arquivo.", json_, 2)
            extra = {"nicho": nicho, "formato": formato, "estilo_edicao": estilo}
            if duracao:
                extra["duracao_alvo_s"] = duracao
            elif formato == "longo":
                extra["duracao_alvo_s"] = 480
            dados = moldes.padrao(nome, idioma, **extra)
    except ValidationError as e:
        _falhar("; ".join(moldes.erros_legiveis(e)), json_)
    except OSError as e:
        _falhar(f"Não deu para ler o arquivo: {e}", json_)
    m = moldes.criar(dados)
    _imprimir(_resumo_molde(m), json_, f"Molde criado: [{m.id}] {m.nome}")


@molde_app.command("ver")
def molde_ver(molde_id: int = typer.Argument(...)):
    """Mostra o Molde completo em JSON."""
    from lampworks import moldes

    try:
        typer.echo(json.dumps(moldes.exportar(molde_id), ensure_ascii=False, indent=2))
    except ValueError as e:
        _falhar(str(e), False)


@molde_app.command("aprender")
def molde_aprender(
    video: str = typer.Argument(..., help="Caminho do vídeo de referência."),
    salvar: bool = typer.Option(False, "--salvar", help="Salvar o Molde sugerido (com o estilo aprendido)."),
    json_: bool = typer.Option(False, "--json", help="Saída em JSON."),
):
    """Analisa um vídeo de referência e sugere um Molde (e um estilo novo)."""
    from pathlib import Path

    from lampworks import moldes, referencia

    caminho = Path(video).expanduser()
    if not caminho.is_file():
        _falhar("Vídeo não encontrado.", json_)
    try:
        aid = referencia.iniciar(caminho, em_segundo_plano=False)
    except ValueError as e:
        _falhar(str(e), json_)
    a = referencia.obter(aid)
    if a.status != "pronta":
        _falhar(a.erro, json_)
    res = referencia.resultado(aid)
    saida = {"analise_id": aid, **res}
    if salvar:
        m = referencia.salvar_molde(aid, moldes.MoldeDados.model_validate(res["molde"]), True)
        saida["molde_id"] = m.id
    met = res["metricas"]
    texto_saida = (
        f"{met['cenas']} cenas, média de {met['duracao_media_cena_s']} s, {met['cortes_por_minuto']} cortes/min\n"
        f"Formato: {met['formato']} · estilo mais parecido: {res['molde']['estilo_edicao']}\n"
        + "".join(f"Aviso: {x}\n" for x in res["avisos"])
        + (f"Molde salvo: [{saida['molde_id']}]" if salvar else "Use --salvar para guardar o Molde."))
    _imprimir(saida, json_, texto_saida)


@app.command("estilos")
def listar_estilos(json_: bool = typer.Option(False, "--json", help="Saída em JSON.")):
    """Lista os 14 estilos de edição e os aprendidos."""
    from lampworks import estilos

    lista = estilos.listar()
    dados = [{"slug": e.slug, "nome": e.nome, "descricao": e.descricao, "visual": e.visual,
              "personalizado": e.personalizado} for e in lista]
    _imprimir(dados, json_, "\n".join(f"{e['slug']:<18} {e['nome']}" + (" (aprendido)" if e["personalizado"] else "")
                                      for e in dados))


@app.command("cota")
def ver_cota(json_: bool = typer.Option(False, "--json", help="Saída em JSON.")):
    """Mostra quanto da cota do YouTube já foi usada hoje."""
    from lampworks import cota

    u = cota.uso_hoje()
    _imprimir(u, json_, f"Cota do YouTube hoje ({u['dia']}): {u['unidades']}/{u['limite_unidades']} "
              f"unidades, {u['buscas']}/{u['limite_buscas']} buscas")


if __name__ == "__main__":
    app()
