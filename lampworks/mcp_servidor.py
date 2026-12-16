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

        return {"angulos": [{"id": a.id, "titulo": a.titulo, "gancho": a.gancho, "porque": a.porque}
                            for a in ideias.angulos_salvos(video_id)]}

    @srv.tool(description="Dados do vídeo viral, regras e formato para VOCÊ escrever ângulos novos "
                          "(sem copiar). Depois envie com salvar_angulos.", annotations=LEITURA)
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
        if not tema:
            return {"erro": "Informe o tema ou ideia_id."}
        dados = moldes.dados_de(m)
        inst = roteiro.instrucoes(dados, tema, gancho)
        eid = estrutura_id or dados.producao.estrutura_id
        if eid:
            from lampworks import estruturas

            e = estruturas.obter(eid)
            if e is None:
                return {"erro": "Estrutura narrativa não encontrada."}
            inst["estrutura_narrativa"] = estruturas.como_regras(e, dados.duracao_alvo_s)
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

    @srv.tool(description="Motores de produção disponíveis neste computador: SVG (2D), Blender (3D), voz, "
                          "trilha sintetizada e efeitos sonoros.", annotations=LEITURA)
    def motores_disponiveis() -> dict:
        from lampworks.producao import audio, motor3d

        try:
            import resvg_py  # noqa: F401
            svg = True
        except ImportError:
            svg = False
        return {"motor_2d_svg": svg, "motor_3d_blender": motor3d.disponivel(),
                "efeitos_sonoros": list(audio.EFEITOS), "climas_trilha": list(audio.CLIMAS),
                "vozes": ["edge", "piper"]}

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
