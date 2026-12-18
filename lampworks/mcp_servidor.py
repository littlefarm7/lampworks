"""Servidor MCP do LampWorks (`lampworks mcp`): as mesmas funções da CLI, para agentes.

Regras para o agente (também vão nas instruções do servidor):
- O LampWorks não usa IA paga: quem pensa e escreve é o agente (Hermes com Claude).
- Ações que publicam algo pedem confirmado=true.
  Chame primeiro sem confirmar: a resposta mostra o que será publicado.
  Mostre isso à pessoa e só chame de novo com confirmado=true depois do "sim" dela.
- Nunca peça senhas ou chaves no chat. Login do Google é feito pela pessoa, no navegador.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import anyio
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from lampworks import __version__

INSTRUCOES = (
    "O LampWorks é a sua ferramenta para canais faceless do YouTube. VOCÊ (o agente) pensa e escreve: escolhe "
    "nichos, cria ângulos, escreve roteiros e títulos. O LampWorks executa de graça: busca no YouTube, voz, imagens, "
    "edição, render, thumbnail, agendamento e painel. Ele nunca chama IA paga. "
    "Fluxo: cacar_ideias -> instrucoes_angulos -> (você escreve) salvar_angulos -> guardar_ideia(molde_id) -> "
    "instrucoes_roteiro -> (você escreve roteiro, metadados e a ARTE de cada cena em SVG/3D) planejar_video -> "
    "produzir_com_roteiro -> relatorio_producao até 'concluída' (se uma cena reprovar: corrigir_cena) "
    "-> agendar_video. Para criar um Molde a partir de um vídeo: analisar_video_referencia -> (você olha os quadros) "
    "criar_molde_da_analise. Para testar um Molde sem roteiro: video_demonstracao. Ações públicas (agendar, reagendar) exigem confirmado=true: mostre à pessoa e só "
    "confirme depois do 'sim' dela. Nunca peça senhas, chaves de API ou códigos do Google no chat."
)

LEITURA = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=False)
LEITURA_WEB = ToolAnnotations(read_only_hint=True, destructive_hint=False, open_world_hint=True)
ESCRITA = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)
PUBLICO = ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=True)


def _confirmar(acao: str, **detalhes) -> dict:
    return {"precisa_confirmar": True, "acao": acao, **detalhes,
            "mensagem": "Mostre isso à pessoa e chame de novo com confirmado=true só se ela aprovar."}


def _producao(p) -> dict:
    return {"id": p.id, "titulo": p.titulo, "tema": p.tema, "molde_id": p.molde_id, "idioma": p.idioma,
            "status": p.status, "etapa": p.etapa, "erro": p.erro, "custo_brl": round(p.custo_brl, 4),
            "duracao_s": p.duracao_s, "demo": p.demo}


def _pub(pub) -> dict:
    from lampworks.db import como_utc

    return {"id": pub.id, "video_id": pub.producao_id, "canal_id": pub.canal_id, "titulo": pub.titulo,
            "agendado_para_utc": como_utc(pub.agendado_para).isoformat() if pub.agendado_para else None,
            "status": pub.status, "youtube_id": pub.youtube_id, "erro": pub.erro, "aviso": pub.aviso}


def _data(texto: str | None, molde_id: int | None) -> datetime | None:
    from lampworks import moldes

    if not texto:
        return None
    fuso = "America/Sao_Paulo"
    if molde_id and moldes.obter(molde_id):
        fuso = moldes.dados_de(moldes.obter(molde_id)).postagem.fuso
    return datetime.fromisoformat(texto).replace(tzinfo=ZoneInfo(fuso))


def criar_servidor() -> MCPServer:
    srv = MCPServer(name="lampworks", title="LampWorks", version=__version__, instructions=INSTRUCOES)

    # ---------- Geral ----------

    @srv.tool(description="Mostra a versão, a pasta de dados, quais chaves estão configuradas (sem valores), "
                          "a cota do YouTube de hoje e o resumo das filas.", annotations=LEITURA)
    def status_do_app() -> dict:
        from lampworks import cota, upload
        from lampworks.config import pasta_dados
        from lampworks.producao import fila
        from lampworks.provedores.chaves import estado_chaves

        return {"versao": __version__, "quem_escreve": "você (o agente); o LampWorks não usa IA paga",
                "pasta_dados": str(pasta_dados()),
                "chaves": {c["nome"]: c["configurada"] for c in estado_chaves()},
                "cota_youtube": cota.uso_hoje(), "fila_producao": fila.resumo(), "fila_upload": upload.resumo()}

    # ---------- Ideias ----------

    @srv.tool(description="Caça vídeos virais (3x ou mais a mediana do próprio canal) num nicho. Gasta cota "
                          "do YouTube (grátis); o mesmo nicho em 24 h vem do cache. formato: todos, shorts ou longos. "
                          "idioma: pt, en ou es.", annotations=LEITURA_WEB)
    async def cacar_ideias(nicho: str, idioma: str = "pt", formato: str = "todos", forcar: bool = False,
                           limite: int = 10) -> dict:
        from lampworks import cota, ideias

        try:
            r = await ideias.cacar(nicho, idioma, formato, forcar=forcar, limite=limite)
        except (ideias.SemChave, ideias.CotaEsgotada, ideias.ErroYouTube, ValueError) as e:
            return {"erro": str(e)}
        return {**r.para_dict(), "cota": cota.uso_hoje()}

    @srv.tool(description="Ângulos (ideias novas) já salvos para um vídeo viral.", annotations=LEITURA)
    def ver_angulos(video_id: str) -> dict:
        from lampworks import ideias

        return {"angulos": [{"id": a.id, "titulo": a.titulo, "gancho": a.gancho, "porque": a.porque,
                             "estrutura": a.estrutura, "diferente": a.diferente}
                            for a in ideias.angulos_salvos(video_id)]}

    @srv.tool(description="Dados do vídeo viral, regras e formato para VOCÊ escrever ideias: mesmo tema, estilo e "
                          "estrutura de edição; roteiro, fatos e título sempre novos. Depois envie com salvar_angulos.",
              annotations=LEITURA)
    def instrucoes_angulos(video_id: str, quantidade: int = 5) -> dict:
        from lampworks import ideias

        try:
            return ideias.instrucoes_angulos(video_id, quantidade)
        except ValueError as e:
            return {"erro": str(e)}

    @srv.tool(description="Grava os ângulos que VOCÊ escreveu para um vídeo viral. angulos: lista de "
                          "{titulo, gancho, porque}. Grátis.", annotations=ESCRITA)
    def salvar_angulos(video_id: str, angulos: list[dict]) -> dict:
        from pydantic import ValidationError

        from lampworks import ideias

        try:
            novos = ideias.salvar_angulos(video_id, angulos)
        except ValidationError as e:
            return {"erro": "Ângulo inválido: cada um precisa de titulo, gancho e porque. " + str(e.errors()[:2])}
        except ValueError as e:
            return {"erro": str(e)}
        return {"angulos": [{"id": a.id, "titulo": a.titulo} for a in novos],
                "depois": "Guarde a melhor com guardar_ideia(angulo_id, molde_id)."}

    @srv.tool(description="Guarda um ângulo como ideia para produção. Com molde_id, já liga a ideia ao Molde "
                          "(fica 'pronta' para produzir).", annotations=ESCRITA)
    def guardar_ideia(angulo_id: int, molde_id: int | None = None) -> dict:
        from lampworks import ideias, moldes

        try:
            i = ideias.guardar_ideia(angulo_id)
            if molde_id is not None:
                i = moldes.ligar_ideia(i.id, molde_id)
        except ValueError as e:
            return {"erro": str(e)}
        return {"id": i.id, "titulo": i.titulo, "molde_id": i.molde_id, "status": i.status}

    @srv.tool(description="Lista as ideias guardadas e o status de cada uma.", annotations=LEITURA)
    def listar_ideias() -> list[dict]:
        from lampworks import ideias

        return [{"id": i.id, "titulo": i.titulo, "gancho": i.gancho, "nicho": i.nicho, "molde_id": i.molde_id,
                 "status": i.status} for i in ideias.ideias_guardadas()]

    # ---------- Moldes ----------

    @srv.tool(description="Lista os Moldes (perfil de cada canal).", annotations=LEITURA)
    def listar_moldes() -> list[dict]:
        from lampworks import moldes

        saida = []
        for m in moldes.listar():
            d = moldes.dados_de(m)
            saida.append({"id": m.id, "nome_canal": d.nome_canal, "nicho": d.nicho, "idioma": d.idioma,
                          "formato": d.formato, "duracao_alvo_s": d.duracao_alvo_s, "estilo_edicao": d.estilo_edicao,
                          "canais_irmaos": [c.idioma for c in d.canais_irmaos]})
        return saida

    @srv.tool(description="Mostra um Molde completo (todos os campos).", annotations=LEITURA)
    def ver_molde(molde_id: int) -> dict:
        from lampworks import moldes

        try:
            return moldes.exportar(molde_id)
        except ValueError as e:
            return {"erro": str(e)}

    @srv.tool(description="Cria um Molde com os campos principais. formato: short ou longo. estilo_edicao: um "
                          "slug de listar_estilos. Os outros campos ficam com valores padrão bons.", annotations=ESCRITA)
    def criar_molde(nome_canal: str, nicho: str = "", idioma: str = "pt", formato: str = "short",
                    duracao_alvo_s: int | None = None, estilo_edicao: str = "dinamico") -> dict:
        from pydantic import ValidationError

        from lampworks import moldes

        extra: dict[str, Any] = {"nicho": nicho, "formato": formato, "estilo_edicao": estilo_edicao}
        extra["duracao_alvo_s"] = duracao_alvo_s or (45 if formato == "short" else 480)
        try:
            m = moldes.criar(moldes.padrao(nome_canal, idioma, **extra))
        except ValidationError as e:
            return {"erro": "; ".join(moldes.erros_legiveis(e))}
        return {"id": m.id, "nome_canal": m.nome}

    @srv.tool(description="Muda campos de um Molde. campos: só o que muda, ex.: {\"nicho\": \"espaço\", "
                          "\"voz\": {\"velocidade\": 1.1}}. Veja os campos em ver_molde.", annotations=ESCRITA)
    def atualizar_molde(molde_id: int, campos: dict) -> dict:
        from pydantic import ValidationError

        from lampworks import moldes

        try:
            m = moldes.atualizar_campos(molde_id, campos)
        except ValidationError as e:
            return {"erro": "; ".join(moldes.erros_legiveis(e))}
        except ValueError as e:
            return {"erro": str(e)}
        return {"id": m.id, **moldes.exportar(m.id)}

    @srv.tool(description="Analisa um vídeo de referência (arquivo local): cortes, ritmo, volume, cores, narração e "
                          "1 quadro por cena. Devolve os caminhos dos quadros para VOCÊ olhar e decidir o estilo. "
                          "Depois use criar_molde_da_analise. Pode levar alguns minutos.", annotations=ESCRITA)
    async def analisar_video_referencia(caminho: str) -> dict:
        from lampworks import referencia

        arquivo = Path(caminho).expanduser()
        if not arquivo.is_file():
            return {"erro": "Vídeo não encontrado nesse caminho."}
        try:
            aid = await anyio.to_thread.run_sync(lambda: referencia.iniciar(arquivo, em_segundo_plano=False))
        except ValueError as e:
            return {"erro": str(e)}
        return referencia.para_agente(aid)

    @srv.tool(description="Cria o Molde a partir de uma análise de vídeo, com os campos que VOCÊ decidiu "
                          "(ex.: {\"nome_canal\": \"...\", \"nicho\": \"...\", \"estilo_edicao\": \"neon\"}). "
                          "usar_estilo_aprendido=true cria também um estilo novo com o ritmo e as cores do vídeo.",
              annotations=ESCRITA)
    def criar_molde_da_analise(analise_id: int, campos: dict | None = None, usar_estilo_aprendido: bool = True) -> dict:
        from pydantic import ValidationError

        from lampworks import moldes, referencia

        res = referencia.resultado(analise_id)
        if res is None:
            return {"erro": "Análise não encontrada ou ainda não terminou."}
        try:
            dados = moldes.mesclar_campos(moldes.MoldeDados.model_validate(res["molde"]), campos or {})
            m = referencia.salvar_molde(analise_id, dados, usar_estilo_aprendido)
        except ValidationError as e:
            return {"erro": "; ".join(moldes.erros_legiveis(e))}
        except ValueError as e:
            return {"erro": str(e)}
        return {"id": m.id, **moldes.exportar(m.id)}

    @srv.tool(description="Lista os 14 estilos de edição e os aprendidos com vídeos de referência.", annotations=LEITURA)
    def listar_estilos() -> list[dict]:
        from lampworks import estilos

        return [{"slug": e.slug, "nome": e.nome, "descricao": e.descricao, "personalizado": e.personalizado}
                for e in estilos.listar()]

    # ---------- Produção ----------

    @srv.tool(description="Põe na fila um vídeo de demonstração (roteiro de exemplo, grátis) para testar o "
                          "Molde: voz, estilo, legendas e thumbnail. Para vídeos de verdade, use produzir_com_roteiro.",
              annotations=ESCRITA)
    def video_demonstracao(molde_id: int) -> dict:
        from lampworks import producao, trabalhos

        try:
            p = producao.criar(molde_id, demo=True)
        except ValueError as e:
            return {"erro": str(e)}
        ligou = trabalhos.iniciar_tudo()
        return {"video": _producao(p), "observacao": "Produzindo neste processo." if ligou else
                "Na fila; o app aberto (ou 'lampworks fila rodar') vai produzir."}

    @srv.tool(description="Regras do Molde, tamanho certo (cenas e palavras), checklist de revisão e o "
                          "formato JSON do roteiro e dos metadados, para VOCÊ escrever. Com ideia_id, usa o tema e o "
                          "gancho da ideia guardada.", annotations=LEITURA)
    def instrucoes_roteiro(molde_id: int, tema: str = "", ideia_id: int | None = None,
                           estrutura_id: int | None = None) -> dict:
        from lampworks import moldes
        from lampworks.db import Ideia, sessao
        from lampworks.producao import roteiro

        m = moldes.obter(molde_id)
        if m is None:
            return {"erro": "Molde não encontrado."}
        gancho = ""
        if ideia_id is not None:
            with sessao() as s:
                ideia = s.get(Ideia, ideia_id)
            if ideia is None:
                return {"erro": "Ideia não encontrada."}
            tema, gancho = tema or ideia.titulo, ideia.gancho
            estrutura_ideia, origem_ideia = ideia.estrutura, ideia.video_origem
        else:
            estrutura_ideia, origem_ideia = "", ""
        if not tema:
            return {"erro": "Informe o tema ou ideia_id."}
        dados = moldes.dados_de(m)
        inst = roteiro.instrucoes(dados, tema, gancho)
        if estrutura_ideia or origem_ideia:
            inst["ideia"] = {"estrutura_do_original": estrutura_ideia, "video_original": origem_ideia,
                             "regra": "Siga a estrutura e o estilo do original; roteiro, falas, fatos e título NOVOS."}
            if origem_ideia and not dados.producao.referencia_estudo_id:  # o original já foi estudado no Lab?
                from lampworks import engenharia_edicao, estudos

                est = next((e for e in estudos.listar(200) if e.status == "pronto" and origem_ideia in (e.origem or "")),
                           None)
                if est is not None:
                    try:
                        inst["estrutura_de_edicao"] = {
                            "estudo_id": est.id,
                            "ficha": engenharia_edicao.ficha_md(engenharia_edicao.obter(est.id))[:6000],
                            "slots": engenharia_edicao.estrutura_para(est.id, dados.duracao_alvo_s),
                            "regra": "Copie a estrutura medida; nunca o conteúdo."}
                    except ValueError:
                        pass
        eid = estrutura_id or dados.producao.estrutura_id
        if eid:
            from lampworks import estruturas

            e = estruturas.obter(eid)
            if e is None:
                return {"erro": "Estrutura narrativa não encontrada."}
            inst["estrutura_narrativa"] = estruturas.como_regras(e, dados.duracao_alvo_s)
        if dados.producao.capacidades:
            from lampworks import capacidades

            inst["capacidades_do_estilo"] = [capacidades.para_dict(c) for c in
                                             (capacidades.obter(x) for x in dados.producao.capacidades) if c]
        if dados.producao.referencia_estudo_id:
            from lampworks import engenharia_edicao

            try:
                est = engenharia_edicao.obter(dados.producao.referencia_estudo_id)
                inst["estrutura_de_edicao"] = {
                    "ficha": engenharia_edicao.ficha_md(est)[:6000],
                    "slots": engenharia_edicao.estrutura_para(dados.producao.referencia_estudo_id,
                                                              dados.duracao_alvo_s),
                    "regra": ("Siga estes slots (papel, tempo, transição, câmera, texto) no roteiro de edição. A "
                              "história, as falas e as imagens são NOVAS: copie a estrutura, nunca o conteúdo.")}
            except ValueError as e:
                inst["estrutura_de_edicao"] = {"erro": str(e)}
        if dados.producao.referencia_lock and dados.producao.referencia_estudo_id:
            from lampworks import estudos

            try:
                d = estudos.detalhes(dados.producao.referencia_estudo_id)
                inst["reference_lock"] = {
                    "perfil_medido": estudos.perfil(dados.producao.referencia_estudo_id),
                    "timeline": d.get("timeline_confirmada") or d.get("timeline_medida", [])[:40],
                    "metodologia": d.get("metodologia"),
                    "regras": ["Preserve ritmo (duração média dos planos), tipos de transição, câmera, densidade de "
                               "elementos, hierarquia visual, cor, tipografia, relação imagem-som e técnicas de "
                               "animação da referência.",
                               "Conteúdo, roteiro, personagens, música e assets são ORIGINAIS: não copie a referência.",
                               "Depois de produzir, rode comparar_com_referencia e mostre as diferenças medidas."]}
            except ValueError:
                inst["reference_lock"] = {"erro": "Estudo da referência não encontrado."}
        return {"molde_id": molde_id, "ideia_id": ideia_id, **inst,
                "depois": "Revise com storyboard_previa e planejar_video; envie com produzir_com_roteiro."}

    @srv.tool(description="Produz um vídeo com o roteiro (e os metadados) que VOCÊ escreveu, no formato de "
                          "instrucoes_roteiro. O LampWorks faz voz, imagens, edição, legenda, render, thumbnail e "
                          "checagem. Não chama IA paga. Cada cena precisa de arte (camadas SVG animadas e/ou cena_3d no "
                          "Blender; veja 'arte' em instrucoes_roteiro) ou de cenas[].imagem. Teste antes com "
                          "planejar_video. idioma: para canal irmão (ex.: en). Acompanhe com ver_video.",
              annotations=ESCRITA)
    def produzir_com_roteiro(molde_id: int, roteiro: dict, metadados: dict | None = None,
                             ideia_id: int | None = None, idioma: str | None = None) -> dict:
        from pydantic import ValidationError

        from lampworks import producao, trabalhos
        from lampworks.producao import roteiro as mod_roteiro

        try:
            rot = mod_roteiro.Roteiro.model_validate(roteiro)
            meta = mod_roteiro.Metadados.model_validate(metadados) if metadados else None
        except ValidationError as e:
            erros = "; ".join(f"{'.'.join(str(x) for x in err['loc'])}: {err['msg']}" for err in e.errors()[:5])
            return {"erro": f"Formato inválido ({erros}). Veja formato_roteiro em instrucoes_roteiro."}
        try:
            p = producao.criar(molde_id, ideia_id=ideia_id, idioma=idioma, roteiro_pronto=rot, metadados_prontos=meta)
            from lampworks import aprendizado

            aprendizado.registrar_usos(rot)
        except ValueError as e:
            return {"erro": str(e)}
        ligou = trabalhos.iniciar_tudo()
        return {"video": _producao(p), "observacao": "Produzindo neste processo." if ligou else
                "Na fila; o app aberto (ou 'lampworks fila rodar') vai produzir.",
                "depois": "Acompanhe com ver_video(id) até status 'pronto' e depois agendar_video."}

    @srv.tool(description="Valida um roteiro com arte ANTES de produzir: monta o plano audiovisual (técnica, "
                          "câmera, transição e sons de cada cena) e aponta SVG quebrado, cena sem visual e 3D sem "
                          "Blender. Não cria nada.", annotations=LEITURA)
    def planejar_video(molde_id: int, roteiro: dict) -> dict:
        from pydantic import ValidationError

        from lampworks import moldes
        from lampworks.config import ler_chave
        from lampworks.producao import diretor
        from lampworks.producao import roteiro as mod_roteiro

        m = moldes.obter(molde_id)
        if m is None:
            return {"erro": "Molde não encontrado."}
        try:
            rot = mod_roteiro.Roteiro.model_validate(roteiro)
        except ValidationError as e:
            erros = "; ".join(f"{'.'.join(str(x) for x in err['loc'])}: {err['msg']}" for err in e.errors()[:6])
            return {"erro": f"Formato inválido ({erros})."}
        return diretor.planejar(moldes.dados_de(m), rot,
                                bool(ler_chave("PEXELS_API_KEY") or ler_chave("PIXABAY_API_KEY")))

    @srv.tool(description="Production Inspector: etapas executadas (ferramenta, tempo, status), erros, plano, "
                          "trilha, checagem e cada cena (técnica, camadas, 3D, sons, arquivos, render, QC). "
                          "estado: planejada, em andamento, parcialmente concluída, concluída ou com falhas.",
              annotations=LEITURA)
    def relatorio_producao(video_id: int) -> dict:
        from lampworks import producao

        try:
            return producao.inspecionar(video_id)
        except ValueError as e:
            return {"erro": str(e)}

    @srv.tool(description="Scene Inspector: os detalhes de uma cena (cena começa em 1).", annotations=LEITURA)
    def inspecionar_cena(video_id: int, cena: int) -> dict:
        from lampworks import producao

        try:
            dados = producao.inspecionar(video_id)
        except ValueError as e:
            return {"erro": str(e)}
        achada = next((c for c in dados["cenas"] if c["cena"] == cena), None)
        return achada or {"erro": f"Cena {cena} não existe."}

    @srv.tool(description="Corrige UMA cena e refaz só o que depende dela (as outras cenas são reaproveitadas). "
                          "campos: o que muda na cena (ex.: {'arte': {...}} ou {'imagem': '/caminho.png'} ou "
                          "{'narracao': '...'}). cena começa em 1. O vídeo volta para a fila.", annotations=ESCRITA)
    def corrigir_cena(video_id: int, cena: int, campos: dict) -> dict:
        from pydantic import ValidationError

        from lampworks import producao, trabalhos

        try:
            p = producao.corrigir_cena(video_id, cena, campos)
        except ValidationError as e:
            erros = "; ".join(f"{'.'.join(str(x) for x in err['loc'])}: {err['msg']}" for err in e.errors()[:6])
            return {"erro": f"Formato inválido ({erros})."}
        except ValueError as e:
            return {"erro": str(e)}
        trabalhos.iniciar_tudo()
        return {"video": _producao(p), "depois": "Acompanhe com relatorio_producao(video_id)."}

    @srv.tool(description="Motores de produção disponíveis neste computador (6.0): arquivo, ativos3d, blender, "
                          "effectcraft, anicraft, filmcraft, ffmpeg e hyperframes — instalado? versão? CLI? MCP? o que "
                          "falta e capacidades. Traz também o motor 2D SVG, voz, trilha e efeitos sonoros.", annotations=LEITURA)
    def motores_disponiveis() -> dict:
        from lampworks import motores
        from lampworks.producao import audio, motor3d

        try:
            import resvg_py  # noqa: F401
            svg = True
        except ImportError:
            svg = False
        r = motores.resumo()
        return {"motor_2d_svg": svg, "motor_3d_blender": motor3d.disponivel(),
                "efeitos_sonoros": list(audio.EFEITOS), "climas_trilha": list(audio.CLIMAS),
                "vozes": ["edge", "piper"], "motores": r["motores"], "prontos": r["prontos"],
                "faltando": r["faltando"], "regra": r["regra"], "instalacao": r["instalacao"]}

    # ---------- Storyboard, revisão e avaliação ----------

    @srv.tool(description="Storyboard: desenha um quadro de cada plano de cada cena (sem voz nem render) e monta uma "
                          "folha. OLHE a folha antes de produzir. Não cria vídeo.", annotations=LEITURA)
    def storyboard_previa(molde_id: int, roteiro: dict) -> dict:
        import tempfile

        from pydantic import ValidationError

        from lampworks import producao
        from lampworks.config import pasta_dados
        from lampworks.producao import roteiro as mod_roteiro

        try:
            rot = mod_roteiro.Roteiro.model_validate(roteiro)
            pasta = Path(tempfile.mkdtemp(prefix="storyboard-", dir=pasta_dados() / "cache"))
            return producao.storyboard(molde_id, rot, pasta)
        except ValidationError as e:
            return {"erro": "; ".join(f"{'.'.join(str(x) for x in err['loc'])}: {err['msg']}" for err in e.errors()[:6])}
        except ValueError as e:
            return {"erro": str(e)}

    @srv.tool(description="Tira quadros espalhados do vídeo PRONTO e monta uma folha de contato. Use para avaliar o "
                          "resultado de verdade (abra a imagem) antes de dizer que ficou bom.", annotations=LEITURA)
    def amostrar_quadros(video_id: int, quantidade: int = 12) -> dict:
        from lampworks import producao
        from lampworks.producao import checagem

        p = producao.obter(video_id)
        if p is None or not (Path(p.pasta) / "video.mp4").exists():
            return {"erro": "Vídeo não encontrado ou ainda sem arquivo final."}
        return checagem.amostrar_quadros(Path(p.pasta) / "video.mp4", Path(p.pasta) / "amostras",
                                         max(4, min(36, quantidade)))

    @srv.tool(description="Registra a SUA avaliação do vídeo (nota 0-10, aprovado, problemas e evidências: segundos ou "
                          "quadros que você olhou). Se reprovar, corrija as cenas com corrigir_cena.", annotations=ESCRITA)
    def avaliar_video(video_id: int, nota: int, aprovado: bool, problemas: list[str] | None = None,
                      evidencias: list[str] | None = None) -> dict:
        from lampworks import producao

        try:
            return producao.avaliar(video_id, nota, aprovado, problemas or [], evidencias or [])
        except ValueError as e:
            return {"erro": str(e)}

    @srv.tool(description="Aprova ou rejeita uma cena (cena começa em 1). Rejeitada com nota vira pedido de alteração.",
              annotations=ESCRITA)
    def revisar_cena(video_id: int, cena: int, decisao: str, nota: str = "") -> dict:
        from lampworks import producao

        try:
            return producao.revisar_cena(video_id, cena, decisao, nota)
        except ValueError as e:
            return {"erro": str(e)}

    @srv.tool(description="Cenas rejeitadas pela pessoa no Estúdio, com a nota dela: corrija cada uma com corrigir_cena.",
              annotations=LEITURA)
    def pedidos_de_alteracao() -> list[dict]:
        from lampworks import producao

        return producao.pedidos_de_alteracao()

    # ---------- Estilos e estruturas ----------

    @srv.tool(description="Versões de um Molde (cada mudança vira uma versão).", annotations=LEITURA)
    def versoes_molde(molde_id: int) -> list[dict]:
        from lampworks import moldes

        return [{"versao": v.versao, "motivo": v.motivo, "quando": v.criada_em.isoformat()} for v in moldes.versoes(molde_id)]

    @srv.tool(description="Volta um Molde para uma versão anterior (a atual continua guardada).", annotations=ESCRITA)
    def restaurar_versao_molde(molde_id: int, versao: int) -> dict:
        from lampworks import moldes

        try:
            m = moldes.restaurar_versao(molde_id, versao)
        except ValueError as e:
            return {"erro": str(e)}
        return {"molde_id": m.id, "versao_atual": moldes.versoes(m.id)[0].versao}

    @srv.tool(description="Cria um Molde novo com o CONTEÚDO de um (nicho, idioma, roteiro, postagem) e o ESTILO de "
                          "outro (edição, cores, legenda, trilha, acabamento, voz).", annotations=ESCRITA)
    def combinar_moldes(base_id: int, estilo_de_id: int, nome_canal: str = "") -> dict:
        from lampworks import moldes

        try:
            m = moldes.combinar(base_id, estilo_de_id, nome_canal or None)
        except ValueError as e:
            return {"erro": str(e)}
        return {"molde_id": m.id, "nome": m.nome}

    @srv.tool(description="Transcreve um vídeo de referência COM tempos e sugere as batidas da estrutura narrativa "
                          "(gancho, contexto, virada, revelação, fechamento). Confira e salve com salvar_estrutura. "
                          "Use analise_id de analisar_video_referencia ou o caminho de um vídeo.", annotations=LEITURA)
    async def estrutura_de_referencia(analise_id: int | None = None, caminho: str = "") -> dict:
        from lampworks import estruturas, referencia

        if analise_id is not None:
            a = referencia.obter(analise_id)
            if a is None:
                return {"erro": "Análise não encontrada."}
            arquivo = Path(a.arquivo)
        else:
            arquivo = Path(caminho).expanduser()
        if not arquivo.is_file():
            return {"erro": "Vídeo não encontrado."}
        try:
            t = await anyio.to_thread.run_sync(estruturas.transcrever_com_tempos, arquivo)
        except Exception as e:  # modelo não baixou, áudio estranho
            return {"erro": f"Não deu para transcrever: {type(e).__name__}: {e}"}
        batidas = estruturas.sugerir_batidas(t["trechos"], t["duracao"])
        if not batidas:
            return {**t, "batidas_sugeridas": [], "aviso": "Não há narração neste vídeo (só música ou silêncio): "
                                                            "não dá para aprender a estrutura falada dele."}
        return {**t, "batidas_sugeridas": batidas,
                "depois": "Ajuste as batidas (nome, inicio_pct, fim_pct, objetivo, tecnica) e chame salvar_estrutura."}

    @srv.tool(description="Salva uma estrutura narrativa aprendida (batidas de 0% a 100%) para reutilizar em roteiros "
                          "originais (instrucoes_roteiro com estrutura_id ou Molde.producao.estrutura_id).",
              annotations=ESCRITA)
    def salvar_estrutura(nome: str, batidas: list[dict], descricao: str = "", fontes: list[str] | None = None) -> dict:
        from pydantic import ValidationError

        from lampworks import estruturas

        try:
            e = estruturas.salvar(nome, batidas, descricao, fontes)
        except (ValidationError, ValueError) as e:
            return {"erro": str(e)}
        return estruturas.para_dict(e)

    @srv.tool(description="Estruturas narrativas salvas.", annotations=LEITURA)
    def listar_estruturas() -> list[dict]:
        from lampworks import estruturas

        return estruturas.listar()

    # ---------- Pesquisa sem a YouTube Data API ----------

    @srv.tool(description="Registra vídeos que VOCÊ achou pesquisando na web (título, url, canal, views, data, "
                          "duração, mediana de views do canal se souber). O LampWorks tira duplicados, guarda o "
                          "histórico e calcula o multiplicador (views / mediana do canal). Não usa a API do YouTube. "
                          "fonte: onde você pegou os números (ex.: 'busca web 2026-12-16').", annotations=ESCRITA)
    def registrar_pesquisa(nicho: str, videos: list[dict], fonte: str, idioma: str = "pt") -> dict:
        from pydantic import ValidationError

        from lampworks import pesquisa

        try:
            return pesquisa.registrar(nicho, videos, fonte, idioma)
        except (ValidationError, ValueError) as e:
            return {"erro": str(e)[:600]}

    @srv.tool(description="Relatório viral do nicho: outliers (multiplicador >= 3), evidências (views, mediana, idade, "
                          "views por hora, fonte), padrões de título e as limitações dos dados.", annotations=LEITURA)
    def relatorio_viral(nicho: str, idioma: str = "pt", limite: int = 20) -> dict:
        from lampworks import pesquisa

        return pesquisa.relatorio_viral(nicho, idioma, limite)

    @srv.tool(description="Mostra a fila de produção (os vídeos mais recentes primeiro).", annotations=LEITURA)
    def listar_fila_producao(limite: int = 30) -> dict:
        from lampworks import producao
        from lampworks.producao import fila

        return {"resumo": fila.resumo(), "videos": [_producao(p) for p in producao.listar(limite)]}

    @srv.tool(description="Mostra um vídeo: status, etapa, erro, caminho do arquivo, títulos, descrição "
                          "e resultado da checagem final.", annotations=LEITURA)
    def ver_video(video_id: int) -> dict:
        from lampworks import producao

        p = producao.obter(video_id)
        if p is None:
            return {"erro": "Vídeo não encontrado."}
        arq = producao.arquivos(p)
        return {**_producao(p), "arquivo_video": str(Path(p.pasta) / "video.mp4") if arq["video"] else None,
                "metadados": arq["metadados"], "checagem": arq["checagem"]}

    @srv.tool(description="Tira um vídeo da fila de produção (só na fila ou com erro).", annotations=ESCRITA)
    def cancelar_producao(video_id: int) -> dict:
        from lampworks.producao import fila

        return {"cancelado": fila.cancelar(video_id)}

    # ---------- Upload ----------

    @srv.tool(description="Lista os canais do YouTube conectados (o login é feito pela pessoa, no app).",
              annotations=LEITURA)
    def listar_canais() -> list[dict]:
        from lampworks import google_oauth

        return [{"id": c.id, "nome": c.nome, "idioma": c.idioma, "molde_id": c.molde_id, "inscritos": c.inscritos,
                 "ativo": c.ativo, "monetizado": c.monetizado} for c in google_oauth.canais()]

    @srv.tool(description="Agenda um vídeo pronto no YouTube: sobe PRIVADO e publica no horário. AÇÃO PÚBLICA: "
                          "exige confirmado=true. quando: 'AAAA-MM-DD HH:MM' no fuso do Molde (vazio = próximo "
                          "horário do Molde). enviar_agora=true faz o upload já, sem esperar a fila.", annotations=PUBLICO)
    def agendar_video(video_id: int, canal_id: int | None = None, quando: str | None = None,
                      confirmado: bool = False, enviar_agora: bool = False) -> dict:
        from lampworks import google_oauth, producao, trabalhos, upload

        p = producao.obter(video_id)
        if p is None:
            return {"erro": "Vídeo não encontrado."}
        try:
            data = _data(quando, p.molde_id)
        except ValueError:
            return {"erro": "Data inválida. Use AAAA-MM-DD HH:MM."}
        if not confirmado:
            meta = producao.arquivos(p)["metadados"] or {}
            canal = upload.canal_para(p) if canal_id is None else None
            return _confirmar("agendar no YouTube (sobe privado e publica no horário)",
                              titulo=(meta.get("titulos") or [p.titulo])[meta.get("titulo_escolhido", 0)],
                              canal=canal.nome if canal else canal_id, quando=quando or "próximo horário do Molde")
        try:
            pub = upload.agendar(video_id, canal_id, data)
            if enviar_agora:
                pub = upload.enviar(pub.id)
        except (upload.ErroUpload, google_oauth.ErroLogin) as e:
            return {"erro": str(e)}
        trabalhos.iniciar_tudo()
        return _pub(pub)

    @srv.tool(description="Lista a fila de publicações no YouTube.", annotations=LEITURA)
    def listar_publicacoes() -> dict:
        from lampworks import upload

        return {"resumo": upload.resumo(), "publicacoes": [_pub(p) for p in upload.listar()]}

    @srv.tool(description="Muda a data de uma publicação ('AAAA-MM-DD HH:MM' no fuso do Molde). AÇÃO PÚBLICA: "
                          "exige confirmado=true.", annotations=PUBLICO)
    def reagendar_publicacao(publicacao_id: int, quando: str, confirmado: bool = False) -> dict:
        from lampworks import cota, google_oauth, producao, upload

        pub = upload.obter(publicacao_id)
        if pub is None:
            return {"erro": "Publicação não encontrada."}
        if not confirmado:
            return _confirmar("reagendar publicação", titulo=pub.titulo, quando=quando)
        try:
            return _pub(upload.reagendar(publicacao_id, _data(quando, producao.obter(pub.producao_id).molde_id)))
        except (upload.ErroUpload, google_oauth.ErroLogin, cota.CotaEsgotada, ValueError) as e:
            return {"erro": str(e)}

    @srv.tool(description="Cancela uma publicação. Se já foi enviada, tira a data e o vídeo fica privado.",
              annotations=ESCRITA)
    def cancelar_publicacao(publicacao_id: int) -> dict:
        from lampworks import cota, google_oauth, upload

        if upload.obter(publicacao_id) is None:
            return {"erro": "Publicação não encontrada."}
        try:
            return _pub(upload.cancelar(publicacao_id))
        except (upload.ErroUpload, google_oauth.ErroLogin, cota.CotaEsgotada) as e:
            return {"erro": str(e)}

    # ---------- Painel ----------

    @srv.tool(description="Painel do mês (AAAA-MM; vazio = mês atual): receita (AdSense, vendas, parcerias), "
                          "custos, lucro e números de 30 dias por canal.", annotations=LEITURA)
    def painel(mes: str | None = None) -> dict:
        from lampworks import painel as mod

        r = mod.resumo(mes)
        for c in r["canais"]:
            c.pop("atualizado", None)
        return r

    @srv.tool(description="Puxa os números de hoje da YouTube Analytics para todos os canais.",
              annotations=LEITURA_WEB)
    async def atualizar_painel() -> list[dict]:
        from lampworks import painel as mod

        return await anyio.to_thread.run_sync(mod.atualizar_todos)

    @srv.tool(description="Lança uma venda de produto ou parceria (tipo: venda ou parceria). dia: AAAA-MM-DD.",
              annotations=ESCRITA)
    def registrar_receita(canal_id: int, tipo: str, valor_brl: float, descricao: str = "",
                          dia: str | None = None) -> dict:
        from datetime import date

        from lampworks import painel as mod

        try:
            r = mod.registrar_receita(canal_id, tipo, valor_brl, descricao, date.fromisoformat(dia) if dia else None)
        except (mod.ErroPainel, ValueError) as e:
            return {"erro": str(e)}
        return {"id": r.id, "canal_id": r.canal_id, "tipo": r.tipo, "valor_brl": r.valor_brl, "dia": r.dia.isoformat()}

    # ================= 4.0: inteligência audiovisual universal =================

    def _erro(e: Exception) -> dict:
        from pydantic import ValidationError

        if isinstance(e, ValidationError):
            return {"erro": "; ".join(f"{'.'.join(str(x) for x in err['loc'])}: {err['msg']}" for err in e.errors()[:6])}
        return {"erro": str(e)}

    @srv.tool(description="Frame Analysis + Audio Analysis Agents: estuda um vídeo de referência (arquivo local). "
                          "Decompõe quadro a quadro (cortes, transições, câmera, movimento, cor, luz, texto na tela por "
                          "OCR), analisa o áudio (BPM, batidas, pausas, efeitos prováveis, tensão, sincronia com os "
                          "cortes) e transcreve a fala. Devolve a timeline MEDIDA e poucos quadros escolhidos para VOCÊ "
                          "olhar. Pode levar minutos.", annotations=ESCRITA)
    async def estudar_referencia(caminho: str, titulo: str = "", origem: str = "", nicho: str = "") -> dict:
        from lampworks import estudos

        try:
            eid = await anyio.to_thread.run_sync(lambda: estudos.iniciar(Path(caminho), titulo, origem, nicho,
                                                                          em_segundo_plano=False))
            return {**estudos.detalhes(eid), "depois": "Olhe a folha_quadros e os quadros; confirme a timeline com "
                    "registrar_timeline e escreva a metodologia com registrar_metodologia."}
        except ValueError as e:
            return _erro(e)

    @srv.tool(description="Mostra um estudo: resumo visual e de áudio, timeline medida e confirmada, quadros, "
                          "metodologia, o que nasceu dele e o progresso real nas 10 etapas do Lab. completo=true traz "
                          "todos os planos e a fala.", annotations=LEITURA)
    def ver_estudo(estudo_id: int, completo: bool = False) -> dict:
        from lampworks import estudos

        try:
            return estudos.detalhes(estudo_id, completo)
        except ValueError as e:
            return _erro(e)

    @srv.tool(description="Lista os estudos de referência.", annotations=LEITURA)
    def listar_estudos() -> list[dict]:
        from lampworks import estudos

        return [{"id": e.id, "titulo": e.titulo, "nicho": e.nicho, "status": e.status, "molde_id": e.molde_id,
                 "producao_id": e.producao_id} for e in estudos.listar()]

    @srv.tool(description="Grava a timeline CONFIRMADA por você depois de olhar os quadros: [{inicio_s, fim_s, "
                          "elemento, tecnica, evidencia, confianca(alta|media|baixa)}]. Não invente o que não viu.",
              annotations=ESCRITA)
    def registrar_timeline(estudo_id: int, segmentos: list[dict]) -> dict:
        from lampworks import estudos

        try:
            return estudos.registrar_timeline(estudo_id, segmentos)
        except Exception as e:
            return _erro(e)

    @srv.tool(description="Reverse Engineering Agent: grava a metodologia reconstruída {resumo, tecnicas: [{nome, "
                          "onde, como_executar, capacidade, disponivel, ferramentas_pesquisadas}], narrativa, audio, "
                          "lacunas}. Técnicas sem capacidade validada viram lacunas a desenvolver.", annotations=ESCRITA)
    def registrar_metodologia(estudo_id: int, metodologia: dict) -> dict:
        from lampworks import estudos

        try:
            return estudos.registrar_metodologia(estudo_id, metodologia)
        except Exception as e:
            return _erro(e)

    @srv.tool(description="Liga ao estudo o que nasceu dele: molde_id, producao_id, skills, capacidades.",
              annotations=ESCRITA)
    def ligar_ao_estudo(estudo_id: int, molde_id: int | None = None, producao_id: int | None = None,
                        skills: list[str] | None = None, capacidades: list[str] | None = None) -> dict:
        from lampworks import estudos

        try:
            estudos.ligar(estudo_id, molde_id=molde_id, producao_id=producao_id, skills=skills, capacidades=capacidades)
            return {"ok": True, "progresso": estudos.detalhes(estudo_id)["progresso"]}
        except ValueError as e:
            return _erro(e)

    @srv.tool(description="O que o LampWorks sabe fazer: capacidades nativas e aprendidas, com status (pesquisando, "
                          "experimental, validada, reprovada). Consulte ANTES de planejar uma técnica.", annotations=LEITURA)
    def listar_capacidades(status: str = "") -> list[dict]:
        from lampworks import capacidades

        return [capacidades.para_dict(c) for c in capacidades.listar(status or None)]

    @srv.tool(description="Mostra uma capacidade, com o código do plugin e os testes.", annotations=LEITURA)
    def ver_capacidade(slug: str) -> dict:
        from lampworks import capacidades

        c = capacidades.obter(slug)
        return capacidades.para_dict(c, codigo=True) if c else {"erro": "Capacidade não encontrada."}

    @srv.tool(description="Skill Developer Agent: propõe uma capacidade nova (técnica que o LampWorks ainda não sabe). "
                          "codigo = arquivo capacidade.py com def quadro(t, duracao, largura, altura, params) -> imagem "
                          "RGBA do Pillow (ou def svg(...) -> SVG). Pode usar numpy, Pillow e math. Proibido: rede, "
                          "processos, apagar arquivos. Fica 'experimental' e NÃO roda até a pessoa aprovar o código.",
              annotations=ESCRITA)
    def propor_capacidade(slug: str, titulo: str, categoria: str, descricao: str, codigo: str,
                          parametros: dict | None = None, dependencias: list[str] | None = None,
                          limitacoes: str = "", fontes: list[dict] | None = None,
                          estudo_id: int | None = None) -> dict:
        from lampworks import capacidades, estudos

        try:
            r = capacidades.propor({"slug": slug, "titulo": titulo, "categoria": categoria, "descricao": descricao,
                                    "codigo": codigo, "parametros": parametros or {}, "dependencias": dependencias or [],
                                    "limitacoes": limitacoes, "fontes": fontes or []})
            if estudo_id:
                estudos.ligar(estudo_id, capacidades=[slug])
            return r
        except Exception as e:
            return _erro(e)

    @srv.tool(description="A PESSOA aprova o código de um plugin para ele rodar neste computador. Sem confirmado=true "
                          "devolve o código para você MOSTRAR à pessoa; só confirme se ela disser sim. Também dá para "
                          "aprovar na tela do Lab ou com 'lampworks capacidade aprovar'.", annotations=ESCRITA)
    def aprovar_capacidade(slug: str, confirmado: bool = False) -> dict:
        from lampworks import capacidades

        c = capacidades.obter(slug)
        if c is None or c.tipo != "plugin":
            return {"erro": "Capacidade não encontrada ou não é plugin."}
        if not confirmado:
            return _confirmar("aprovar código de plugin", slug=slug, codigo=capacidades.para_dict(c, True)["codigo"],
                              aviso="O código vai rodar neste computador (processo separado, sem as chaves do app).")
        return capacidades.aprovar(slug)

    @srv.tool(description="Teste real de uma capacidade: renderiza uma demo (MP4) e 4 quadros, mede se anima e se "
                          "aparece. Olhe os quadros antes de validar_capacidade.", annotations=ESCRITA)
    async def testar_capacidade(slug: str, parametros: dict | None = None) -> dict:
        from lampworks import capacidades

        try:
            return await anyio.to_thread.run_sync(lambda: capacidades.testar(slug, parametros))
        except (ValueError, PermissionError) as e:
            return _erro(e)

    @srv.tool(description="Depois de olhar a demo: aprovado=true valida a capacidade para produção (precisa de teste "
                          "real ok); false reprova. Cite o que viu em evidencias.", annotations=ESCRITA)
    def validar_capacidade(slug: str, aprovado: bool, nota: str, evidencias: list[str] | None = None) -> dict:
        from lampworks import capacidades

        try:
            return capacidades.validar(slug, aprovado, nota, evidencias)
        except ValueError as e:
            return _erro(e)

    @srv.tool(description="Cria uma Skill do Hermes a partir do que foi aprendido: {nome, objetivo, descricao, "
                          "ferramentas, dependencias, capacidades, instrucoes, parametros, exemplos (cenas), "
                          "limitacoes, tags}. Nasce 'rascunho'; testar_skill faz o teste real.", annotations=ESCRITA)
    def criar_skill(skill: dict, estudo_id: int | None = None) -> dict:
        from lampworks import aprendizado, estudos

        try:
            r = aprendizado.criar_skill(skill, origem=f"estudo {estudo_id}" if estudo_id else "agente")
            if estudo_id:
                estudos.ligar(estudo_id, skills=[r["nome"]])
            return r
        except Exception as e:
            return _erro(e)

    @srv.tool(description="Teste real de uma skill: roda as capacidades dela e monta a cena de exemplo. Se passar, "
                          "vira 'testada' e é instalada no Hermes.", annotations=ESCRITA)
    async def testar_skill(nome: str) -> dict:
        from lampworks import aprendizado

        try:
            return await anyio.to_thread.run_sync(lambda: aprendizado.testar_skill(nome))
        except ValueError as e:
            return _erro(e)

    @srv.tool(description="Skills aprendidas, com status, versão e quantas vezes foram usadas.", annotations=LEITURA)
    def listar_skills_aprendidas() -> list[dict]:
        from lampworks import aprendizado

        return aprendizado.listar_skills()

    @srv.tool(description="Production Research Agent: licença, versão, resumo e dependências de um pacote Python no "
                          "PyPI, para decidir antes de instalar.", annotations=LEITURA_WEB)
    def pesquisar_pacote(nome: str) -> dict:
        from lampworks import aprendizado

        try:
            return aprendizado.pesquisar_pacote(nome)
        except Exception as e:
            return _erro(e)

    @srv.tool(description="Instala um pacote Python numa pasta isolada do LampWorks (para plugins). Altera o "
                          "computador: sem confirmado=true devolve o pedido para a pessoa aprovar.", annotations=ESCRITA)
    async def instalar_ferramenta(nome: str, versao: str = "", confirmado: bool = False,
                                  estudo_id: int | None = None) -> dict:
        from lampworks import aprendizado

        if not confirmado:
            try:
                info = aprendizado.pesquisar_pacote(nome)
            except Exception as e:
                return _erro(e)
            return _confirmar("instalar pacote Python", pacote=info["nome"], versao=versao or info["versao"],
                              licenca=info["licenca"], resumo=info["resumo"])
        try:
            return await anyio.to_thread.run_sync(lambda: aprendizado.instalar_ferramenta(nome, versao, estudo_id))
        except Exception as e:
            return _erro(e)

    @srv.tool(description="Asset Acquisition Agent: baixa um asset com licença verificada (CC0, CC BY, CC BY-SA, OFL, "
                          "domínio público, MIT, Apache, Pexels/Pixabay/Unsplash). Recusa NC/ND/editorial e licença "
                          "desconhecida. tipo: imagem, modelo_3d, textura, fonte, som, musica, video. pagina = onde a "
                          "licença aparece. Nunca use material pirata nem remova marca d'água.", annotations=LEITURA_WEB)
    async def adquirir_recurso(nome: str, url: str, pagina: str, licenca: str, autor: str = "", atribuicao: str = "",
                               tipo: str = "asset", estudo_id: int | None = None) -> dict:
        from lampworks import aprendizado

        try:
            return await anyio.to_thread.run_sync(lambda: aprendizado.adquirir_recurso(
                {"nome": nome, "url": url, "pagina": pagina, "licenca": licenca, "autor": autor,
                 "atribuicao": atribuicao, "tipo": tipo}, estudo_id))
        except Exception as e:
            return _erro(e)

    @srv.tool(description="Inventário de assets e ferramentas adquiridos, com licença e atribuição.", annotations=LEITURA)
    def listar_recursos() -> list[dict]:
        from lampworks import aprendizado

        return aprendizado.listar_recursos()

    @srv.tool(description="Grava conhecimento persistente (vale para futuras sessões): tipo (referencia, tecnica, "
                          "metodologia_nicho, fato, licao, ferramenta, estilo, estrutura, asset, observacao), titulo, "
                          "conteudo, dados, fontes [{url, titulo, consultado_em, confiabilidade}], natureza (fato, "
                          "hipotese, medido), nicho, estilo, tags. Fato sem URL vira hipótese. Mesmo título = nova versão.",
              annotations=ESCRITA)
    def registrar_conhecimento(tipo: str, titulo: str, conteudo: str = "", dados: dict | None = None,
                               fontes: list[dict] | None = None, natureza: str = "fato", nicho: str = "",
                               estilo: str = "", tags: list[str] | None = None, origem: str = "") -> dict:
        from lampworks import conhecimento

        try:
            return conhecimento.registrar({"tipo": tipo, "titulo": titulo, "conteudo": conteudo, "dados": dados or {},
                                           "fontes": fontes or [], "natureza": natureza, "nicho": nicho,
                                           "estilo": estilo, "tags": tags or [], "origem": origem})
        except Exception as e:
            return _erro(e)

    @srv.tool(description="Busca no conhecimento do estúdio (texto completo, sem acento). Consulte ANTES de pesquisar "
                          "de novo, para não repetir pesquisa.", annotations=LEITURA)
    def buscar_conhecimento(consulta: str = "", tipo: str = "", nicho: str = "", limite: int = 20) -> list[dict]:
        from lampworks import conhecimento

        return conhecimento.buscar(consulta, tipo, nicho, limite)

    @srv.tool(description="Um item de conhecimento completo, com fontes e histórico de versões.", annotations=LEITURA)
    def ver_conhecimento(conhecimento_id: int) -> dict:
        from lampworks import conhecimento

        return conhecimento.obter(conhecimento_id) or {"erro": "Não encontrado."}

    @srv.tool(description="Niche Analyst: metodologia de produção de um nicho (terror, história, engenharia, "
                          "curiosidades, entretenimento...) = base geral + o que foi aprendido e registrado.",
              annotations=LEITURA)
    def metodologia_do_nicho(nicho: str) -> dict:
        from lampworks import conhecimento

        return conhecimento.metodologia_do_nicho(nicho)

    @srv.tool(description="Trend Intelligence Agent: registra uma observação datada de tendência, com evidências "
                          "(URLs). Várias observações em dias diferentes fortalecem a tendência.", annotations=ESCRITA)
    def registrar_tendencia(nome: str, descricao: str = "", nicho: str = "", evidencias: list[str] | None = None,
                            nota: str = "", metricas: dict | None = None) -> dict:
        from lampworks import conhecimento

        return conhecimento.registrar_tendencia(nome, descricao, nicho, evidencias, nota, metricas)

    @srv.tool(description="Tendências acompanhadas: primeira e última observação, força da evidência, status e "
                          "demonstrações.", annotations=LEITURA)
    def relatorio_tendencias(nicho: str = "") -> dict:
        from lampworks import conhecimento

        return conhecimento.relatorio_tendencias(nicho)

    @srv.tool(description="Muda o status de uma tendência (observada, em_teste, validada, descartada). Validar exige "
                          "uma demonstração produzida (demo).", annotations=ESCRITA)
    def mudar_tendencia(tendencia_id: int, status: str, capacidade: str = "", molde_id: int | None = None,
                        demo: str = "") -> dict:
        from lampworks import conhecimento

        try:
            return conhecimento.mudar_tendencia(tendencia_id, status, capacidade, molde_id, demo)
        except ValueError as e:
            return _erro(e)

    @srv.tool(description="Propõe mudar um Molde aprovado (ex.: por uma tendência). Nada muda até a pessoa aprovar "
                          "no Lab.", annotations=ESCRITA)
    def propor_mudanca_molde(molde_id: int, campos: dict, motivo: str, evidencias: list[str] | None = None) -> dict:
        from lampworks import aprendizado

        try:
            return aprendizado.propor_molde(molde_id, campos, motivo, evidencias)
        except ValueError as e:
            return _erro(e)

    @srv.tool(description="Reference-lock: decompõe o vídeo produzido do mesmo jeito que a referência e compara "
                          "ritmo, transições, câmera, movimento, cor, luz, texto, áudio. Devolve nota medida por "
                          "dimensão, maiores diferenças com como aproximar e imagem lado a lado.", annotations=ESCRITA)
    async def comparar_com_referencia(video_id: int, estudo_id: int) -> dict:
        from lampworks import qualidade

        try:
            return await anyio.to_thread.run_sync(lambda: qualidade.comparar(video_id, estudo_id))
        except ValueError as e:
            return _erro(e)

    @srv.tool(description="Notas técnicas automáticas (0-10) por dimensão, tiradas da checagem real do vídeo.",
              annotations=LEITURA)
    def qa_tecnico(video_id: int) -> dict:
        from lampworks import qualidade

        try:
            return qualidade.qa_tecnico(video_id)
        except ValueError as e:
            return _erro(e)

    @srv.tool(description="Quality Control Agent: avaliação por dimensão (notas 0-10 em direcao_de_arte, animacao, "
                          "naturalidade_dos_movimentos, modelos_3d, composicao, iluminacao, texturas, continuidade, "
                          "edicao, sincronia_musical, sound_design, narrativa, acabamento, integridade_tecnica). "
                          "problemas: [{problema, cena, dimensao, causa, tipo(limitacao_tecnica|limitacao_do_modelo|"
                          "direcao_criativa)}]. Exige evidências (quadros/medidas que você conferiu).", annotations=ESCRITA)
    def avaliar_por_dimensao(video_id: int, notas: dict, aprovado: bool, problemas: list[dict] | None = None,
                             evidencias: list[str] | None = None) -> dict:
        from lampworks import qualidade

        try:
            return qualidade.avaliar(video_id, notas, aprovado, problemas or [], evidencias or [])
        except ValueError as e:
            return _erro(e)

    # ================= HyperFrames 100% local (sem login) =================

    def _hf(fn):
        from lampworks import hyperframes

        try:
            return fn(hyperframes)
        except hyperframes.ErroHyperFrames as e:
            return {"erro": str(e)}
        except ValueError as e:
            return {"erro": str(e)}

    @srv.tool(description="HyperFrames LOCAL (HTML → MP4, sem conta da HeyGen): o que está instalado (Node, HyperFrames, "
                          "GSAP local, Chrome, FFmpeg), o que falta e os comandos bloqueados (login, nuvem, telemetria).",
              annotations=LEITURA)
    def hyperframes_status() -> dict:
        return _hf(lambda h: h.status())

    @srv.tool(description="Guia para escrever composições HyperFrames no modo local: contrato do HTML, regras sem internet "
                          "e o fluxo. Leia antes de escrever o primeiro projeto.", annotations=LEITURA)
    def hyperframes_guia() -> dict:
        return _hf(lambda h: h.GUIA)

    @srv.tool(description="Instala o HyperFrames e o GSAP (versões fixas, do npm, sem conta) numa pasta do LampWorks. "
                          "Baixa da internet e muda o computador: sem confirmado=true devolve o pedido para a pessoa aprovar.",
              annotations=ESCRITA)
    async def hyperframes_instalar(confirmado: bool = False) -> dict:
        from lampworks import hyperframes

        if not confirmado:
            return _confirmar("instalar HyperFrames local", pacotes=[f"hyperframes@{hyperframes.VERSAO_HYPERFRAMES} (Apache-2.0)",
                                                                       f"gsap@{hyperframes.VERSAO_GSAP} (licença gratuita da GSAP)"],
                              origem="registro do npm", conta="nenhuma", pasta=str(hyperframes.pasta_ferramenta()))
        return await anyio.to_thread.run_sync(lambda: _hf(lambda h: h.instalar()))

    @srv.tool(description="Cria um projeto HyperFrames local (pasta com GSAP e fontes locais). nome: letras minúsculas, "
                          "números e hífen. largura/altura: 1920x1080 (horizontal) ou 1080x1920 (vertical).", annotations=ESCRITA)
    def hyperframes_criar_projeto(projeto: str, largura: int = 1920, altura: int = 1080) -> dict:
        return _hf(lambda h: h.criar_projeto(projeto, largura, altura))

    @srv.tool(description="Escreve um arquivo do projeto: index.html, compositions/<cena>.html ou assets/<arquivo> (texto). "
                          "O LampWorks troca o GSAP de CDN pelo local e recusa qualquer coisa que buscaria a internet.",
              annotations=ESCRITA)
    def hyperframes_escrever_arquivo(projeto: str, caminho: str, conteudo: str) -> dict:
        return _hf(lambda h: h.escrever_arquivo(projeto, caminho, conteudo))

    @srv.tool(description="Copia um arquivo local (imagem, vídeo, áudio, fonte) para assets/ do projeto.", annotations=ESCRITA)
    def hyperframes_copiar_midia(projeto: str, origem: str, nome: str) -> dict:
        return _hf(lambda h: h.copiar_midia(projeto, origem, nome))

    @srv.tool(description="Narração grátis feita pelo LampWorks (Piper offline ou Edge) em assets/audio/<nome>.wav, com "
                          "duração e o tempo de cada palavra (para legendas sincronizadas).", annotations=ESCRITA)
    async def hyperframes_narracao(projeto: str, nome: str, texto: str, provedor: str = "piper",
                                   velocidade: float = 1.0, idioma: str = "pt") -> dict:
        return await anyio.to_thread.run_sync(
            lambda: _hf(lambda h: h.narracao(projeto, nome, texto, provedor, velocidade, idioma)))

    @srv.tool(description="Trilha original sintetizada pelo LampWorks (sem direitos autorais) em assets/audio/. clima: "
                          "épica, tensa, misteriosa, animada, calma (ou uma frase).", annotations=ESCRITA)
    async def hyperframes_trilha(projeto: str, nome: str, clima: str, duracao_s: float) -> dict:
        return await anyio.to_thread.run_sync(lambda: _hf(lambda h: h.trilha(projeto, nome, clima, duracao_s)))

    @srv.tool(description="Efeito sonoro sintetizado (whoosh, impacto, clique, mecanico, sino, vapor, subida, brilho) em "
                          "assets/audio/sfx-<nome>.", annotations=ESCRITA)
    def hyperframes_efeito(projeto: str, nome: str) -> dict:
        return _hf(lambda h: h.efeito_sonoro(projeto, nome))

    @srv.tool(description="Confere o projeto (lint + checagem no Chrome local: layout, contraste, trechos parados). "
                          "Corrija os erros antes de renderizar.", annotations=ESCRITA)
    async def hyperframes_verificar(projeto: str) -> dict:
        return await anyio.to_thread.run_sync(lambda: _hf(lambda h: h.verificar(projeto)))

    @srv.tool(description="Tira fotos de quadros do vídeo (tempos em segundos, ou N quadros espalhados) e uma folha "
                          "de contato. OLHE antes de renderizar.", annotations=ESCRITA)
    async def hyperframes_quadros(projeto: str, tempos: list[float] | None = None, quantidade: int = 6) -> dict:
        return await anyio.to_thread.run_sync(lambda: _hf(lambda h: h.quadros(projeto, tempos, quantidade)))

    @srv.tool(description="Liga (ou para, com parar=true) a prévia local do HyperFrames em http://127.0.0.1:<porta>, "
                          "sem abrir navegador e sem conta.", annotations=ESCRITA)
    def hyperframes_preview(projeto: str, porta: int = 3002, parar: bool = False) -> dict:
        return _hf(lambda h: h.preview(projeto, porta, parar))

    @srv.tool(description="Renderiza o projeto em MP4 neste computador (Chrome sem tela + FFmpeg). Sem nuvem, sem conta, "
                          "sem créditos. qualidade: draft, standard, high. fps: 24, 25, 30, 60.", annotations=ESCRITA)
    async def hyperframes_renderizar(projeto: str, qualidade: str = "standard", fps: int = 30) -> dict:
        return await anyio.to_thread.run_sync(lambda: _hf(lambda h: h.renderizar(projeto, qualidade, fps)))

    # ---------- 4.2: recorte, rotoscopia, cor medida, receitas e estilo próprio ----------

    def _r(fn):
        from lampworks import receitas, recorte

        try:
            return fn()
        except (ValueError, recorte.ErroRecorte, FileNotFoundError) as e:
            return {"erro": str(e)}

    @srv.tool(description="Recorta o assunto de uma imagem (tira o fundo) com um modelo local (U²-Net, sem internet). "
                          "Devolve um PNG com transparência para usar como camada 'imagem' ou no HyperFrames. "
                          "dureza 0..1: borda mais firme. Use só imagens com licença.", annotations=ESCRITA)
    async def recortar_imagem(arquivo: str, destino: str = "", dureza: float = 0.5) -> dict:
        from lampworks import recorte

        return await anyio.to_thread.run_sync(lambda: _r(lambda: recorte.recortar_imagem(
            Path(arquivo), Path(destino) if destino else None, dureza)))

    @srv.tool(description="Rotoscopia: recorta o assunto quadro a quadro de um vídeo e gera um WebM com transparência "
                          "(+ máscara em MP4). suavidade 0..0,9 tira o tremido da borda sem deixar rastro. Use com a camada "
                          "'video' do motor 2D ou <video> no HyperFrames. Só vídeos com licença.", annotations=ESCRITA)
    async def rotoscopia_video(arquivo: str, destino: str = "", suavidade: float = 0.6, dureza: float = 0.5,
                               largura_max: int = 1280) -> dict:
        from lampworks import recorte

        return await anyio.to_thread.run_sync(lambda: _r(lambda: recorte.rotoscopia(
            Path(arquivo), Path(destino) if destino else None, suavidade, dureza, largura_max)))

    @srv.tool(description="Chroma key (fundo verde ou azul) → WebM com transparência. cor em hex 0xRRGGBB.",
              annotations=ESCRITA)
    async def chroma_key(arquivo: str, destino: str, cor: str = "0x00FF00", similaridade: float = 0.18,
                         mistura: float = 0.08) -> dict:
        from lampworks import recorte

        return await anyio.to_thread.run_sync(lambda: _r(lambda: recorte.chroma(
            Path(arquivo), Path(destino), cor, similaridade, mistura)))

    @srv.tool(description="Mede a cor de vídeos (luz, contraste, saturação, temperatura) e, com 'alvo', devolve o filtro "
                          "que leva o vídeo até a cor alvo (look 'medido' do Molde faz isso sozinho no render).",
              annotations=LEITURA)
    async def medir_cor(arquivos: list[str], alvo: dict | None = None) -> dict:
        from lampworks import cor

        def fazer():
            medido = cor.medir_videos([Path(a) for a in arquivos])
            saida = {"medido": medido}
            if alvo:
                saida.update(alvo=cor.alvo_valido(alvo), filtro=cor.filtro_para(medido, alvo) or "nenhum",
                             distancia=cor.distancia(medido, cor.alvo_valido(alvo)))
            return saida

        return await anyio.to_thread.run_sync(lambda: _r(fazer))

    @srv.tool(description="Salva a RECEITA de um estudo pronto: cada passo (medida → decisão → campo do Molde) para "
                          "refazer o estilo em qualquer ideia. Grava JSON e Markdown na pasta receitas.",
              annotations=ESCRITA)
    def receita_de_estudo(estudo_id: int, nome: str = "") -> dict:
        from lampworks import receitas

        return _r(lambda: receitas.receita_de_estudo(estudo_id, nome))

    @srv.tool(description="Lista as receitas salvas (aprendidas e próprias).", annotations=LEITURA)
    def listar_receitas() -> list[dict]:
        from lampworks import receitas

        return receitas.listar()

    @srv.tool(description="Lê uma receita inteira (passos, medidas, campos do Molde).", annotations=LEITURA)
    def ver_receita(slug: str) -> dict:
        from lampworks import receitas

        return _r(lambda: receitas.obter(slug))

    @srv.tool(description="Propõe aplicar uma receita num Molde existente (vira proposta; aprove com decidir_proposta).",
              annotations=ESCRITA)
    def aplicar_receita(slug: str, molde_id: int) -> dict:
        from lampworks import receitas

        return _r(lambda: receitas.aplicar(slug, molde_id))

    @srv.tool(description="Cria um Molde novo a partir de uma receita (nasce não aprovado até a pessoa ver).",
              annotations=ESCRITA)
    def molde_de_receita(slug: str, nome_canal: str, nicho: str = "", formato: str = "short",
                         duracao_alvo_s: int = 45) -> dict:
        from lampworks import receitas

        return _r(lambda: receitas.molde_de_receita(slug, nome_canal, nicho, formato, duracao_alvo_s))

    @srv.tool(description="Cria um ESTILO PRÓPRIO a partir de receitas: mistura e desloca ritmo, aceleração, cor e "
                          "paleta, registra cada decisão e recusa se ficar perto demais de uma referência. "
                          "semente refaz igual; ousadia 0,1..1.", annotations=ESCRITA)
    def criar_estilo_proprio(receitas_base: list[str], nome: str = "", semente: int | None = None,
                             ousadia: float = 0.4) -> dict:
        from lampworks import receitas

        return _r(lambda: receitas.estilo_proprio(receitas_base, nome, semente, ousadia))

    @srv.tool(description="Sorteia uma pauta (tema, ângulo e estrutura) de um banco local. Depois escreva o roteiro e "
                          "chame avaliar_roteiro.", annotations=LEITURA)
    def sortear_pauta(semente: int | None = None, nicho: str = "", formato: str = "short") -> dict:
        from lampworks import receitas

        return receitas.sortear_pauta(semente, nicho, formato)

    @srv.tool(description="Avalia um roteiro (mesmo formato de produzir_com_roteiro) numa rubrica de 100 pontos: gancho, "
                          "frases, duração, variedade visual, fidelidade ao estilo, segurança, fecho e originalidade. "
                          "Aprova sozinho com nota >= 70 e sem bloqueio; senão devolve o que consertar.",
              annotations=LEITURA)
    def avaliar_roteiro(roteiro: dict, duracao_alvo_s: int = 45, receita: str = "", molde_id: int | None = None,
                        texto_referencia: str = "") -> dict:
        from lampworks import moldes, receitas

        def fazer():
            proibidas = []
            alvo = duracao_alvo_s
            if molde_id is not None:
                m = moldes.obter(molde_id)
                if m is None:
                    raise ValueError("Molde não encontrado.")
                d = moldes.dados_de(m)
                proibidas, alvo = d.palavras_proibidas, d.duracao_alvo_s
            return receitas.avaliar_roteiro(roteiro, alvo, proibidas, receita, texto_referencia)

        try:
            return _r(fazer)
        except Exception as e:  # roteiro fora do formato
            return {"erro": f"roteiro inválido: {e}"[:1500]}

    # ---------- 5.0: roteiro de edição, reverse-engineer-video, QA do vídeo pronto, skills ----------

    def _pasta_do_video(video_id: int) -> Path:
        from lampworks import producao

        p = producao.obter(video_id)
        if p is None or not p.pasta:
            raise ValueError("Vídeo não encontrado.")
        return Path(p.pasta)

    @srv.tool(description="Roteiro de edição de um vídeo (linha do tempo do editor com tempos reais): plano, câmera e "
                          "curva, transição, texto, som, cor e o porquê de cada momento, mais a validação.",
              annotations=LEITURA)
    def ver_roteiro_edicao(video_id: int) -> dict:
        try:
            pasta = _pasta_do_video(video_id)
        except ValueError as e:
            return {"erro": str(e)}
        arq = pasta / "edicao.json"
        if not arq.exists():
            return {"erro": "Ainda não tem roteiro de edição (a etapa Edição vem depois de Voz e Tempos)."}
        dado = json.loads(arq.read_text(encoding="utf-8"))
        return {**dado, "tabela": (pasta / "edicao.md").read_text(encoding="utf-8") if (pasta / "edicao.md").exists()
                else ""}

    @srv.tool(description="reverse-engineer-video: mede a ESTRUTURA DE EDIÇÃO de um estudo pronto (pulso, gancho, "
                          "mapa de batidas plano a plano, transições, câmera e curva, texto, som nos cortes, cor) e "
                          "grava a ficha. Copie a estrutura; história, falas, imagens e música são novas.",
              annotations=ESCRITA)
    async def estrutura_de_edicao(estudo_id: int) -> dict:
        from lampworks import engenharia_edicao

        def fazer():
            e = engenharia_edicao.estrutura(estudo_id)
            return {**{k: v for k, v in e.items() if k != "planos"}, "ficha": engenharia_edicao.ficha_md(e)}

        try:
            return await anyio.to_thread.run_sync(fazer)
        except ValueError as e:
            return {"erro": str(e)}

    @srv.tool(description="Os slots da estrutura de edição de uma referência esticados para a duração do vídeo novo: "
                          "o roteiro de edição novo segue estes slots (papel, tempo, transição, câmera, texto).",
              annotations=LEITURA)
    def estrutura_para_roteiro(estudo_id: int, duracao_alvo_s: float) -> dict:
        from lampworks import engenharia_edicao

        try:
            return {"slots": engenharia_edicao.estrutura_para(estudo_id, duracao_alvo_s),
                    "metas_do_editor": engenharia_edicao.alvo_do_estudo(estudo_id, "short" if duracao_alvo_s <= 60
                                                                        else "longo").model_dump()}
        except ValueError as e:
            return {"erro": str(e)}

    @srv.tool(description="QA do vídeo pronto (olha o vídeo, não o texto): hyperframes check, trecho parado, quadro "
                          "preto, quadro 0, volume, pico, comparação com a referência e 3 folhas para OLHAR (momentos, "
                          "cortes, celular 360 px). Notas P0 (reprova) / P1 / P2. Abra as folhas com a ferramenta de "
                          "imagem antes de aprovar.", annotations=LEITURA)
    async def qa_do_video(video_id: int, estudo_id: int | None = None) -> dict:
        from lampworks import moldes, producao, qa_video

        try:
            pasta = _pasta_do_video(video_id)
        except ValueError as e:
            return {"erro": str(e)}
        p = producao.obter(video_id)
        dados = moldes.dados_de(moldes.obter(p.molde_id))
        eid = estudo_id or dados.producao.referencia_estudo_id
        return await anyio.to_thread.run_sync(lambda: qa_video.avaliar(pasta, dados.formato, eid))

    @srv.tool(description="Crítico cego: monta pares (quadro da referência x quadro nosso, ordem sorteada) e devolve o "
                          "prompt do juiz. Use um agente de contexto limpo como juiz; depois registrar_critica.",
              annotations=ESCRITA)
    async def critica_cega(video_id: int, estudo_id: int, pares: int = 6) -> dict:
        from lampworks import qa_video

        try:
            pasta = _pasta_do_video(video_id)
            return await anyio.to_thread.run_sync(lambda: qa_video.critica_cega(pasta, video_id, estudo_id,
                                                                                 max(3, min(10, pares))))
        except ValueError as e:
            return {"erro": str(e)}

    @srv.tool(description="Registra o veredito do juiz (notas 0–10 por eixo, legível, consertos). Devolve PASSA "
                          "(média >= 7, nenhum eixo < 5), CONSERTAR ou PARAR.", annotations=ESCRITA)
    def registrar_critica(video_id: int, avaliacao: dict) -> dict:
        from lampworks import qa_video

        try:
            return qa_video.registrar_critica(_pasta_do_video(video_id), avaliacao)
        except (ValueError, KeyError) as e:
            return {"erro": f"avaliação inválida: {e}"}

    @srv.tool(description="COPIAR TUDO de uma referência estudada: cria um Molde com duração, formato, paleta, cor medida, "
                          "ritmo, transições, câmera e curva, texto e reference-lock (o roteiro de edição segue a "
                          "referência plano a plano). Falas, imagens e música do vídeo novo são novas.",
              annotations=ESCRITA)
    def molde_que_copia(estudo_id: int, nome_canal: str, nicho: str = "") -> dict:
        from lampworks import engenharia_edicao

        try:
            return engenharia_edicao.molde_que_copia(estudo_id, nome_canal, nicho)
        except ValueError as e:
            return {"erro": str(e)}

    @srv.tool(description="Pesquisa mídia com licença em várias fontes (Openverse, Wikimedia Commons, NASA, The Met, "
                          "Pexels, Pixabay): tipo imagem, video (inserts/B-roll) ou audio (efeitos). Só licenças que "
                          "permitem uso no canal; o crédito vem pronto.", annotations=LEITURA)
    async def buscar_midia(consulta: str, tipo: str = "imagem", vertical: bool | None = None, por_fonte: int = 6) -> dict:
        from lampworks import midia_busca

        try:
            return await anyio.to_thread.run_sync(lambda: midia_busca.buscar(consulta, tipo, None, por_fonte, vertical))
        except midia_busca.ErroBusca as e:
            return {"erro": str(e)}

    @srv.tool(description="Baixa um resultado de buscar_midia (passe o item inteiro). Devolve o caminho do arquivo para "
                          "usar em cenas[].imagem, camadas imagem/video ou recortar_imagem; o crédito vai sozinho para "
                          "a descrição do vídeo.", annotations=ESCRITA)
    async def baixar_midia(item: dict) -> dict:
        from lampworks import midia_busca

        try:
            return await anyio.to_thread.run_sync(lambda: midia_busca.baixar(item))
        except Exception as e:
            return {"erro": f"{type(e).__name__}: {str(e)[:300]}"}

    @srv.tool(description="Navegador do LampWorks (Chrome embutido, sem login): abre uma página e devolve uma captura "
                          "de tela e o texto, para pesquisar referências, estilos e fatos. A captura é só para VER: "
                          "não use imagem de site no vídeo sem licença.", annotations=LEITURA)
    async def navegador_ver(url: str, largura: int = 1280, altura: int = 2000) -> dict:
        from lampworks import navegador

        try:
            return await anyio.to_thread.run_sync(lambda: navegador.ver(url, largura, altura))
        except navegador.ErroNavegador as e:
            return {"erro": str(e)}

    @srv.tool(description="Skills profissionais de produção do LampWorks (embutidas e do catálogo): o que cada uma "
                          "faz, de onde vem e a licença.", annotations=LEITURA)
    def skills_de_producao() -> dict:
        from lampworks import skills_catalogo

        return skills_catalogo.listar()

    @srv.tool(description="Garante as skills que o projeto precisa (pelo tipo: explicativo, short, referência, dados, "
                          "personagem...): instala no Hermes as embutidas e baixa do catálogo (versão fixa, licença "
                          "conferida) as que faltarem.", annotations=ESCRITA)
    async def preparar_skills(tipo_projeto: str = "short", com_referencia: bool = False) -> dict:
        from lampworks import skills_catalogo

        return await anyio.to_thread.run_sync(lambda: skills_catalogo.preparar(tipo_projeto, com_referencia))

    # ---------- 5.2: caçada em frase, fila de produção, anotações, molde em texto, vendas ----------

    @srv.tool(description="Caça ideias com um pedido em frase, como a pessoa escreveria: \"caça 15 ideias do nicho "
                          "saúde e cuidado de gatos em inglês com outlier alto\" ou \"10 ideias de gatos em português de "
                          "canais de até 5 mil inscritos\". Entende quantidade, nicho, idioma, outlier, inscritos, "
                          "formato e idade. Roda em segundo plano: acompanhe com ver_cacada. Gasta cota do YouTube.",
              annotations=LEITURA_WEB)
    def cacar_em_frase(pedido: str) -> dict:
        from lampworks import cacada

        try:
            c = cacada.pedir(pedido)
        except ValueError as e:
            return {"erro": str(e)}
        return {"cacada": cacada.progresso(c), "filtros_entendidos": json.loads(c.filtros),
                "depois": "Chame ver_cacada(id) até estado 'pronta'."}

    @srv.tool(description="Estado e resultado de uma caçada (etapas 1–5 e os vídeos, do maior outlier).",
              annotations=LEITURA)
    def ver_cacada(cacada_id: int) -> dict:
        from lampworks import cacada

        c = cacada.obter(cacada_id)
        if c is None:
            return {"erro": "Caçada não encontrada."}
        return {"cacada": cacada.progresso(c), "videos": cacada.videos(c) if c.estado == "pronta" else []}

    @srv.tool(description="Põe um vídeo de uma caçada na aba Upload > Produção (o 'Adicionar à fila' da página). "
                          "molde_id opcional já escolhe o molde.", annotations=ESCRITA)
    def adicionar_a_fila(video_id: str, molde_id: int | None = None) -> dict:
        from lampworks import central

        try:
            it = central.adicionar(video_id)
            if molde_id is not None:
                it = central.escolher_molde(it.id, molde_id)
        except ValueError as e:
            return {"erro": str(e)}
        return {"item_id": it.id, "estado": it.estado}

    @srv.tool(description="Os vídeos que a pessoa mandou produzir (botão 'Produzir tudo'). Para cada item: molde em "
                          "texto (nicho, objetivo, estilo da edição, estilo da thumb, produto, observações), o vídeo "
                          "original e a ideia_id. Para cada um: instrucoes_roteiro(molde_id, ideia_id=...) → roteiro "
                          "NOVO + roteiro de edição + metadados → produzir_item(item_id, roteiro, metadados).",
              annotations=LEITURA)
    def fila_de_producao() -> dict:
        from lampworks import central

        p = central.pendentes()
        return {"itens": p, "total": len(p),
                "regra": ("Modelar = mesma estrutura, tema e tipo de gancho do original; roteiro, falas, fatos, título "
                          "e arte NOVOS (nunca tradução do roteiro de outra pessoa). Thumbnail no ESTILO descrito, "
                          "arte própria.")}

    @srv.tool(description="Produz um item da fila (aba Upload > Produção) com o roteiro e os metadados que você "
                          "escreveu. O item passa para 'Produzindo' e, pronto, aparece na Fila de Upload.",
              annotations=ESCRITA)
    def produzir_item(item_id: int, roteiro: dict, metadados: dict | None = None) -> dict:
        from lampworks import central
        from lampworks.db import ItemProducao, sessao

        with sessao() as s:
            it = s.get(ItemProducao, item_id)
        if it is None or it.estado == "removido":
            return {"erro": "Item não encontrado."}
        if it.estado not in ("aguardando_hermes", "pronto", "erro") or not it.molde_id:
            return {"erro": f"O item está em '{it.estado}'."}
        if it.ideia_id is None:
            it = central.produzir(item_id)
        r = produzir_com_roteiro(it.molde_id, roteiro, metadados, ideia_id=it.ideia_id)
        if "erro" in r:
            return r
        central.vincular(item_id, r["video"]["id"])
        return {**r, "item_id": item_id}

    @srv.tool(description="Preenche o molde em texto livre (o que aparece na aba Moldes): nicho, objetivo, "
                          "estilo_edicao_texto, estilo_thumb, produto, produto_preco, link_afiliado, "
                          "anuncio_produto ('3:00' ou vazio), observacoes, icone (emoji), cor (#RRGGBB). Sem molde_id, "
                          "cria um molde novo com nome_canal.", annotations=ESCRITA)
    def salvar_molde_livre(campos: dict, molde_id: int | None = None, nome_canal: str = "") -> dict:
        from pydantic import ValidationError

        from lampworks import moldes, vendas

        permitidos = {"nicho", "objetivo", "estilo_edicao_texto", "estilo_thumb", "produto", "produto_preco",
                      "link_afiliado", "observacoes", "icone", "cor", "idioma", "formato", "duracao_alvo_s",
                      "clima_musica", "tom_voz", "publico"}
        limpo = {k: v for k, v in (campos or {}).items() if k in permitidos}
        if "anuncio_produto" in (campos or {}):
            limpo["anuncio_produto_s"] = moldes._minutos(str(campos["anuncio_produto"]))
        try:
            if molde_id is None:
                if not nome_canal:
                    return {"erro": "Informe nome_canal para criar um molde."}
                m = moldes.criar(moldes.mesclar_campos(moldes.padrao(nome_canal[:80]), limpo), "criado pelo Hermes")
            else:
                if moldes.obter(molde_id) is None:
                    return {"erro": "Molde não encontrado."}
                m = moldes.atualizar_campos(molde_id, limpo)
        except ValidationError as e:
            return {"erro": "; ".join(moldes.erros_legiveis(e))}
        vendas.religar()
        return {"molde_id": m.id, "campos_ignorados": sorted(set(campos or {}) - permitidos - {"anuncio_produto"})}

    @srv.tool(description="Captura a página de vendas do produto do molde (link_afiliado) no navegador embutido e "
                          "guarda como imagem para as cenas do anúncio (cenas[].imagem). É a página da própria pessoa.",
              annotations=LEITURA_WEB)
    async def capturar_pagina_produto(molde_id: int) -> dict:
        import shutil

        from lampworks import moldes, navegador
        from lampworks.config import pasta_dados

        m = moldes.obter(molde_id)
        if m is None:
            return {"erro": "Molde não encontrado."}
        d = moldes.dados_de(m)
        if not d.link_afiliado:
            return {"erro": "O molde não tem link da página de vendas."}
        try:
            r = await anyio.to_thread.run_sync(lambda: navegador.ver(d.link_afiliado, 1080, 1920))
        except navegador.ErroNavegador as e:
            return {"erro": str(e)}
        origem = r.get("captura") or r.get("png") or r.get("arquivo")
        if not origem:
            return {"erro": "A página não gerou captura."}
        destino = pasta_dados() / "midia" / "produto" / f"molde-{molde_id}.png"
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(origem, destino)
        destino.with_suffix(".json").write_text(json.dumps({
            "fonte": "página do próprio produto", "url": d.link_afiliado, "licenca": "proprio",
            "credito": ""}, ensure_ascii=False), encoding="utf-8")
        return {"imagem": str(destino), "titulo": r.get("titulo", ""), "texto": (r.get("texto") or "")[:3000]}

    @srv.tool(description="Anotações da aba Ideias: lista as divisões e ideias, ou adiciona uma ideia (texto) e/ou uma "
                          "divisão nova (nome e cor).", annotations=ESCRITA)
    def anotacoes_ideias(texto: str = "", divisao: str = "", cor: str = "") -> dict:
        from lampworks import anotacoes

        did = None
        if divisao:
            existente = next((g for g in anotacoes.tudo() if g["id"] and g["nome"].lower() == divisao.lower()), None)
            did = existente["id"] if existente else anotacoes.nova_divisao(divisao, cor).id
        if texto:
            anotacoes.adicionar(texto, did)
        return {"divisoes": [{"id": g["id"], "nome": g["nome"] or "(sem divisão)", "cor": g["cor"],
                              "ideias": [n["texto"] for n in g["notas"]]} for g in anotacoes.tudo()]}

    @srv.tool(description="Importa as vendas da Kiwify (chaves no .env) para o Painel; cada venda vai para o canal "
                          "cujo molde vende aquele produto.", annotations=LEITURA_WEB)
    def importar_vendas(dias: int = 90) -> dict:
        from lampworks import vendas

        try:
            return vendas.importar_kiwify(max(1, min(dias, 365)))
        except vendas.ErroVendas as e:
            return {"erro": str(e)}

    @srv.tool(description="O Painel: totais de 28 e 7 dias (AdSense + vendas) e um cartão por canal no período "
                          "(7, 28, 30, 90 ou 365 dias, ou mes=AAAA-MM).", annotations=LEITURA)
    def painel_canais(periodo: str = "28", mes: str = "") -> dict:
        from lampworks import painel

        r = painel.periodo(periodo, mes or None)
        for c in r["cartoes"]:
            c.pop("serie", None)
        return r

    # ---------- 6.0: motores reais, direção visual, projeto audiovisual e QA visual ----------

    @srv.tool(description="Instala um motor externo (filmcraft, effectcraft ou anicraft) na pasta do LampWorks: "
                          "versão fixa, baixada da release oficial e conferida por SHA-256. AÇÃO NO COMPUTADOR: "
                          "sem confirmado=true devolve o pedido (tamanho, versão, URL); mostre à pessoa e só chame "
                          "de novo com confirmado=true depois do 'sim' dela.", annotations=PUBLICO)
    async def instalar_motor(motor: str, confirmado: bool = False) -> dict:
        from lampworks import motores

        try:
            pedido = motores.instalar_motor_externo(motor, confirmar=False)
            if not confirmado:
                return _confirmar("instalar_motor", **pedido)
            return await anyio.to_thread.run_sync(lambda: motores.instalar_motor_externo(motor, confirmar=True))
        except Exception as e:
            return {"erro": str(e)}

    @srv.tool(description="Cria um projeto audiovisual vazio (6.0). As cenas entram depois com dirigir_cena ou "
                          "de uma vez com projeto_de_roteiro.", annotations=ESCRITA)
    def criar_projeto_audiovisual(titulo: str, formato: str = "longo", fps: int = 30,
                                  largura: int | None = None, altura: int | None = None) -> dict:
        from lampworks import projeto

        try:
            return projeto.criar(titulo, formato=formato, fps=fps, largura=largura, altura=altura).resumo()
        except Exception as e:
            return {"erro": str(e)}

    @srv.tool(description="Lista os projetos audiovisuais (6.0) com cenas, versões, notas do QA e montagem.",
              annotations=LEITURA)
    def listar_projetos() -> dict:
        from lampworks import projeto

        return {"projetos": [p.resumo() for p in projeto.listar()]}

    @srv.tool(description="Mostra um projeto audiovisual: resumo, ficha de cada cena, histórico de versões e erros.",
              annotations=LEITURA)
    def ver_projeto(projeto_id: str) -> dict:
        from lampworks import projeto

        try:
            p = projeto.exigir(projeto_id)
        except Exception as e:
            return {"erro": str(e)}
        r = p.resumo()
        for c in r["cenas"]:
            c["ficha"] = p.ficha(c["n"])
            c["historico"] = p.versoes(c["n"])
        return r

    @srv.tool(description="Cria um projeto audiovisual a partir de um roteiro (mesmo formato de produzir_com_roteiro): "
                          "cada cena vira uma ficha de direção visual (cenas[].direcao quando presente; senão uma "
                          "sugestão a partir do visual). Depois revise com dirigir_cena e produza com produzir_cena.",
              annotations=ESCRITA)
    def projeto_de_roteiro(roteiro: dict, titulo: str = "", formato: str = "longo", fps: int = 30) -> dict:
        from lampworks import producao_projeto

        try:
            return producao_projeto.projeto_de_roteiro(roteiro, titulo=titulo, formato=formato, fps=fps)
        except Exception as e:
            return {"erro": str(e)}

    @srv.tool(description="Salva a ficha de direção visual de uma cena: objetivo, o_que_ver, linguagem (arquivo, "
                          "reconstrucao_3d, animacao_2d, motion_graphics, hibrida), camera, movimento, luz, paleta, "
                          "duracao_s, som, motor, plano_b, busca (em inglês), texto e dados (cena_3d, operacoes...). "
                          "Regra: assunto real → arquivo ou 3D; dado → gráfico/motion; nunca formas genéricas no lugar "
                          "do objeto. Use campos={...} para atualizar só alguns campos da ficha atual.",
              annotations=ESCRITA)
    def dirigir_cena(projeto_id: str, cena: int, ficha: dict | None = None,
                     campos: dict | None = None) -> dict:
        from lampworks import producao_projeto

        try:
            return producao_projeto.dirigir_cena(projeto_id, cena, ficha, **(campos or {}))
        except Exception as e:
            return {"erro": str(e)}

    @srv.tool(description="Produz uma cena do projeto com o motor da ficha (ou o plano B, se o principal faltar ou "
                          "falhar; a tentativa fica registrada). Cria uma versão nova sem apagar as anteriores e "
                          "devolve o caminho da folha de quadros. Depois chame previa_cena e ABRA a folha.",
              annotations=ESCRITA)
    def produzir_cena(projeto_id: str, cena: int, ficha: dict | None = None,
                      motor: str | None = None) -> dict:
        from lampworks import producao_projeto

        try:
            return producao_projeto.produzir_cena(projeto_id, cena, ficha=ficha, motor=motor)
        except Exception as e:
            return {"erro": str(e)}

    @srv.tool(description="Produz todas as cenas do projeto que têm ficha e ainda não foram aprovadas.",
              annotations=ESCRITA)
    def produzir_projeto(projeto_id: str) -> dict:
        from lampworks import producao_projeto

        try:
            return producao_projeto.produzir_tudo(projeto_id)
        except Exception as e:
            return {"erro": str(e)}

    @srv.tool(description="Devolve a prévia e a folha de quadros da versão atual da cena, com os critérios do QA visual. "
                          "ABRA a folha de quadros (imagem) e avalie com avaliar_cena; se reprovar, use "
                          "reconstruir_cena.", annotations=LEITURA)
    def previa_cena(projeto_id: str, cena: int, versao: int | None = None) -> dict:
        from lampworks import producao_projeto

        try:
            return producao_projeto.previa_cena(projeto_id, cena, versao=versao)
        except Exception as e:
            return {"erro": str(e)}

    @srv.tool(description="Registra a nota do QA visual da cena (0 a 10) e se aprovou. critérios: assunto_visivel, "
                          "variedade, profundidade, luz, movimento_real, sem_repeticao_generica (ex.: {'assunto_visivel': "
                          "'ok', 'variedade': 'falha'}). Reprovada → reconstruir_cena.", annotations=ESCRITA)
    def avaliar_cena(projeto_id: str, cena: int, nota: int, aprovado: bool,
                     problemas: list[str] | None = None, evidencias: list[str] | None = None,
                     criterios: dict | None = None, versao: int | None = None) -> dict:
        from lampworks import producao_projeto

        try:
            return producao_projeto.avaliar_cena(projeto_id, cena, nota, aprovado, problemas=problemas,
                                                 evidencias=evidencias, criterios=criterios, versao=versao)
        except Exception as e:
            return {"erro": str(e)}

    @srv.tool(description="Reconstrói uma cena reprovada com outra técnica/motor (linguagem, motor, ou o próximo "
                          "disponível), cria uma versão NOVA (a anterior nunca é apagada) e compara as versões. "
                          "Use motivo para registrar o porquê.", annotations=ESCRITA)
    def reconstruir_cena(projeto_id: str, cena: int, linguagem: str | None = None, motor: str | None = None,
                         motivo: str = "", ficha: dict | None = None, dados: dict | None = None) -> dict:
        from lampworks import producao_projeto

        try:
            return producao_projeto.reconstruir_cena(projeto_id, cena, linguagem=linguagem, motor=motor, motivo=motivo,
                                                     ficha=ficha, dados=dados)
        except Exception as e:
            return {"erro": str(e)}

    @srv.tool(description="Pede para a cena parar antes da próxima operação do motor.", annotations=ESCRITA)
    def cancelar_cena(projeto_id: str, cena: int) -> dict:
        from lampworks import producao_projeto

        try:
            return producao_projeto.cancelar_cena(projeto_id, cena)
        except Exception as e:
            return {"erro": str(e)}

    @srv.tool(description="Monta o vídeo final do projeto: usa o FilmCraft (se instalado) para montagem, cor e "
                          "export; se não estiver instalado ou falhar, a reserva em FFmpeg monta sozinha e o motivo "
                          "fica registrado. Devolve o motor usado e o caminho do final.mp4.", annotations=ESCRITA)
    def montar_no_filmcraft(projeto_id: str, perfil: str = "padrao", forcar_ffmpeg: bool = False) -> dict:
        from lampworks import producao_projeto

        try:
            return producao_projeto.montar(projeto_id, perfil=perfil, forcar_ffmpeg=forcar_ffmpeg)
        except Exception as e:
            return {"erro": str(e)}

    @srv.tool(description="Procura ativos 3D livres: HDRI, textura ou modelo no Poly Haven (CC0) e modelos da NASA "
                          "3D Resources. Devolve licença e crédito; não baixa nada.", annotations=LEITURA_WEB)
    def buscar_ativos3d(consulta: str, tipo: str = "modelo", limite: int = 8) -> dict:
        from lampworks.motores import ativos3d as mod_ativos

        try:
            return mod_ativos.buscar(consulta, tipo, limite=limite)
        except Exception as e:
            return {"erro": str(e)}

    @srv.tool(description="Baixa um ativo 3D (HDRI, textura ou modelo) com o .json de licença e crédito para os "
                          "assets de uma cena do projeto. Use motores_disponiveis antes de escolher o Blender.",
              annotations=LEITURA_WEB)
    def adquirir_ativo3d(projeto_id: str, cena: int, consulta: str, tipo: str = "modelo",
                         destino: str | None = None, resolucao: str = "1k") -> dict:
        from lampworks import motores, projeto

        try:
            proj = projeto.exigir(projeto_id)
            cena_dir = proj.cena_dir(int(cena))
            cena_dir.mkdir(parents=True, exist_ok=True)
            res = motores.obter("ativos3d").executar(cena_dir, [{
                "op": "adquirir", "consulta": consulta, "tipo": tipo,
                "destino": destino or "assets/ativo", "resolucao": resolucao}])
            return res[0] if res else {"erro": "sem resposta do motor ativos3d"}
        except Exception as e:
            return {"erro": str(e)}

    return srv


def rodar() -> None:
    """Liga o servidor MCP por stdio (é assim que Claude Code, Codex, OpenCode e Hermes usam)."""
    from lampworks import trabalhos
    from lampworks.db import obter_engine

    obter_engine()
    trabalhos.iniciar_tudo()  # produz e envia em segundo plano se o app não estiver aberto
    criar_servidor().run("stdio")


if __name__ == "__main__":
    rodar()
