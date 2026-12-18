"""5.2 — As 4 abas principais: Ideias (caçada + anotações), Moldes, Upload (Produção / Fila / Agendados) e Painel."""

from __future__ import annotations

import json
import re

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from lampworks import anotacoes, cacada, central, google_oauth, ideias, moldes, painel, pedidos, vendas
from lampworks.web import graficos

CAMPOS_LIVRES = [
    ("nicho", "Nicho do canal", "Ex.: Cuidados com gatos (saúde, comportamento, erros de dono)."),
    ("objetivo", "Objetivo do canal", "Ex.: Vídeos longos (~9-10 min) modelados em vídeos gringos que explodiram, para vender o ebook."),
    ("estilo_edicao_texto", "Estilo da edição", "Ex.: voz feminina calma, legenda, música alegre, cenas de 3–5 s com vídeos do tema, tela nunca parada, anúncio do produto em 3:00 + encerramento."),
    ("estilo_thumb", "Estilo da thumbnail", "Ex.: no estilo da referência gringa (texto grande em PT-BR, faixa vermelha, seta), arte nova; marcas sem logo."),
    ("produto", "Produto que é vendido", "Ex.: Ebook \"17 erros\""),
    ("produto_preco", "Preço", "Ex.: R$ 27,90 ou 6x R$ 5,24"),
    ("link_afiliado", "Link da página de vendas", "https://..."),
    ("observacoes", "Observações", "Ex.: última cena = gato fofo (sem repetir filhote). Thumbs sem humanos."),
]
ORDENS = {"outlier": "Maior outlier", "views": "Mais views", "recentes": "Mais recentes", "menores": "Canais menores"}


def registrar(app: FastAPI, templates, pagina, volta, quando_de) -> None:

    # ---------- Ideias ----------

    def _ctx_ideias(c_id: int | None, ordem: str) -> dict:
        salvas = cacada.listar()
        atual = cacada.obter(c_id) if c_id else next((c for c in salvas if c.estado == "pronta"), None)
        if atual is not None and atual.estado == "cancelada":
            atual = None
        andamento = cacada.em_andamento()
        na_fila = {it.video_id for it in central.producao_lista()}
        guardadas = ideias.ideias_guardadas()
        from sqlmodel import col, select

        from lampworks import cota
        from lampworks.db import Busca, sessao

        with sessao() as s:
            web = list(s.exec(select(Busca).where(Busca.fonte != "youtube_api").order_by(col(Busca.criada_em).desc())))
        vistos, pesquisas_web = set(), []
        for b in web:
            if b.nicho not in vistos:
                vistos.add(b.nicho)
                pesquisas_web.append({"nicho": b.nicho, "fonte": b.fonte, "quando": b.criada_em})
        return {"uso": cota.uso_hoje(), "recentes": ideias.buscas_recentes(), "pesquisas_web": pesquisas_web[:12],
                "lista_moldes": moldes.listar(),
                "salvas": salvas, "atual": atual, "cards": cacada.videos(atual, ordem) if atual else [],
                "ordem": ordem, "ordens": ORDENS, "andamento": cacada.progresso(andamento) if andamento else None,
                "na_fila": na_fila, "notas": anotacoes.tudo(), "guardadas": guardadas,
                "pode_cacar": ideias.pode_cacar(), "quando": cacada.quando,
                "progresso_atual": cacada.progresso(atual) if atual else None}

    @app.get("/ideias", response_class=HTMLResponse)
    def ideias_pagina(request: Request, c: int | None = None, ordem: str = "outlier", erro: str = ""):
        return pagina(request, "ideias52.html", "ideias", erro=erro, **_ctx_ideias(c, ordem if ordem in ORDENS else "outlier"))

    @app.post("/ideias/cacada", response_class=HTMLResponse)
    def ideias_cacada(request: Request, pedido: str = Form("")):
        try:
            c = cacada.pedir(pedido)
        except ValueError as e:
            return templates.TemplateResponse(request, "_cacada_progresso.html", {"erro": str(e), "p": None})
        return templates.TemplateResponse(request, "_cacada_progresso.html", {"p": cacada.progresso(c), "novo": True})

    @app.get("/ideias/cacada/{cid}/progresso", response_class=HTMLResponse)
    def ideias_progresso(request: Request, cid: int):
        c = cacada.obter(cid)
        if c is None:
            return HTMLResponse("")
        resp = templates.TemplateResponse(request, "_cacada_progresso.html", {"p": cacada.progresso(c)})
        if c.estado == "pronta":
            resp.headers["HX-Redirect"] = f"/ideias?c={cid}"
        return resp

    @app.post("/ideias/cacada/{cid}/cancelar", response_class=HTMLResponse)
    def ideias_cancelar(cid: int):
        cacada.cancelar(cid)
        return HTMLResponse('<p class="meta">Caçada cancelada.</p>')

    @app.post("/ideias/cacada/{cid}/excluir")
    def ideias_excluir(cid: int):
        cacada.excluir(cid)
        return RedirectResponse("/ideias", status_code=303)

    @app.post("/fila/adicionar/{video_id}", response_class=HTMLResponse)
    def fila_adicionar(video_id: str):
        try:
            central.adicionar(video_id)
        except ValueError as e:
            return HTMLResponse(f'<span class="res erro">{e}</span>')
        return HTMLResponse('<span class="na-fila">✓ Na fila de produção</span>')

    # Anotações
    def _notas(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(request, "_anotacoes.html", {"notas": anotacoes.tudo()})

    @app.post("/anotacoes", response_class=HTMLResponse)
    def notas_add(request: Request, texto: str = Form(""), divisao_id: str = Form("")):
        try:
            anotacoes.adicionar(texto, int(divisao_id) if divisao_id else None)
        except ValueError:
            pass
        return _notas(request)

    @app.post("/anotacoes/divisao", response_class=HTMLResponse)
    def notas_divisao(request: Request, nome: str = Form(""), cor: str = Form("")):
        try:
            anotacoes.nova_divisao(nome, cor)
        except ValueError:
            pass
        return _notas(request)

    @app.post("/anotacoes/divisao/{did}/editar", response_class=HTMLResponse)
    def notas_divisao_editar(request: Request, did: int, nome: str = Form(""), cor: str = Form("")):
        try:
            anotacoes.editar_divisao(did, nome or None, cor or None)
        except ValueError:
            pass
        return _notas(request)

    @app.post("/anotacoes/divisao/{did}/apagar", response_class=HTMLResponse)
    def notas_divisao_apagar(request: Request, did: int):
        anotacoes.apagar_divisao(did)
        return _notas(request)

    @app.post("/anotacoes/{aid}/mover", response_class=HTMLResponse)
    def notas_mover(request: Request, aid: int, divisao_id: str = Form(""), posicao: int = Form(0)):
        try:
            anotacoes.mover(aid, int(divisao_id) if divisao_id else None, posicao)
        except ValueError:
            pass
        return _notas(request)

    @app.post("/anotacoes/{aid}/apagar", response_class=HTMLResponse)
    def notas_apagar(request: Request, aid: int):
        anotacoes.apagar(aid)
        return _notas(request)

    # ---------- Moldes ----------

    @app.get("/moldes", response_class=HTMLResponse)
    def moldes_pagina(request: Request, m: int | None = None, salvo: int = 0, erro: str = ""):
        lista = moldes.listar()
        aberto = next((x for x in lista if x.id == m), None) if m else None
        ids = [x.id for x in lista]
        ctx = {"lista": [(x, moldes.dados_de(x)) for x in lista], "aberto": aberto, "salvo": salvo, "erro": erro,
               "campos": CAMPOS_LIVRES, "pedido_criar": pedidos.criar_molde_por_conversa(),
               "pedido_molde": pedidos.criar_molde()}
        if aberto is not None:
            i = ids.index(aberto.id)
            ctx.update(d=moldes.dados_de(aberto), anterior=ids[i - 1] if i > 0 else ids[-1],
                       proximo=ids[(i + 1) % len(ids)],
                       canais=[c for c in google_oauth.canais() if c.molde_id == aberto.id],
                       pedido_ajuste=pedidos.ajustar_molde(moldes.dados_de(aberto).nome_canal))
        return pagina(request, "moldes52.html", "moldes", **ctx)

    @app.post("/moldes/{mid}/livre")
    async def moldes_livre(request: Request, mid: int):
        form = await request.form()
        campos = {k: str(form.get(k, "")).strip() for k, _, _ in CAMPOS_LIVRES if k in form}
        if "anuncio_produto" in form:
            campos["anuncio_produto_s"] = moldes._minutos(str(form.get("anuncio_produto", "")))
        for k in ("icone", "cor", "nome_canal"):
            if k in form and str(form.get(k)).strip():
                campos[k] = str(form.get(k)).strip()
        try:
            moldes.atualizar_campos(mid, campos)
        except Exception as e:  # noqa: BLE001 — erro de validação vira aviso na tela
            msg = "; ".join(moldes.erros_legiveis(e)) if hasattr(e, "errors") else str(e)
            return volta(f"/moldes?m={mid}", msg[:300])
        if "produto" in campos:
            vendas.religar()
        if request.headers.get("HX-Request"):
            return HTMLResponse('<span class="salvo">Salvo ✓</span>')
        return RedirectResponse(f"/moldes?m={mid}&salvo=1", status_code=303)

    @app.post("/moldes/rapido")
    def moldes_rapido(nome_canal: str = Form(...), nicho: str = Form("")):
        try:
            m = moldes.criar(moldes.padrao(nome_canal.strip()[:80] or "Novo canal", nicho=nicho.strip()[:120]))
        except Exception as e:  # noqa: BLE001
            return volta("/moldes", str(e)[:200])
        return RedirectResponse(f"/moldes?m={m.id}", status_code=303)

    # ---------- Upload ----------

    def _ctx_upload(aba: str) -> dict:
        itens = central.producao_lista()
        fila = central.fila_upload()
        ags = central.agendados()
        lista_moldes = [(x, moldes.dados_de(x)) for x in moldes.listar()]
        return {"aba": aba, "itens": itens, "fila": fila, "agendados": ags, "moldes_": lista_moldes,
                "moldes_por_id": {x.id: d for x, d in lista_moldes}, "estados": central.ESTADOS,
                "contador": central.contador(), "canais": [c for c in google_oauth.canais() if c.ativo],
                "pendentes_hermes": sum(1 for i in itens if i.estado == "aguardando_hermes"),
                "pedido_produzir": pedidos.produzir_fila()}

    @app.get("/upload", response_class=HTMLResponse)
    def upload_pagina(request: Request, aba: str = "producao", erro: str = "", ok: str = ""):
        aba = aba if aba in ("producao", "fila", "agendados") else "producao"
        return pagina(request, "upload52.html", "upload", erro=erro, ok=ok, **_ctx_upload(aba))

    @app.get("/upload/aba/{aba}", response_class=HTMLResponse)
    def upload_aba(request: Request, aba: str):
        aba = aba if aba in ("producao", "fila", "agendados") else "producao"
        return templates.TemplateResponse(request, "_upload_abas.html", _ctx_upload(aba))

    @app.post("/upload/item/{iid}/molde")
    def upload_item_molde(iid: int, molde_id: str = Form("")):
        try:
            central.escolher_molde(iid, int(molde_id) if molde_id else None)
        except ValueError as e:
            return volta("/upload", str(e))
        return RedirectResponse("/upload", status_code=303)

    @app.post("/upload/item/{iid}/produzir")
    def upload_item_produzir(iid: int):
        try:
            central.produzir(iid)
        except ValueError as e:
            return volta("/upload", str(e))
        return RedirectResponse("/upload?ok=Enviado+ao+Hermes.", status_code=303)

    @app.post("/upload/item/{iid}/remover")
    def upload_item_remover(iid: int):
        try:
            central.remover(iid)
        except ValueError:
            pass
        return RedirectResponse("/upload", status_code=303)

    @app.post("/upload/produzir-tudo")
    def upload_produzir_tudo():
        r = central.produzir_tudo()
        msg = f"{len(r['enviados'])} vídeo(s) enviados ao Hermes."
        if r["sem_molde"]:
            msg += f" {len(r['sem_molde'])} sem molde ficaram esperando."
        return RedirectResponse(f"/upload?ok={msg.replace(' ', '+')}", status_code=303)

    @app.post("/upload/fila/{pid}/meta", response_class=HTMLResponse)
    def upload_fila_meta(pid: int, titulo: str | None = Form(None), descricao: str | None = Form(None),
                         tags: str | None = Form(None), thumb: str | None = Form(None)):
        try:
            central.editar_meta(pid, titulo, descricao, tags, int(thumb) if thumb else None)
        except ValueError as e:
            return HTMLResponse(f'<span class="res erro">{e}</span>')
        return HTMLResponse('<span class="salvo">Salvo ✓</span>')

    @app.post("/upload/fila/{pid}/tirar")
    def upload_fila_tirar(pid: int):
        try:
            central.tirar_da_fila(pid)
        except ValueError as e:
            return volta("/upload?aba=fila", str(e))
        return RedirectResponse("/upload?aba=fila", status_code=303)

    @app.post("/upload/fila/{pid}/enviar")
    def upload_fila_enviar(pid: int, canal_id: int = Form(...), data: str = Form(""), hora: str = Form("")):
        from lampworks import upload

        from lampworks import producao

        p = producao.obter(pid)
        if p is None:
            raise HTTPException(404)
        q = quando_de(f"{data}T{hora or '17:00'}", p.molde_id) if data else None
        try:
            central.enviar(pid, canal_id, q)
        except upload.ErroUpload as e:
            return RedirectResponse(f"/upload?aba=fila&erro={_q(str(e))}", status_code=303)
        return RedirectResponse("/upload?aba=agendados&ok=Na+fila+de+envio.", status_code=303)

    @app.get("/upload/fila/{pid}/thumb/{n}")
    def upload_fila_thumb(pid: int, n: int):
        from pathlib import Path

        from fastapi.responses import FileResponse

        from lampworks import producao

        p = producao.obter(pid)
        arq = Path(p.pasta) / f"thumb_{n}.jpg" if p and n in (1, 2, 3) else None
        if arq is None or not arq.exists():
            raise HTTPException(404)
        return FileResponse(arq, media_type="image/jpeg")

    # ---------- Painel ----------

    @app.get("/painel", response_class=HTMLResponse)
    def painel_pagina(request: Request, periodo: str = "28", mes: str = "", de: str = "", ate: str = "",
                      erro: str = "", ok: str = ""):
        if mes and not re.fullmatch(r"\d{4}-\d{2}", mes):
            mes = ""
        por_canal = {}
        for k, v in request.query_params.items():
            if k.startswith("c") and k[1:].isdigit() and v in painel.PERIODOS:
                por_canal[int(k[1:])] = v
        res = painel.periodo(periodo, mes or None, de or None, ate or None, por_canal)
        for c in res["cartoes"]:
            c["grafico"] = graficos.linha(c["serie"], largura=420, altura=150) if any(v for _, v in c["serie"]) else None
        from datetime import date

        hoje = date.today()
        meses = [(f"{(hoje.year * 12 + hoje.month - 1 - i) // 12}-{(hoje.month - 1 - i) % 12 + 1:02d}") for i in range(12)]
        return pagina(request, "painel52.html", "painel", r=res, erro=erro, ok=ok, meses=meses,
                      periodos=list(painel.PERIODOS), kiwify=vendas.configurado(),
                      canais_total=len(google_oauth.canais()), por_canal=por_canal)

    @app.post("/painel/vendas/kiwify")
    def painel_kiwify():
        try:
            r = vendas.importar_kiwify()
        except vendas.ErroVendas as e:
            return RedirectResponse(f"/painel?erro={_q(str(e))}", status_code=303)
        except Exception:  # noqa: BLE001 — sem internet ou serviço fora
            return RedirectResponse(f"/painel?erro={_q('Não deu para falar com a Kiwify agora. Tente de novo.')}",
                                    status_code=303)
        return RedirectResponse(f"/painel?ok={_q(f'{r['novas']} vendas novas importadas.')}", status_code=303)

    @app.post("/painel/vendas/csv")
    async def painel_csv(arquivo: UploadFile = File(...)):
        conteudo = await arquivo.read(5_000_000)
        try:
            r = vendas.importar_csv(conteudo)
        except vendas.ErroVendas as e:
            return RedirectResponse(f"/painel?erro={_q(str(e))}", status_code=303)
        return RedirectResponse(f"/painel?ok={_q(f'{r['novas']} vendas novas importadas do arquivo.')}", status_code=303)


def _q(t: str) -> str:
    from urllib.parse import quote

    return quote(t)
