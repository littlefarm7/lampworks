"""Motor Arquivo: filmagem e foto reais, com licença e crédito.

Busca em Openverse, Wikimedia Commons, NASA Image and Video Library, The Met e (com chave grátis)
Pexels e Pixabay — imagens E vídeos. É o motor que resolve a causa nº 2 do visual de slides:
quando a cena pede o assunto real, entra filmagem/foto de verdade, não desenho genérico.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from lampworks import midia_busca
from lampworks.motores.base import ErroMotor, Motor, Operacao, resolver_caminho

TIPOS = ("imagem", "video")


class MotorArquivo(Motor):
    nome = "arquivo"
    titulo = "Arquivo (bancos com licença)"
    descricao = "Filmagem e foto reais de bancos abertos (Openverse, Commons, NASA, The Met, Pexels, Pixabay), com licença e crédito."
    licenca = "Licenças abertas (CC0, domínio público, CC BY, CC BY-SA, Pexels, Pixabay)"
    site = "https://openverse.org"
    OPERACOES = {
        "buscar": "procura imagens ou vídeos com licença que permita uso comercial",
        "adquirir": "procura, baixa e guarda a mídia (com o .json de licença e crédito) dentro da pasta do projeto",
    }
    CAPACIDADES = ["imagem", "video", "licenca", "credito", "midia_real"]

    def binario(self) -> str | None:
        return "integrado"

    def detectar(self) -> dict:
        estado = super().detectar()
        estado.update({"instalado": True, "cli": None, "versao": "integrado", "mcp": False,
                       "motivo": "", "faltando": []})
        from lampworks.config import ler_chave

        estado["fontes_sem_chave"] = ["Openverse", "Wikimedia Commons", "NASA", "The Met"]
        estado["fontes_com_chave"] = [n for n, k in (("Pexels", "PEXELS_API_KEY"), ("Pixabay", "PIXABAY_API_KEY"))
                                      if ler_chave(k)]
        return estado

    def _executar_uma(self, projeto: Path, op: Operacao) -> dict:
        p = op.params
        if op.op == "buscar":
            return self._buscar(p)
        if op.op == "adquirir":
            return self._adquirir(projeto, p)
        raise ErroMotor(f"operação desconhecida do motor arquivo: {op.op}")

    def _buscar(self, p: dict) -> dict:
        consulta = str(p.get("consulta") or "").strip()
        if not consulta:
            raise ErroMotor("consulta vazia: diga o que procurar (em inglês acha mais)")
        tipo = str(p.get("tipo") or "imagem")
        if tipo not in TIPOS:
            raise ErroMotor(f"tipo precisa ser um de: {', '.join(TIPOS)}")
        limite = max(1, min(20, int(p.get("limite", 8))))
        vertical = p.get("vertical")
        res = midia_busca.buscar(consulta, tipo, vertical=vertical if isinstance(vertical, bool) else None)
        itens = res.get("resultados", [])[:limite]
        return {
            "consulta": consulta, "tipo": tipo, "total": len(res.get("resultados", [])),
            "erros": res.get("erros", {}),
            "resultados": [{"fonte": x["fonte"], "id": x["id"], "titulo": x.get("titulo", ""),
                            "licenca": x["licenca"], "credito": x["credito"],
                            "largura": x.get("largura"), "altura": x.get("altura"),
                            "duracao_s": x.get("duracao_s"), "url_pagina": x.get("url_pagina"),
                            "precisa_credito": x.get("precisa_credito", False)} for x in itens],
        }

    def _adquirir(self, projeto: Path, p: dict) -> dict:
        consulta = str(p.get("consulta") or "").strip()
        if not consulta:
            raise ErroMotor("consulta vazia: diga o que procurar (em inglês acha mais)")
        tipo = str(p.get("tipo") or "imagem")
        if tipo not in TIPOS:
            raise ErroMotor(f"tipo precisa ser um de: {', '.join(TIPOS)}")
        vertical = p.get("vertical")
        evitar = set(p.get("evitar") or [])
        destino_base = str(p.get("destino") or f"assets/{tipo}")
        # valida o destino antes de gastar rede: nada pode escapar da pasta do projeto
        alvo = resolver_caminho(projeto, destino_base)
        res = midia_busca.buscar(consulta, tipo, vertical=vertical if isinstance(vertical, bool) else None)
        resultados = res.get("resultados", [])
        if not resultados:
            detalhe = "; ".join(f"{k}: {v}" for k, v in (res.get("erros") or {}).items())
            raise ErroMotor("nenhuma mídia com licença encontrada para " + repr(consulta) +
                            (f" ({detalhe[:300]})" if detalhe else ""))
        for item in resultados:
            chave = f"{item['fonte']}:{item['id']}"
            if chave in evitar:
                continue
            try:
                baixado = midia_busca.baixar(item)
            except Exception:
                continue
            origem = Path(baixado["arquivo"])
            if not origem.is_file():
                continue
            alvo.parent.mkdir(parents=True, exist_ok=True)
            final = alvo.with_suffix(origem.suffix.lower() or (".jpg" if tipo == "imagem" else ".mp4"))
            shutil.copyfile(origem, final)
            meta = {k: item.get(k) for k in ("fonte", "id", "tipo", "titulo", "url_pagina", "licenca", "autor",
                                             "credito", "precisa_credito")}
            meta["arquivo"] = str(final.relative_to(Path(projeto).resolve()))
            final.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
            return {"arquivo": meta["arquivo"], "fonte": meta["fonte"], "id": meta["id"],
                    "licenca": meta["licenca"], "credito": meta["credito"], "autor": meta.get("autor", ""),
                    "titulo": meta.get("titulo", ""), "url_pagina": meta.get("url_pagina"),
                    "precisa_credito": bool(meta.get("precisa_credito")), "consulta": consulta}
        raise ErroMotor("os resultados encontrados não puderam ser baixados; tente outra consulta")
