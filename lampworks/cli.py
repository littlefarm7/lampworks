"""Comando de terminal `lampworks` (porta 2 de 3: web, CLI e MCP)."""

from __future__ import annotations

import asyncio
import json
import threading
import time
import webbrowser
from pathlib import Path
from typing import Optional

import typer

from lampworks import __version__
from lampworks.config import PORTA_PADRAO, pasta_dados, salvar_chave
from lampworks.provedores.chaves import POR_NOME, estado_chaves, testar_chave

app = typer.Typer(help="LampWorks: descubra, produza e publique vídeos automaticamente.",
                  no_args_is_help=True, add_completion=False)
chaves_app = typer.Typer(help="Ver, salvar e testar as chaves opcionais (bancos de imagem, YouTube).", no_args_is_help=True)
app.add_typer(chaves_app, name="chaves")
ideias_app = typer.Typer(help="Ideias guardadas para produção.", no_args_is_help=True)
app.add_typer(ideias_app, name="ideias")
molde_app = typer.Typer(help="Moldes: o perfil de cada canal.", no_args_is_help=True)
app.add_typer(molde_app, name="molde")
fila_app = typer.Typer(help="Fila de produção (vídeos em massa).", no_args_is_help=True)
app.add_typer(fila_app, name="fila")
canais_app = typer.Typer(help="Canais do YouTube conectados por login do Google.", no_args_is_help=True)
app.add_typer(canais_app, name="canais")
upload_app = typer.Typer(help="Fila de publicações no YouTube.", no_args_is_help=True)
app.add_typer(upload_app, name="upload")
hermes_app = typer.Typer(help="Integração com o Hermes Agent.", no_args_is_help=True)
app.add_typer(hermes_app, name="hermes")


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

    from lampworks import trabalhos

    # produz, envia, agenda e atualiza o painel em segundo plano (se nenhum outro processo já faz isso)
    trabalhos.iniciar_tudo()
    url = f"http://127.0.0.1:{porta}"
    aplicativo = create_app()
    config = uvicorn.Config(aplicativo, host="127.0.0.1", port=porta, log_level="warning")
    servidor = uvicorn.Server(config)
    aplicativo.state.ao_sair = lambda: setattr(servidor, "should_exit", True)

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
def chaves_definir(nome: str = typer.Argument(..., help="Ex.: PEXELS_API_KEY")):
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
    arquivo: Optional[str] = typer.Option(None, "--arquivo", help="JSON com os ângulos escritos pelo agente."),
    instrucoes: bool = typer.Option(False, "--instrucoes", help="Mostra os dados e o formato para o agente escrever."),
    json_: bool = typer.Option(False, "--json", help="Saída em JSON."),
):
    """Ângulos novos para um vídeo viral. Quem escreve é o agente; aqui você vê, salva ou pega as instruções."""
    from pathlib import Path

    from lampworks import ideias

    if instrucoes:
        try:
            _imprimir(ideias.instrucoes_angulos(video_id), True, "")
        except ValueError as e:
            _falhar(str(e), json_)
        return
    if arquivo:
        try:
            bruto = json.loads(Path(arquivo).expanduser().read_text(encoding="utf-8"))
            ideias.salvar_angulos(video_id, bruto["angulos"] if isinstance(bruto, dict) else bruto)
        except Exception as e:
            _falhar(f"Ângulos inválidos: {e}", json_)
    lista = ideias.angulos_salvos(video_id)
    if not lista and not json_:
        typer.echo("Nenhum ângulo ainda. Peça ao Hermes, ou veja o formato com: lampworks angulos ID --instrucoes")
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


@molde_app.command("atualizar")
def molde_atualizar(
    molde_id: int = typer.Argument(...),
    campos: str = typer.Option(..., "--campos", help='JSON só com o que muda, ex.: \'{"nicho": "espaço"}\''),
    json_: bool = typer.Option(False, "--json", help="Saída em JSON."),
):
    """Muda campos de um Molde (o resto fica igual)."""
    from pydantic import ValidationError

    from lampworks import moldes

    try:
        m = moldes.atualizar_campos(molde_id, json.loads(campos))
    except ValidationError as e:
        _falhar("; ".join(moldes.erros_legiveis(e)), json_)
    except (ValueError, json.JSONDecodeError) as e:
        _falhar(str(e), json_)
    _imprimir(_resumo_molde(m), json_, f"Molde [{m.id}] atualizado.")


@app.command("instrucoes")
def instrucoes_roteiro(
    molde: int = typer.Option(..., "--molde", help="ID do Molde."),
    tema: str = typer.Option("", "--tema", help="Tema do vídeo."),
    ideia: Optional[int] = typer.Option(None, "--ideia", help="ID de uma ideia guardada (usa tema e gancho dela)."),
):
    """Regras do Molde e formato JSON para o agente escrever o roteiro e os metadados."""
    from lampworks import moldes
    from lampworks.db import Ideia, sessao
    from lampworks.producao import roteiro

    m = moldes.obter(molde)
    if m is None:
        _falhar("Molde não encontrado.", True)
    gancho = ""
    if ideia is not None:
        with sessao() as s:
            obj = s.get(Ideia, ideia)
        if obj is None:
            _falhar("Ideia não encontrada.", True)
        tema, gancho = tema or obj.titulo, obj.gancho
    if not tema:
        _falhar("Informe --tema ou --ideia.", True, 2)
    _imprimir(roteiro.instrucoes(moldes.dados_de(m), tema, gancho), True, "")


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


# ---------- Produção (Fase 4) ----------

def _resumo_producao(p) -> dict:
    return {"id": p.id, "titulo": p.titulo, "tema": p.tema, "molde_id": p.molde_id, "idioma": p.idioma,
            "status": p.status, "etapa": p.etapa, "erro": p.erro, "custo_brl": round(p.custo_brl, 4),
            "duracao_s": p.duracao_s, "demo": p.demo, "pasta": p.pasta}


@app.command()
def produzir(
    ideia: Optional[list[int]] = typer.Option(None, "--ideia", help="ID de ideia pronta (pode repetir)."),
    molde: Optional[int] = typer.Option(None, "--molde", help="Molde para os temas."),
    demo: bool = typer.Option(False, "--demo", help="Vídeo de demonstração, sem gastar nada."),
    roteiro_arq: Optional[str] = typer.Option(None, "--roteiro", help="Arquivo JSON com o roteiro escrito pelo agente."),
    metadados_arq: Optional[str] = typer.Option(None, "--metadados", help="Arquivo JSON com títulos, descrição e tags (opcional)."),
    agora_: bool = typer.Option(False, "--agora", help="Produzir já, neste terminal, e esperar terminar."),
    qualidade: str = typer.Option("final", help="final (1080p), rapida (540p) ou teste."),
    json_: bool = typer.Option(False, "--json", help="Saída em JSON."),
):
    """Põe um vídeo na fila: com o roteiro do agente (--roteiro) ou de demonstração (--demo). Não usa IA paga."""
    from lampworks import producao
    from lampworks.db import Ideia, sessao
    from lampworks.producao import fila

    criados = []
    if roteiro_arq:
        from pathlib import Path

        from pydantic import ValidationError

        from lampworks.producao import roteiro as mod_roteiro

        if molde is None and not ideia:
            _falhar("Informe --molde (ou --ideia).", json_, 2)
        try:
            rot = mod_roteiro.Roteiro.model_validate_json(Path(roteiro_arq).expanduser().read_text(encoding="utf-8"))
            meta = (mod_roteiro.Metadados.model_validate_json(Path(metadados_arq).expanduser().read_text(encoding="utf-8"))
                    if metadados_arq else None)
            ideia_id = ideia[0] if ideia else None
            alvo = molde
            if alvo is None:
                with sessao() as s:
                    obj = s.get(Ideia, ideia_id)
                alvo = obj.molde_id if obj else None
            criados.append(producao.criar(alvo, ideia_id=ideia_id, roteiro_pronto=rot, metadados_prontos=meta))
        except (ValidationError, OSError, ValueError) as e:
            _falhar(f"Roteiro inválido: {e}", json_)
        demo = False
    if demo:
        if molde is None:
            _falhar("Informe --molde.", json_, 2)
        try:
            criados.append(producao.criar(molde, demo=True))
        except ValueError as e:
            _falhar(str(e), json_)
    if not criados:
        _falhar("Nada para produzir. Use --roteiro (escrito pelo agente) ou --demo. "
                "Veja as regras do roteiro com: lampworks instrucoes --molde ID --tema \"...\"", json_, 2)
    if agora_:
        ids = [p.id for p in criados]
        for pid in ids:
            producao.executar(pid, qualidade)
        criados = [producao.obter(pid) for pid in ids]
    dados = [_resumo_producao(p) for p in criados]
    linhas = [f"[{d['id']}] {d['titulo'] or d['tema']}: {d['status']}" + (f" ({d['erro']})" if d["erro"] else "")
              for d in dados]
    if not agora_:
        linhas.append("Os vídeos vão ser produzidos com o app aberto ou com: lampworks fila rodar")
    _imprimir(dados, json_, "\n".join(linhas))
    if agora_ and any(d["status"] == "erro" for d in dados):
        raise typer.Exit(1)


@fila_app.command("listar")
def fila_listar(json_: bool = typer.Option(False, "--json", help="Saída em JSON.")):
    """Mostra a fila de produção."""
    from lampworks import producao
    from lampworks.producao import fila

    dados = {"resumo": fila.resumo(), "videos": [_resumo_producao(p) for p in producao.listar()]}
    linhas = [f"[{v['id']}] {v['status']:<10} {v['titulo'] or v['tema']}" for v in dados["videos"]]
    _imprimir(dados, json_, "\n".join(linhas) or "Fila vazia.")


@fila_app.command("rodar")
def fila_rodar(
    qualidade: str = typer.Option("final", help="final (1080p), rapida (540p) ou teste."),
    json_: bool = typer.Option(False, "--json", help="Saída em JSON."),
):
    """Produz todos os vídeos da fila, um por vez, e sai quando a fila esvaziar."""
    from lampworks import producao
    from lampworks.producao import fila

    fila.recuperar_travados()
    feitos = fila.rodar_ate_esvaziar(qualidade)
    dados = [_resumo_producao(producao.obter(i)) for i in feitos]
    _imprimir(dados, json_, "\n".join(f"[{d['id']}] {d['status']}: {d['titulo']}" for d in dados)
              or "Fila vazia.")


@fila_app.command("cancelar")
def fila_cancelar(video_id: int = typer.Argument(...)):
    """Tira um vídeo da fila."""
    from lampworks.producao import fila

    if not fila.cancelar(video_id):
        _falhar("Só dá para cancelar vídeo na fila ou com erro.", False)
    typer.echo(f"Vídeo {video_id} cancelado.")


@app.command()
def video(video_id: int = typer.Argument(...), json_: bool = typer.Option(False, "--json")):
    """Mostra um vídeo produzido: arquivos, metadados e checagem."""
    from pathlib import Path

    from lampworks import producao

    p = producao.obter(video_id)
    if p is None:
        _falhar("Vídeo não encontrado.", json_)
    arq = producao.arquivos(p)
    dados = {**_resumo_producao(p), "arquivo_video": str(Path(p.pasta) / "video.mp4") if arq["video"] else None,
             "thumbs": [str(Path(p.pasta) / t) for t in arq["thumbs"]], "metadados": arq["metadados"],
             "checagem": arq["checagem"]}
    _imprimir(dados, json_, f"[{p.id}] {p.titulo} — {p.status}\nVídeo: {dados['arquivo_video']}")


@app.command("planejar")
def planejar(molde: int = typer.Option(..., "--molde"), roteiro_arq: str = typer.Option(..., "--roteiro"),
             json_: bool = typer.Option(False, "--json")):
    """Valida o roteiro com arte e mostra o plano de cada cena, sem produzir nada."""
    from pathlib import Path

    from lampworks import moldes
    from lampworks.config import ler_chave
    from lampworks.producao import diretor
    from lampworks.producao import roteiro as mod_roteiro

    m = moldes.obter(molde)
    if m is None:
        _falhar("Molde não encontrado.", json_)
    try:
        rot = mod_roteiro.Roteiro.model_validate_json(Path(roteiro_arq).expanduser().read_text(encoding="utf-8"))
    except Exception as e:
        _falhar(f"Roteiro inválido: {e}", json_)
    plano = diretor.planejar(moldes.dados_de(m), rot, bool(ler_chave("PEXELS_API_KEY") or ler_chave("PIXABAY_API_KEY")))
    linhas = [f"Cena {c['cena']}: {c['tecnica']} ({c['origem']}), câmera {c['camera']}" for c in plano["cenas"]]
    linhas += [f"! {x}" for x in plano["problemas"] + plano["avisos"]]
    _imprimir(plano, json_, "\n".join(linhas))
    if not plano["valido"]:
        raise typer.Exit(1)


@app.command("relatorio")
def ver_relatorio(video_id: int = typer.Argument(...), json_: bool = typer.Option(False, "--json")):
    """Production Inspector: etapas, ferramentas, tempos, erros e cada cena."""
    from lampworks import producao

    try:
        r = producao.inspecionar(video_id)
    except ValueError as e:
        _falhar(str(e), json_)
    linhas = [f"[{video_id}] {r['estado']} — {r['etapa'] or r['status']}"]
    linhas += [f"  {e['etapa']}: {e['status']} ({e['segundos']} s) {e['ferramenta']} {e['detalhe']}" for e in r["etapas"]]
    linhas += [f"  Cena {c['cena']}: {c.get('tecnica', '?')} / {c.get('visual_fonte', '?')} / "
               f"{(c.get('qc') or {}).get('ok', '?')}" for c in r["cenas"]]
    _imprimir(r, json_, "\n".join(linhas))


@app.command("corrigir-cena")
def corrigir_cena(video_id: int = typer.Argument(...), cena: int = typer.Argument(..., help="Começa em 1."),
                  arquivo: str = typer.Option(..., "--arquivo", help="JSON com os campos novos da cena."),
                  json_: bool = typer.Option(False, "--json")):
    """Troca uma cena e refaz só o que depende dela."""
    from pathlib import Path

    from lampworks import producao

    try:
        campos = json.loads(Path(arquivo).expanduser().read_text(encoding="utf-8"))
        p = producao.corrigir_cena(video_id, cena, campos)
    except Exception as e:
        _falhar(f"Não deu para corrigir: {e}", json_)
    _imprimir(_resumo_producao(p), json_, f"Cena {cena} trocada. O vídeo voltou para a fila.")


@app.command("motores")
def motores(json_: bool = typer.Option(False, "--json", help="Saída em JSON.")):
    """Mostra os motores de produção disponíveis (6.0): estado, versão, CLI/MCP e o que falta."""
    from lampworks import motores as mod_motores
    from lampworks.producao import audio, motor3d

    r = mod_motores.resumo()
    dados = {"motor_2d_svg": True, "motor_3d_blender": motor3d.disponivel(),
             "efeitos_sonoros": list(audio.EFEITOS), "climas_trilha": list(audio.CLIMAS),
             "motores": r["motores"], "prontos": r["prontos"], "faltando": r["faltando"]}
    linhas = []
    for m in r["motores"]:
        if m["instalado"]:
            linhas.append(f"[ok] {m['motor']}: {m.get('versao') or m.get('titulo')}"
                          + (" · MCP" if m.get("mcp") else ""))
        else:
            linhas.append(f"[--] {m['motor']}: {m.get('motivo') or 'não instalado'}")
    _imprimir(dados, json_, "\n".join(linhas))


@app.command("instalar-motor")
def instalar_motor_cmd(
    motor: str = typer.Argument(..., help="filmcraft, effectcraft ou anicraft."),
    sim: bool = typer.Option(False, "--sim", help="Confirma o download (versão fixa, conferida por SHA-256)."),
    json_: bool = typer.Option(False, "--json", help="Saída em JSON."),
):
    """Baixa e instala um motor externo na pasta do LampWorks (versão fixa + SHA-256)."""
    from lampworks import motores as mod_motores

    try:
        pedido = mod_motores.instalar_motor_externo(motor, confirmar=False)
        if not sim:
            if not json_ and typer.confirm(
                    f"Instalar {pedido['titulo']} {pedido['versao']} ({pedido['tamanho_mb']} MB) da release "
                    "oficial? O pacote é conferido por SHA-256."):
                sim = True
            else:
                _imprimir(pedido, json_, f"Instalar {pedido['titulo']} {pedido['versao']} baixa "
                                         f"{pedido['tamanho_mb']} MB. Use --sim para confirmar.")
                return
        r = mod_motores.instalar_motor_externo(motor, confirmar=True)
    except Exception as e:
        _falhar(str(e), json_)
    _imprimir(r, json_, f"{r['titulo']} {r['versao']} instalado: {r['binario']}")


@app.command("painel")
def ver_painel(
    mes: Optional[str] = typer.Option(None, "--mes", help="AAAA-MM (padrão: mês atual)."),
    atualizar: bool = typer.Option(False, "--atualizar", help="Puxar os números do YouTube antes."),
    json_: bool = typer.Option(False, "--json", help="Saída em JSON."),
):
    """Receita do mês (AdSense, vendas, parcerias), lucro e números por canal."""
    from lampworks import painel as mod

    avisos = mod.atualizar_todos() if atualizar else []
    r = mod.resumo(mes)
    for c in r["canais"]:
        c["atualizado"] = c["atualizado"].isoformat() if c["atualizado"] else None
    r["atualizacao"] = avisos
    linhas = [f"{r['mes']}: receita R$ {r['receita_brl']:.2f} · lucro R$ {r['lucro_brl']:.2f} · "
              f"views 30d {r['views_30']}"]
    for c in r["canais"]:
        linhas.append(f"  {c['nome']}: {c['inscritos']} inscritos, {c['views_30']} views/30d, "
                      f"receita R$ {c['receita_brl']:.2f}, lucro R$ {c['lucro_brl']:.2f}")
    linhas += [f"  ! {a['canal']}: {a.get('erro') or a.get('aviso')}" for a in avisos if a.get("erro") or a.get("aviso")]
    _imprimir(r, json_, "\n".join(linhas))


@app.command("receita")
def lancar_receita(
    canal: int = typer.Argument(..., help="ID do canal."),
    tipo: str = typer.Argument(..., help="venda ou parceria"),
    valor: float = typer.Argument(..., help="Valor em reais, ex.: 150.00"),
    descricao: str = typer.Option("", help="Descrição."),
    dia: Optional[str] = typer.Option(None, help="AAAA-MM-DD (padrão: hoje)."),
):
    """Lança uma venda de produto ou parceria no Painel."""
    from datetime import date

    from lampworks import painel as mod

    try:
        r = mod.registrar_receita(canal, tipo, valor, descricao, date.fromisoformat(dia) if dia else None)
    except (mod.ErroPainel, ValueError) as e:
        _falhar(str(e), False)
    typer.echo(f"Lançado: {r.tipo} de R$ {r.valor_brl:.2f} em {r.dia.isoformat()}.")


@app.command()
def mcp():
    """Liga o servidor MCP (stdio) para Claude Code, Codex, OpenCode, Antigravity e Hermes."""
    from lampworks import mcp_servidor

    mcp_servidor.rodar()


@hermes_app.command("instalar")
def hermes_instalar(
    perfil: Optional[str] = typer.Option(None, "--perfil", help="Perfil do Hermes (um por canal, opcional)."),
    sem_skills: bool = typer.Option(False, "--sem-skills", help="Só registra o servidor MCP."),
    json_: bool = typer.Option(False, "--json", help="Saída em JSON."),
):
    """Registra o servidor MCP no Hermes e copia as skills do LampWorks."""
    from lampworks import hermes

    try:
        r = hermes.instalar(perfil, copiar_skills=not sem_skills)
    except hermes.ErroHermes as e:
        _falhar(str(e), json_)
    _imprimir(r, json_, f"Hermes configurado em {r['config']}\nServidor MCP 'lampworks': {r['comando']} mcp\n"
              f"Skills copiadas: {', '.join(r['skills']) or 'nenhuma'}\n"
              "Abra uma nova conversa no Hermes (ou use /reload mcp) para ver as ferramentas.")


# ---------- Upload (Fase 5) ----------

def _resumo_canal(c) -> dict:
    return {"id": c.id, "nome": c.nome, "youtube_id": c.youtube_id, "idioma": c.idioma, "molde_id": c.molde_id,
            "inscritos": c.inscritos, "ativo": c.ativo, "monetizado": c.monetizado}


def _resumo_pub(pub) -> dict:
    from lampworks.db import como_utc

    return {"id": pub.id, "video_id": pub.producao_id, "canal_id": pub.canal_id, "titulo": pub.titulo,
            "agendado_para": como_utc(pub.agendado_para).isoformat() if pub.agendado_para else None,
            "status": pub.status, "youtube_id": pub.youtube_id, "erro": pub.erro, "aviso": pub.aviso}


@canais_app.command("listar")
def canais_listar(json_: bool = typer.Option(False, "--json", help="Saída em JSON.")):
    """Lista os canais conectados."""
    from lampworks import google_oauth

    dados = [_resumo_canal(c) for c in google_oauth.canais()]
    _imprimir(dados, json_, "\n".join(f"[{d['id']}] {d['nome']} ({d['idioma']}) Molde {d['molde_id'] or '-'}"
                                      + ("" if d["ativo"] else " · desconectado") for d in dados)
              or "Nenhum canal. Use: lampworks canais conectar")


@canais_app.command("conectar")
def canais_conectar(
    monetizado: bool = typer.Option(False, "--monetizado", help="Permitir ler a receita (canal monetizado)."),
    json_: bool = typer.Option(False, "--json", help="Saída em JSON."),
):
    """Abre o navegador para o login do Google e conecta o canal."""
    from lampworks import cota, google_oauth

    typer.echo("Abrindo o navegador para o login do Google...", err=True)
    try:
        c = google_oauth.conectar(monetizado)
    except (google_oauth.ErroLogin, cota.CotaEsgotada) as e:
        _falhar(str(e), json_)
    _imprimir(_resumo_canal(c), json_, f"Canal conectado: [{c.id}] {c.nome}")


@canais_app.command("molde")
def canais_molde(canal_id: int, molde_id: int, idioma: Optional[str] = typer.Option(None, help="pt, en ou es.")):
    """Liga um canal a um Molde (e define o idioma do canal)."""
    from lampworks import google_oauth

    try:
        c = google_oauth.ligar_molde(canal_id, molde_id, idioma)
    except ValueError as e:
        _falhar(str(e), False)
    typer.echo(f"Canal {c.nome} ligado ao Molde {molde_id} ({c.idioma}).")


def _data(texto_: Optional[str], molde_id: Optional[int]):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from lampworks import moldes

    if not texto_:
        return None
    fuso = moldes.dados_de(moldes.obter(molde_id)).postagem.fuso if molde_id and moldes.obter(molde_id) else "America/Sao_Paulo"
    try:
        return datetime.fromisoformat(texto_).replace(tzinfo=ZoneInfo(fuso))
    except ValueError:
        _falhar("Data inválida. Use AAAA-MM-DD HH:MM, por exemplo 2026-12-20 18:00.", False, 2)


@app.command()
def postar(
    video_id: int = typer.Argument(..., help="ID do vídeo pronto (de 'lampworks fila listar')."),
    canal: Optional[int] = typer.Option(None, "--canal", help="ID do canal (padrão: o canal do Molde)."),
    quando: Optional[str] = typer.Option(None, "--quando", help="AAAA-MM-DD HH:MM no fuso do Molde. Padrão: próximo horário."),
    enviar_ja: bool = typer.Option(False, "--enviar-ja", help="Enviar agora (sem esperar o app aberto)."),
    json_: bool = typer.Option(False, "--json", help="Saída em JSON."),
):
    """Agenda um vídeo no YouTube: sobe privado e publica no horário (ação pública: pergunte antes)."""
    from lampworks import producao, upload

    p = producao.obter(video_id)
    if p is None:
        _falhar("Vídeo não encontrado.", json_)
    try:
        pub = upload.agendar(video_id, canal, _data(quando, p.molde_id))
    except upload.ErroUpload as e:
        _falhar(str(e), json_)
    if enviar_ja:
        pub = upload.enviar(pub.id)
    d = _resumo_pub(pub)
    _imprimir(d, json_, f"[{d['id']}] {d['titulo']}: {d['status']} para {d['agendado_para']}"
              + (f"\nErro: {d['erro']}" if d["erro"] else "") + (f"\nAviso: {d['aviso']}" if d["aviso"] else ""))
    if d["status"] == "erro":
        raise typer.Exit(1)


@upload_app.command("listar")
def upload_listar(json_: bool = typer.Option(False, "--json", help="Saída em JSON.")):
    """Mostra a fila de publicações."""
    from lampworks import upload

    dados = {"resumo": upload.resumo(), "publicacoes": [_resumo_pub(p) for p in upload.listar()]}
    _imprimir(dados, json_, "\n".join(f"[{p['id']}] {p['status']:<10} {p['agendado_para']}  {p['titulo']}"
                                      for p in dados["publicacoes"]) or "Fila vazia.")


@upload_app.command("rodar")
def upload_rodar(json_: bool = typer.Option(False, "--json", help="Saída em JSON.")):
    """Envia o que está na fila e confere o que já foi publicado."""
    from lampworks import upload

    feitos = upload.enviar_fila()
    publicados = upload.sincronizar()
    dados = {"enviados": [_resumo_pub(upload.obter(i)) for i in feitos], "marcados_publicados": publicados}
    _imprimir(dados, json_, "\n".join(f"[{p['id']}] {p['status']}: {p['titulo']}" for p in dados["enviados"])
              + f"\n{publicados} marcado(s) como publicado(s).")


@upload_app.command("reagendar")
def upload_reagendar(publicacao_id: int, quando: str = typer.Argument(..., help="AAAA-MM-DD HH:MM")):
    """Muda a data de publicação."""
    from lampworks import google_oauth, producao, upload

    pub = upload.obter(publicacao_id)
    if pub is None:
        _falhar("Publicação não encontrada.", False)
    try:
        upload.reagendar(publicacao_id, _data(quando, producao.obter(pub.producao_id).molde_id))
    except (upload.ErroUpload, google_oauth.ErroLogin) as e:
        _falhar(str(e), False)
    typer.echo("Reagendado.")


@upload_app.command("cancelar")
def upload_cancelar(publicacao_id: int):
    """Cancela a publicação (se já foi enviada, o vídeo fica privado no YouTube)."""
    from lampworks import google_oauth, upload

    if upload.obter(publicacao_id) is None:
        _falhar("Publicação não encontrada.", False)
    try:
        upload.cancelar(publicacao_id)
    except (upload.ErroUpload, google_oauth.ErroLogin) as e:
        _falhar(str(e), False)
    typer.echo("Cancelado.")


@app.command("cota")
def ver_cota(json_: bool = typer.Option(False, "--json", help="Saída em JSON.")):
    """Mostra quanto da cota do YouTube já foi usada hoje."""
    from lampworks import cota

    u = cota.uso_hoje()
    _imprimir(u, json_, f"Cota do YouTube hoje ({u['dia']}): {u['unidades']}/{u['limite_unidades']} "
              f"unidades, {u['buscas']}/{u['limite_buscas']} buscas")



# ---------- 4.0: capacidades, estudos e conhecimento ----------

capacidade_app = typer.Typer(help="Capacidades: o que o LampWorks sabe fazer (nativas e aprendidas).",
                             no_args_is_help=True)
app.add_typer(capacidade_app, name="capacidade")
estudo_app = typer.Typer(help="Estudos de referência: decomposição de imagem e áudio.", no_args_is_help=True)
app.add_typer(estudo_app, name="estudo")


@app.command("capacidade-rodar", hidden=True)
def capacidade_rodar(cfg: str = typer.Argument(...)):
    """Uso interno: processo isolado de um plugin aprovado."""
    from lampworks import capacidades

    capacidades._servir(cfg)


@capacidade_app.command("listar")
def capacidade_listar(json_: bool = typer.Option(False, "--json")):
    """Lista as capacidades com status (validada, experimental...)."""
    from lampworks import capacidades

    itens = [capacidades.para_dict(c) for c in capacidades.listar()]
    _imprimir(itens, json_, "\n".join(f"{c['slug']:22} {c['tipo']:7} {c['status']:12} {c['titulo']}" for c in itens))


@capacidade_app.command("ver")
def capacidade_ver(slug: str = typer.Argument(...)):
    """Mostra a capacidade e o código do plugin (para revisar antes de aprovar)."""
    from lampworks import capacidades

    c = capacidades.obter(slug)
    if c is None:
        _falhar("Capacidade não encontrada.", False)
    d = capacidades.para_dict(c, codigo=True)
    typer.echo(json.dumps({k: v for k, v in d.items() if k != "codigo"}, ensure_ascii=False, indent=2))
    if d.get("codigo"):
        typer.echo("\n----- capacidade.py -----\n" + d["codigo"])


@capacidade_app.command("aprovar")
def capacidade_aprovar(slug: str = typer.Argument(...),
                       sim: bool = typer.Option(False, "--sim", help="Confirma sem perguntar.")):
    """Você aprova o código de um plugin para ele poder rodar (revise com 'capacidade ver' antes)."""
    from lampworks import capacidades

    if not sim and not typer.confirm(f"Aprovar o código atual de '{slug}' para rodar neste computador?"):
        raise typer.Exit(1)
    try:
        typer.echo(json.dumps(capacidades.aprovar(slug), ensure_ascii=False))
    except ValueError as e:
        _falhar(str(e), False)


@capacidade_app.command("testar")
def capacidade_testar(slug: str = typer.Argument(...), json_: bool = typer.Option(False, "--json")):
    """Renderiza uma demo real da capacidade e mede se anima."""
    from lampworks import capacidades

    try:
        r = capacidades.testar(slug)
    except (ValueError, PermissionError) as e:
        _falhar(str(e), json_)
    _imprimir(r, json_, f"ok={r['ok']} demo={r.get('demo')} erro={r.get('erro')}")


@estudo_app.command("novo")
def estudo_novo(caminho: str = typer.Argument(...), titulo: str = typer.Option(""), origem: str = typer.Option(""),
                nicho: str = typer.Option(""), json_: bool = typer.Option(False, "--json")):
    """Estuda um vídeo de referência (decomposição, áudio, fala). Pode levar alguns minutos."""
    from lampworks import estudos

    try:
        eid = estudos.iniciar(Path(caminho), titulo, origem, nicho, em_segundo_plano=False)
    except ValueError as e:
        _falhar(str(e), json_)
    d = estudos.detalhes(eid)
    _imprimir(d, json_, f"Estudo {eid}: {d['status']} {d.get('erro') or ''}")


@estudo_app.command("ver")
def estudo_ver(estudo_id: int = typer.Argument(...), json_: bool = typer.Option(True, "--json/--texto")):
    """Mostra o estudo: resumo visual, áudio, timeline medida, quadros escolhidos e progresso."""
    from lampworks import estudos

    try:
        _imprimir(estudos.detalhes(estudo_id), json_, "")
    except ValueError as e:
        _falhar(str(e), json_)


hf_app = typer.Typer(help="HyperFrames local (HTML → MP4), sem conta da HeyGen.", no_args_is_help=True)
app.add_typer(hf_app, name="hyperframes")


@hf_app.command("status")
def hf_status(json_: bool = typer.Option(False, "--json")):
    """Mostra se Node.js, HyperFrames, Chrome e FFmpeg estão prontos (nada de login)."""
    from lampworks import hyperframes

    st = hyperframes.status()
    _imprimir(st, json_, "Pronto" if st["pronto"] else "Falta: " + "; ".join(st["faltando"]))


@hf_app.command("instalar")
def hf_instalar(sim: bool = typer.Option(False, "--sim", help="Confirma sem perguntar.")):
    """Instala HyperFrames e GSAP (versões fixas, do npm) numa pasta do LampWorks."""
    from lampworks import hyperframes

    if not sim and not typer.confirm("Baixar HyperFrames e GSAP do npm para a pasta do LampWorks?"):
        raise typer.Exit(1)
    try:
        st = hyperframes.instalar()
    except hyperframes.ErroHyperFrames as e:
        _falhar(str(e), False)
    typer.echo("Pronto" if st["pronto"] else "Falta: " + "; ".join(st["faltando"]))


@hf_app.command("renderizar")
def hf_renderizar(projeto: str = typer.Argument(...), qualidade: str = typer.Option("standard"),
                  fps: int = typer.Option(30), json_: bool = typer.Option(False, "--json")):
    """Renderiza um projeto HyperFrames do LampWorks em MP4, localmente."""
    from lampworks import hyperframes

    try:
        r = hyperframes.renderizar(projeto, qualidade, fps)
    except hyperframes.ErroHyperFrames as e:
        _falhar(str(e), json_)
    _imprimir(r, json_, r["video"])


@hf_app.command("teste")
def hf_teste(json_: bool = typer.Option(False, "--json")):
    """Renderiza um vídeo de 2 s para provar que o HyperFrames embutido funciona (sem internet, sem conta)."""
    from lampworks import hyperframes

    try:
        r = hyperframes.teste_rapido()
    except hyperframes.ErroHyperFrames as e:
        _falhar(str(e), json_)
    _imprimir(r, json_, f"OK: {r['video']} ({r['duracao_s']} s)")


# ---------- 4.2: recorte, rotoscopia, receitas e estilo próprio ----------

recorte_app = typer.Typer(help="Recorte de fundo, rotoscopia e chroma key (modelo local, sem internet).",
                          no_args_is_help=True)
app.add_typer(recorte_app, name="recorte")


@recorte_app.command("imagem")
def recorte_imagem(arquivo: Path, destino: Optional[Path] = typer.Option(None), dureza: float = 0.5,
                   json_: bool = typer.Option(False, "--json")):
    """Tira o fundo de uma imagem (PNG com transparência)."""
    from lampworks import recorte

    try:
        r = recorte.recortar_imagem(arquivo, destino, dureza)
    except (recorte.ErroRecorte, ValueError) as e:
        _falhar(str(e), json_)
    _imprimir(r, json_, f"OK: {r['arquivo']}")


@recorte_app.command("video")
def recorte_video(arquivo: Path, destino: Optional[Path] = typer.Option(None), suavidade: float = 0.6,
                  dureza: float = 0.5, json_: bool = typer.Option(False, "--json")):
    """Rotoscopia: recorta o assunto quadro a quadro (WebM com transparência)."""
    from lampworks import recorte

    try:
        r = recorte.rotoscopia(arquivo, destino, suavidade, dureza)
    except (recorte.ErroRecorte, ValueError) as e:
        _falhar(str(e), json_)
    _imprimir(r, json_, f"OK: {r['arquivo']} ({r['quadros']} quadros)")


@recorte_app.command("chroma")
def recorte_chroma(arquivo: Path, destino: Path, cor: str = "0x00FF00", json_: bool = typer.Option(False, "--json")):
    """Chroma key: tira o fundo verde (ou outra cor)."""
    from lampworks import recorte

    try:
        r = recorte.chroma(arquivo, destino, cor)
    except (recorte.ErroRecorte, ValueError) as e:
        _falhar(str(e), json_)
    _imprimir(r, json_, f"OK: {r['arquivo']}")


receita_app = typer.Typer(help="Receitas de estilo, estilo próprio, pauta sorteada e avaliação de roteiro.",
                          no_args_is_help=True)
app.add_typer(receita_app, name="estilo")


@receita_app.command("de-estudo")
def receita_de_estudo(estudo_id: int, nome: str = "", json_: bool = typer.Option(False, "--json")):
    """Salva o passo a passo do estilo medido num estudo."""
    from lampworks import receitas

    try:
        r = receitas.receita_de_estudo(estudo_id, nome)
    except ValueError as e:
        _falhar(str(e), json_)
    _imprimir(r, json_, f"Receita '{r['slug']}' com {len(r['passos'])} passos: {r['arquivos'][1]}")


@receita_app.command("listar")
def receita_listar(json_: bool = typer.Option(False, "--json")):
    """Receitas salvas."""
    from lampworks import receitas

    lista = receitas.listar()
    _imprimir(lista, json_, "\n".join(f"{r['slug']} ({r['tipo']}, {r['passos']} passos)" for r in lista)
              or "Nenhuma receita ainda.")


@receita_app.command("proprio")
def receita_proprio(receitas_base: list[str], nome: str = "", semente: Optional[int] = None, ousadia: float = 0.4,
                    json_: bool = typer.Option(False, "--json")):
    """Cria um estilo próprio a partir de receitas (diferente das referências)."""
    from lampworks import receitas

    try:
        r = receitas.estilo_proprio(receitas_base, nome, semente, ousadia)
    except ValueError as e:
        _falhar(str(e), json_)
    _imprimir(r, json_, f"Estilo '{r['slug']}' (semente {r['semente']}): {r['arquivos'][1]}")


@receita_app.command("pauta")
def receita_pauta(semente: Optional[int] = None, nicho: str = "", formato: str = "short",
                  json_: bool = typer.Option(False, "--json")):
    """Sorteia tema, ângulo e estrutura."""
    from lampworks import receitas

    r = receitas.sortear_pauta(semente, nicho, formato)
    _imprimir(r, json_, f"{r['angulo']} | {r['estrutura']} (semente {r['semente']})")


@receita_app.command("avaliar")
def receita_avaliar(arquivo: Path, duracao_alvo_s: int = 45, receita: str = "",
                    json_: bool = typer.Option(False, "--json")):
    """Avalia um roteiro em JSON e aprova (nota >= 70) ou diz o que consertar."""
    import json as _j

    from lampworks import receitas

    try:
        r = receitas.avaliar_roteiro(_j.loads(arquivo.read_text(encoding="utf-8")), duracao_alvo_s, None, receita)
    except ValueError as e:
        _falhar(str(e), json_)
    _imprimir(r, json_, f"Nota {r['nota']}: {r['decisao']}" + "".join(f"\n- {c}" for c in r["consertar"]))


# ---------- 6.0: projeto audiovisual, motores e QA visual ----------

projeto_app = typer.Typer(help="Projeto audiovisual 6.0: cenas, direção visual, produção por motor, QA e montagem.",
                          no_args_is_help=True)
app.add_typer(projeto_app, name="projeto")


def _ler_json_ou_texto(valor: Optional[str], arquivo: Optional[Path], como_json: bool, rotulo: str):
    if arquivo is not None:
        try:
            return json.loads(Path(arquivo).expanduser().read_text(encoding="utf-8"))
        except Exception as e:
            _falhar(f"{rotulo}: não consegui ler {arquivo}: {e}", como_json)
    if valor:
        try:
            return json.loads(valor)
        except ValueError as e:
            _falhar(f"{rotulo}: JSON inválido: {e}", como_json)
    return None


@projeto_app.command("criar")
def projeto_criar(
    titulo: str = typer.Option(..., "--titulo", help="Título do projeto."),
    formato: str = typer.Option("longo", "--formato", help="longo ou short."),
    fps: int = typer.Option(30, "--fps"),
    largura: Optional[int] = typer.Option(None, "--largura"),
    altura: Optional[int] = typer.Option(None, "--altura"),
    json_: bool = typer.Option(False, "--json"),
):
    """Cria um projeto audiovisual vazio."""
    from lampworks import projeto

    try:
        r = projeto.criar(titulo, formato=formato, fps=fps, largura=largura, altura=altura).resumo()
    except ValueError as e:
        _falhar(str(e), json_)
    _imprimir(r, json_, f"Projeto {r['id']} criado ({r['formato']}, {r['resolucao'][0]}x{r['resolucao'][1]}).")


@projeto_app.command("listar")
def projeto_listar(json_: bool = typer.Option(False, "--json")):
    """Lista os projetos audiovisuais."""
    from lampworks import projeto

    lista = [p.resumo() for p in projeto.listar()]
    _imprimir(lista, json_, "\n".join(
        f"{p['id']}: {p['titulo']} — {len(p['cenas'])} cena(s), final: {(p.get('final') or {}).get('motor') or 'não montado'}"
        for p in lista) or "Nenhum projeto ainda.")


@projeto_app.command("ver")
def projeto_ver(projeto_id: str = typer.Argument(...), json_: bool = typer.Option(False, "--json")):
    """Mostra um projeto: cenas, fichas, versões e montagem."""
    from lampworks import projeto

    try:
        p = projeto.exigir(projeto_id)
    except ValueError as e:
        _falhar(str(e), json_)
    r = p.resumo()
    for c in r["cenas"]:
        c["ficha"] = p.ficha(c["n"])
        c["historico"] = p.versoes(c["n"])
    linhas = [f"{r['id']} — {r['titulo']} ({r['formato']}, {r['resolucao'][0]}x{r['resolucao'][1]})"]
    for c in r["cenas"]:
        linhas.append(f"  cena {c['n']:02d}: {c.get('status')} · motor {c.get('motor_usado') or c.get('motor')} · "
                      f"{c['versoes']} versão(ões) · nota {c.get('nota')}")
    if r.get("final"):
        linhas.append(f"  final: {r['final'].get('arquivo')} (motor {r['final'].get('motor')})")
    _imprimir(r, json_, "\n".join(linhas))


@projeto_app.command("do-roteiro")
def projeto_do_roteiro(
    arquivo: Path = typer.Argument(..., help="Arquivo JSON do roteiro."),
    titulo: str = typer.Option("", "--titulo"),
    formato: str = typer.Option("longo", "--formato"),
    fps: int = typer.Option(30, "--fps"),
    json_: bool = typer.Option(False, "--json"),
):
    """Cria um projeto audiovisual a partir de um roteiro (cada cena vira uma ficha de direção visual)."""
    from lampworks import producao_projeto

    dados = _ler_json_ou_texto(None, arquivo, json_, "roteiro")
    try:
        r = producao_projeto.projeto_de_roteiro(dados, titulo=titulo, formato=formato, fps=fps)
    except Exception as e:
        _falhar(str(e), json_)
    _imprimir(r, json_, f"Projeto {r['projeto']}: {len(r['cenas'])} cena(s) dirigida(s)"
                        + (f", {len(r['erros'])} com erro" if r["erros"] else "") + ".")


@projeto_app.command("dirigir")
def projeto_dirigir(
    projeto_id: str = typer.Argument(...),
    cena: int = typer.Argument(...),
    ficha: Optional[Path] = typer.Option(None, "--ficha", help="Arquivo JSON da ficha de direção visual."),
    campos: Optional[str] = typer.Option(None, "--campos", help="JSON com campos para atualizar a ficha atual."),
    json_: bool = typer.Option(False, "--json"),
):
    """Salva a ficha de direção visual da cena (linguagem, o que ver, motor, plano B...)."""
    from lampworks import producao_projeto

    ficha_d = _ler_json_ou_texto(None, ficha, json_, "ficha") if ficha is not None else None
    campos_d = _ler_json_ou_texto(campos, None, json_, "campos") or {}
    try:
        r = producao_projeto.dirigir_cena(projeto_id, cena, ficha_d, **campos_d)
    except Exception as e:
        _falhar(str(e), json_)
    f = r["ficha"]
    _imprimir(r, json_, f"Cena {cena}: {f['linguagem']} · motor {f['motor']} (plano B {f['plano_b']})"
                        + ("; " + "; ".join(r["validacao"]["avisos"]) if r["validacao"]["avisos"] else ""))


@projeto_app.command("produzir")
def projeto_produzir(
    projeto_id: str = typer.Argument(...),
    cena: int = typer.Argument(...),
    ficha: Optional[Path] = typer.Option(None, "--ficha", help="Arquivo JSON da ficha (opcional: atualiza e produz)."),
    motor: Optional[str] = typer.Option(None, "--motor", help="Força o motor principal desta produção."),
    json_: bool = typer.Option(False, "--json"),
):
    """Produz a cena com o motor da ficha (ou o plano B, se o principal faltar/falhar)."""
    from lampworks import producao_projeto

    ficha_d = _ler_json_ou_texto(None, ficha, json_, "ficha") if ficha is not None else None
    try:
        r = producao_projeto.produzir_cena(projeto_id, cena, ficha=ficha_d, motor=motor)
    except Exception as e:
        _falhar(str(e), json_)
    _imprimir(r, json_, f"Cena {cena} v{r['versao']}: motor {r['motor']}"
                        + (" (plano B)" if r["plano_b"] else "") + f"\nfolha: {r.get('folha')}\n"
                        "Agora: lampworks projeto previa ... e ABRA a folha; depois avaliar.")


@projeto_app.command("produzir-tudo")
def projeto_produzir_tudo(projeto_id: str = typer.Argument(...), json_: bool = typer.Option(False, "--json")):
    """Produz todas as cenas com ficha que ainda não foram aprovadas."""
    from lampworks import producao_projeto

    try:
        r = producao_projeto.produzir_tudo(projeto_id)
    except Exception as e:
        _falhar(str(e), json_)
    _imprimir(r, json_, f"{len(r['produzidas'])} cena(s) produzida(s); {len(r['erros'])} com erro.")


@projeto_app.command("previa")
def projeto_previa(
    projeto_id: str = typer.Argument(...),
    cena: int = typer.Argument(...),
    versao: Optional[int] = typer.Option(None, "--versao"),
    json_: bool = typer.Option(False, "--json"),
):
    """Devolve a prévia e a folha de quadros da cena (abra a folha antes de avaliar)."""
    from lampworks import producao_projeto

    try:
        r = producao_projeto.previa_cena(projeto_id, cena, versao=versao)
    except Exception as e:
        _falhar(str(e), json_)
    _imprimir(r, json_, f"Cena {cena} v{r['versao']} ({r['motor']}):\nfolha: {r['folha']}\nprévia: {r['previa']}\n"
                        f"critérios: {', '.join(r['criterios'])}")


@projeto_app.command("avaliar")
def projeto_avaliar(
    projeto_id: str = typer.Argument(...),
    cena: int = typer.Argument(...),
    nota: int = typer.Option(..., "--nota", help="Nota de 0 a 10."),
    aprovado: bool = typer.Option(False, "--aprovado/--reprovado", help="Aprovada ou reprovada no QA visual."),
    problemas: Optional[str] = typer.Option(None, "--problemas", help="Lista JSON de problemas (ou texto separado por ;)."),
    evidencias: Optional[str] = typer.Option(None, "--evidencias", help="Lista JSON de evidências (ou texto separado por ;)."),
    criterios: Optional[str] = typer.Option(None, "--criterios", help="JSON dos critérios (ex.: '{\"assunto_visivel\": \"ok\"}')."),
    versao: Optional[int] = typer.Option(None, "--versao"),
    json_: bool = typer.Option(False, "--json"),
):
    """Registra a nota do QA visual da cena (quem olha a folha é o agente ou a pessoa)."""
    from lampworks import producao_projeto

    def _lista(valor):
        if not valor:
            return None
        if valor.strip().startswith("["):
            return _ler_json_ou_texto(valor, None, json_, "lista")
        return [x.strip() for x in valor.split(";") if x.strip()]

    crit_d = _ler_json_ou_texto(criterios, None, json_, "criterios") if criterios else None
    try:
        r = producao_projeto.avaliar_cena(projeto_id, cena, nota, aprovado, problemas=_lista(problemas),
                                          evidencias=_lista(evidencias), criterios=crit_d, versao=versao)
    except Exception as e:
        _falhar(str(e), json_)
    _imprimir(r, json_, f"Cena {cena} v{r['versao']}: nota {r['nota']} — {r['status']}. Próximo: {r['proximo']}.")


@projeto_app.command("reconstruir")
def projeto_reconstruir(
    projeto_id: str = typer.Argument(...),
    cena: int = typer.Argument(...),
    linguagem: Optional[str] = typer.Option(None, "--linguagem"),
    motor: Optional[str] = typer.Option(None, "--motor"),
    motivo: str = typer.Option("", "--motivo"),
    ficha: Optional[Path] = typer.Option(None, "--ficha"),
    dados: Optional[str] = typer.Option(None, "--dados", help="JSON que é misturado em ficha.dados."),
    json_: bool = typer.Option(False, "--json"),
):
    """Reconstrói a cena reprovada com outra técnica/motor numa versão NOVA e compara com a anterior."""
    from lampworks import producao_projeto

    ficha_d = _ler_json_ou_texto(None, ficha, json_, "ficha") if ficha is not None else None
    dados_d = _ler_json_ou_texto(dados, None, json_, "dados") if dados else None
    try:
        r = producao_projeto.reconstruir_cena(projeto_id, cena, linguagem=linguagem, motor=motor, motivo=motivo,
                                              ficha=ficha_d, dados=dados_d)
    except Exception as e:
        _falhar(str(e), json_)
    n = r["nova"]
    _imprimir(r, json_, f"Cena {cena}: v{n['versao']} com motor {n['motor']} (antes: "
                        f"v{(r['anterior'] or {}).get('versao')} {((r['anterior'] or {}).get('motor'))}). "
                        "Abra a folha nova e avalie.")


@projeto_app.command("montar")
def projeto_montar(
    projeto_id: str = typer.Argument(...),
    perfil: str = typer.Option("padrao", "--perfil", help="padrao ou youtube."),
    forcar_ffmpeg: bool = typer.Option(False, "--forcar-ffmpeg", help="Não usar o FilmCraft; montar na reserva."),
    json_: bool = typer.Option(False, "--json"),
):
    """Monta o vídeo final: FilmCraft (se instalado) ou reserva em FFmpeg."""
    from lampworks import producao_projeto

    try:
        r = producao_projeto.montar(projeto_id, perfil=perfil, forcar_ffmpeg=forcar_ffmpeg)
    except Exception as e:
        _falhar(str(e), json_)
    _imprimir(r, json_, f"Final montado com {r['motor']}: {r['final']} ({r['bytes']} bytes)"
                        + (f"\nFilmCraft falhou: {r['erro_filmcraft']}" if r.get("erro_filmcraft") else ""))


@projeto_app.command("cancelar-cena")
def projeto_cancelar_cena(
    projeto_id: str = typer.Argument(...),
    cena: int = typer.Argument(...),
    json_: bool = typer.Option(False, "--json"),
):
    """Pede para a cena parar antes da próxima operação do motor."""
    from lampworks import producao_projeto

    try:
        r = producao_projeto.cancelar_cena(projeto_id, cena)
    except Exception as e:
        _falhar(str(e), json_)
    _imprimir(r, json_, f"Cancelamento pedido para a cena {cena}.")


if __name__ == "__main__":
    app()
