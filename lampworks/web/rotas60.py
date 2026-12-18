"""6.0 — telas Produção (por projeto audiovisual) e Motores, com as ações de direção, QA e montagem."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, File, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from lampworks import direcao_visual, motores, producao_projeto, projeto
from lampworks.motores import ErroMotor, instalacao


def _q(texto) -> str:
    return quote(str(texto).replace("\n", " ")[:400])


def _pasta_versao(proj: projeto.Projeto, n: int, versao: int | None = None) -> tuple[int, Path] | None:
    v = proj.versao(n, versao)
    if v is None:
        return None
    return int(v["numero"]), proj.versao_dir(n, int(v["numero"]))


def registrar(app: FastAPI, templates, pagina) -> None:

    # ---------- Produção (projetos audiovisuais 6.0) ----------

    @app.get("/producao", response_class=HTMLResponse)
    def producao_pagina(request: Request, erro: str = "", ok: str = ""):
        lista = [p.resumo() for p in projeto.listar()]
        return pagina(request, "producao60.html", "producao", projetos=lista, erro=erro, ok=ok,
                      motores_prontos=motores.disponiveis(),
                      externos_instalados=[e["motor"] for e in motores.listar() if e.get("instalado")])

    @app.post("/producao/novo")
    def producao_novo(titulo: str = Form(""), formato: str = Form("longo")):
        try:
            p = projeto.criar(titulo.strip() or "Novo projeto", formato=formato)
        except ValueError as e:
            return RedirectResponse(f"/producao?erro={_q(e)}", status_code=303)
        return RedirectResponse(f"/producao/p/{p.id}", status_code=303)

    def _ctx_projeto(pid: str, erro: str = "", ok: str = "") -> dict:
        p = projeto.exigir(pid)
        r = p.resumo()
        for c in r["cenas"]:
            n = c["n"]
            c["ficha"] = p.ficha(n)
            c["historico"] = p.versoes(n)
            vv = _pasta_versao(p, n)
            c["tem_folha"] = bool(vv and (vv[1] / "folha.jpg").is_file())
            c["tem_render"] = bool(vv and (vv[1] / "render.mp4").is_file())
            av = None
            if vv and (vv[1] / "avaliacao.json").is_file():
                import json

                try:
                    av = json.loads((vv[1] / "avaliacao.json").read_text(encoding="utf-8"))
                except ValueError:
                    av = None
            c["avaliacao"] = av
        return {"projeto": r, "erro": erro, "ok": ok, "linguagens": list(direcao_visual.LINGUAGENS),
                "motores_cena": list(direcao_visual.MOTORES_CENA),
                "criterios": list(producao_projeto.CRITERIOS_QA),
                "criterios_descricao": dict(producao_projeto.CRITERIOS_QA_DESCRICAO),
                "motores_instalados": motores.disponiveis()}

    @app.get("/producao/p/{pid}", response_class=HTMLResponse)
    def projeto_pagina(request: Request, pid: str, erro: str = "", ok: str = ""):
        try:
            ctx = _ctx_projeto(pid, erro, ok)
        except ValueError:
            raise HTTPException(404, "Projeto não encontrado")
        return pagina(request, "projeto60.html", "producao", **ctx)

    @app.post("/producao/p/{pid}/cena/{n}/dirigir")
    async def projeto_dirigir(pid: str, n: int, request: Request):
        from lampworks import projeto as mod_projeto

        try:
            p = mod_projeto.exigir(pid)
            atual = p.ficha(n) or {}
            form = await request.form()
            nova = dict(atual)
            for campo in ("objetivo", "o_que_ver", "linguagem", "camera", "movimento", "luz", "som", "motor",
                          "plano_b", "busca", "texto", "notas"):
                valor = str(form.get(campo, "")).strip()
                if campo in ("linguagem", "motor", "plano_b"):
                    if valor:
                        nova[campo] = valor
                else:
                    nova[campo] = valor
            if form.get("duracao_s"):
                try:
                    nova["duracao_s"] = float(str(form.get("duracao_s")).replace(",", "."))
                except ValueError:
                    pass
            if form.get("paleta"):
                nova["paleta"] = [c.strip() for c in str(form.get("paleta")).split(",") if c.strip()]
            if form.get("dados"):
                import json

                try:
                    nova["dados"] = json.loads(str(form.get("dados")))
                except ValueError:
                    return RedirectResponse(f"/producao/p/{pid}?erro={_q('dados: JSON inválido')}", status_code=303)
            producao_projeto.dirigir_cena(pid, n, nova)
        except Exception as e:  # noqa: BLE001 — mostra o motivo na tela
            return RedirectResponse(f"/producao/p/{pid}?erro={_q(e)}", status_code=303)
        return RedirectResponse(f"/producao/p/{pid}?ok={_q(f'Ficha da cena {n} salva.')}", status_code=303)

    @app.post("/producao/p/{pid}/cena/{n}/produzir")
    def projeto_produzir(pid: str, n: int):
        try:
            r = producao_projeto.produzir_cena(pid, n)
        except Exception as e:  # noqa: BLE001
            return RedirectResponse(f"/producao/p/{pid}?erro={_q(e)}", status_code=303)
        msg = f"Cena {n} produzida (v{r['versao']}, motor {r['motor']}" + (", plano B" if r["plano_b"] else "") + ")."
        return RedirectResponse(f"/producao/p/{pid}?ok={_q(msg)}", status_code=303)

    @app.post("/producao/p/{pid}/produzir-tudo")
    def projeto_produzir_tudo(pid: str):
        try:
            r = producao_projeto.produzir_tudo(pid)
        except Exception as e:  # noqa: BLE001
            return RedirectResponse(f"/producao/p/{pid}?erro={_q(e)}", status_code=303)
        msg = f"{len(r['produzidas'])} cena(s) produzida(s)" + (f", {len(r['erros'])} com erro" if r["erros"] else "") + "."
        return RedirectResponse(f"/producao/p/{pid}?ok={_q(msg)}", status_code=303)

    @app.post("/producao/p/{pid}/cena/{n}/avaliar")
    def projeto_avaliar(pid: str, n: int, nota: int = Form(5), aprovado: str = Form(""),
                        problemas: str = Form("")):
        ok = aprovado in ("sim", "true", "1", "on")
        probs = [x.strip() for x in problemas.split(";") if x.strip()]
        try:
            r = producao_projeto.avaliar_cena(pid, n, int(nota), ok, problemas=probs)
        except Exception as e:  # noqa: BLE001
            return RedirectResponse(f"/producao/p/{pid}?erro={_q(e)}", status_code=303)
        msg = f"Cena {n} v{r['versao']}: nota {r['nota']} — {r['status']}."
        return RedirectResponse(f"/producao/p/{pid}?ok={_q(msg)}", status_code=303)

    @app.post("/producao/p/{pid}/cena/{n}/reconstruir")
    def projeto_reconstruir(pid: str, n: int, motivo: str = Form(""), linguagem: str = Form(""),
                            motor: str = Form("")):
        try:
            r = producao_projeto.reconstruir_cena(pid, n, linguagem=linguagem or None, motor=motor or None,
                                                  motivo=motivo or "reconstrução pela tela")
        except Exception as e:  # noqa: BLE001
            return RedirectResponse(f"/producao/p/{pid}?erro={_q(e)}", status_code=303)
        msg = f"Cena {n}: nova versão v{r['nova']['versao']} com motor {r['nova']['motor']}."
        return RedirectResponse(f"/producao/p/{pid}?ok={_q(msg)}", status_code=303)

    @app.post("/producao/p/{pid}/montar")
    def projeto_montar(pid: str, forcar_ffmpeg: str = Form("")):
        try:
            r = producao_projeto.montar(pid, forcar_ffmpeg=forcar_ffmpeg in ("sim", "true", "1", "on"))
        except Exception as e:  # noqa: BLE001
            return RedirectResponse(f"/producao/p/{pid}?erro={_q(e)}", status_code=303)
        msg = f"Final montado com {r['motor']}." + (f" FilmCraft falhou: {r['erro_filmcraft']}" if r.get("erro_filmcraft") else "")
        return RedirectResponse(f"/producao/p/{pid}?ok={_q(msg)}", status_code=303)

    @app.get("/producao/p/{pid}/cena/{n}/folha")
    def projeto_folha(pid: str, n: int, versao: int | None = None):
        try:
            p = projeto.exigir(pid)
            vv = _pasta_versao(p, n, versao)
        except ValueError:
            raise HTTPException(404)
        if vv is None:
            raise HTTPException(404)
        arq = vv[1] / "folha.jpg"
        if not arq.is_file():
            try:
                producao_projeto.previa_cena(pid, n, versao=vv[0])
            except Exception:  # noqa: BLE001
                raise HTTPException(404)
        if not arq.is_file():
            raise HTTPException(404)
        return FileResponse(arq, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.get("/producao/p/{pid}/cena/{n}/previa")
    def projeto_previa_imagem(pid: str, n: int, versao: int | None = None):
        try:
            p = projeto.exigir(pid)
            vv = _pasta_versao(p, n, versao)
        except ValueError:
            raise HTTPException(404)
        if vv is None or not (vv[1] / "previa.jpg").is_file():
            raise HTTPException(404)
        return FileResponse(vv[1] / "previa.jpg", media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.get("/producao/p/{pid}/final")
    def projeto_final(pid: str):
        try:
            p = projeto.exigir(pid)
        except ValueError:
            raise HTTPException(404)
        arq = Path(p.pasta) / "final.mp4"
        if not arq.is_file():
            raise HTTPException(404)
        return FileResponse(arq, media_type="video/mp4")

    # ---------- Motores ----------

    @app.get("/motores", response_class=HTMLResponse)
    def motores_pagina(request: Request, ok: str = "", erro: str = ""):
        lista = motores.listar()
        externos = {nome: {"titulo": info["titulo"], "versao": info["versao"], "licenca": info["licenca"],
                           "site": info["site"], "descricao": info["descricao"],
                           "tamanho_mb": instalacao.TAMANHOS_MB.get(nome)}
                    for nome, info in instalacao.MOTORES_EXTERNOS.items()}
        return pagina(request, "motores60.html", "motores", motores=lista, externos=externos, ok=ok, erro=erro)

    @app.post("/motores/instalar/{nome}")
    def motores_instalar(nome: str):
        try:
            r = motores.instalar_motor_externo(nome, confirmar=True)
        except Exception as e:  # noqa: BLE001
            return RedirectResponse(f"/motores?erro={_q(e)}", status_code=303)
        msg = f"{r.get('titulo', nome)} {r.get('versao', '')} instalado."
        return RedirectResponse(f"/motores?ok={_q(msg)}", status_code=303)
