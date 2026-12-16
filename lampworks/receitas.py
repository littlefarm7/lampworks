"""Receitas de estilo, estilo próprio e roteiro sorteado com autoaprovação (4.2).

- Receita: cada passo que levou a um estilo, com o número medido, a decisão e o campo do Molde que ela
  muda. Fica salva em JSON (para a máquina) e Markdown (para a pessoa) e pode ser aplicada a qualquer ideia.
- Estilo próprio: mistura receitas e desloca cada parâmetro de forma controlada (semente registrada, então
  dá para refazer igual). Recusa o resultado se ficar perto demais de uma referência: não é cópia.
- Pauta sorteada: tema, ângulo e estrutura escolhidos ao acaso a partir de um banco local.
- Avaliação do roteiro: rubrica com notas e motivos. Aprova sozinho acima da nota de corte; abaixo,
  devolve o que consertar. Nada aqui posta, gasta dinheiro ou publica.
"""
from __future__ import annotations

import colorsys
import json
import random
import re
import unicodedata
from datetime import datetime
from pathlib import Path

from lampworks import cor
from lampworks.config import pasta_dados

CURVAS = ("suave", "linear", "entrada", "saida")
NOTA_DE_CORTE = 70


def pasta_receitas() -> Path:
    p = pasta_dados() / "receitas"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _slug(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:60] or "receita"


def _num(v, padrao: float = 0.0) -> float:
    return float(v) if isinstance(v, (int, float)) else padrao


# ---------- receita a partir de um estudo ----------

def _curva_dominante(curva_pct: dict) -> str:
    validas = {k: v for k, v in (curva_pct or {}).items() if k in CURVAS}
    return max(validas, key=validas.get) if validas else "suave"


def _passos_de_perfil(pf: dict, metodologia: dict, capacidades: list, skills: list) -> tuple[list[dict], dict]:
    """Transforma medidas em passos reproduzíveis. Devolve (passos, campos do Molde)."""
    passos, campos = [], {}

    def passo(o_que: str, medido: str, decisao: str, novos: dict | None = None):
        passos.append({"n": len(passos) + 1, "o_que": o_que, "medido": medido, "decisao": decisao,
                       "campos": novos or {}})
        for k, v in (novos or {}).items():
            campos[k] = v

    ritmo = round(_num(pf.get("duracao_media_plano_s"), 3.0), 1)
    passo("Ritmo de corte", f"plano médio de {ritmo} s, {pf.get('planos_por_minuto')} planos por minuto",
          f"cenas de cerca de {ritmo} s", {"producao.ritmo_cena_s": ritmo})
    trans = pf.get("transicoes_pct") or {}
    if trans:
        principais = ", ".join(f"{k} {v}%" for k, v in sorted(trans.items(), key=lambda x: -x[1])[:3])
        passo("Transições", principais, "usar as mesmas transições nas mesmas proporções", {})
    cam = pf.get("camera_pct") or {}
    curva = _curva_dominante(pf.get("curva_pct") or {})
    passo("Câmera e aceleração",
          f"câmera: {', '.join(f'{k} {v}%' for k, v in sorted(cam.items(), key=lambda x: -x[1])[:3]) or 'parada'}; "
          f"curva: {curva}; suavidade {pf.get('suavidade')}",
          f"movimentos com curva '{curva}'", {"producao.curva_movimento": curva})
    alvo = cor.alvo_valido({"luz": pf.get("luz"), "contraste": pf.get("contraste"),
                            "saturacao": pf.get("saturacao"), "temperatura": pf.get("temperatura")})
    if alvo:
        passo("Cor medida", ", ".join(f"{k} {v}" for k, v in alvo.items()),
              "o vídeo final é medido e corrigido até esses números (look 'medido')",
              {"producao.look": "medido", "producao.cor_medida": alvo})
    if pf.get("paleta"):
        passo("Paleta", ", ".join(pf["paleta"][:6]), "paleta do Molde", {"paleta": pf["paleta"][:5]})
    leg = pf.get("legenda_queimada")
    passo("Texto na tela", f"texto em {pf.get('texto_na_tela_pct')}% dos planos; legenda queimada: {leg}; "
          f"caixa alta {pf.get('caixa_alta_pct')}%",
          "legenda animada" if leg else "pouca legenda",
          {"legenda.caixa_alta": bool(_num(pf.get("caixa_alta_pct")) > 50)})
    if pf.get("bpm") or pf.get("volume_medio_db") is not None:
        passo("Áudio", f"bpm {pf.get('bpm')}, volume {pf.get('volume_medio_db')} dB, "
              f"faixa dinâmica {pf.get('faixa_dinamica_db')} dB; {pf.get('sincronia') or ''}",
              "trilha no mesmo andamento; cortes na batida quando a referência faz isso", {})
    for t in (metodologia or {}).get("tecnicas", [])[:12]:
        passo(f"Técnica: {t.get('nome', '?')}", t.get("onde", "") or "-",
              t.get("como_executar", "") + (f" (capacidade {t['capacidade']})" if t.get("capacidade") else ""), {})
    if capacidades or skills:
        passo("Ferramentas", f"capacidades: {', '.join(capacidades) or '-'}; skills: {', '.join(skills) or '-'}",
              "usar as mesmas capacidades e skills", {"producao.capacidades": list(capacidades)[:20]})
    return passos, campos


def _salvar(receita: dict) -> dict:
    pasta = pasta_receitas()
    (pasta / f"{receita['slug']}.json").write_text(json.dumps(receita, ensure_ascii=False, indent=1),
                                                   encoding="utf-8")
    linhas = [f"# Receita: {receita['nome']}", "", f"Tipo: {receita['tipo']}. Criada em {receita['criada_em']}.", ""]
    if receita.get("derivada_de"):
        linhas += [f"Derivada de: {', '.join(receita['derivada_de'])} (semente {receita.get('semente')}).", ""]
    for p in receita["passos"]:
        linhas += [f"{p['n']}. **{p['o_que']}**", f"   - Medido: {p['medido']}", f"   - Decisão: {p['decisao']}"]
        if p.get("campos"):
            linhas.append(f"   - No Molde: `{json.dumps(p['campos'], ensure_ascii=False)}`")
    linhas += ["", "Para usar: `aplicar_receita` (propõe a mudança num Molde) ou `molde_de_receita` (cria um Molde)."]
    (pasta / f"{receita['slug']}.md").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    receita["arquivos"] = [str(pasta / f"{receita['slug']}.json"), str(pasta / f"{receita['slug']}.md")]
    return receita


def receita_de_estudo(estudo_id: int, nome: str = "") -> dict:
    """Grava a receita (passo a passo) do estilo medido num estudo pronto."""
    from lampworks import estudos

    d = estudos.detalhes(estudo_id)
    pf = estudos.perfil(estudo_id)
    passos, campos = _passos_de_perfil(pf, d.get("metodologia") or {}, d.get("capacidades") or [],
                                       d.get("skills") or [])
    nome = nome or d.get("titulo") or f"estudo {estudo_id}"
    receita = {"versao": 1, "tipo": "aprendida", "nome": nome, "slug": _slug(f"{nome}-{estudo_id}"),
               "criada_em": datetime.now().isoformat(timespec="seconds"),
               "origem": {"estudo_id": estudo_id, "titulo": d.get("titulo"), "origem": d.get("origem")},
               "medidas": pf, "passos": passos, "campos": campos,
               "aviso": "A referência é só inspiração: use a linguagem, nunca o conteúdo, a música ou as imagens."}
    return _salvar(receita)


def listar() -> list[dict]:
    saida = []
    for arq in sorted(pasta_receitas().glob("*.json")):
        try:
            r = json.loads(arq.read_text(encoding="utf-8"))
        except ValueError:
            continue
        saida.append({"slug": r.get("slug"), "nome": r.get("nome"), "tipo": r.get("tipo"),
                      "passos": len(r.get("passos", [])), "criada_em": r.get("criada_em"),
                      "derivada_de": r.get("derivada_de", [])})
    return saida


def obter(slug: str) -> dict:
    arq = pasta_receitas() / f"{_slug(slug)}.json"
    if not arq.exists():
        raise ValueError(f"Receita '{slug}' não encontrada.")
    return json.loads(arq.read_text(encoding="utf-8"))


def _campos_aninhados(campos: dict) -> dict:
    """{'producao.look': 'x'} -> {'producao': {'look': 'x'}}"""
    saida: dict = {}
    for chave, v in campos.items():
        alvo = saida
        partes = chave.split(".")
        for p in partes[:-1]:
            alvo = alvo.setdefault(p, {})
        alvo[partes[-1]] = v
    return saida


def aplicar(slug: str, molde_id: int) -> dict:
    """Propõe a receita num Molde existente (a pessoa ou o agente aprova a proposta)."""
    from lampworks import aprendizado

    r = obter(slug)
    campos = _campos_aninhados({**r["campos"], "producao.receita": r["slug"]})
    return aprendizado.propor_molde(molde_id, campos, f"aplicar a receita {r['nome']}",
                                    [p["medido"] for p in r["passos"]][:10])


def molde_de_receita(slug: str, nome_canal: str, nicho: str = "", formato: str = "short",
                     duracao_alvo_s: int = 45) -> dict:
    """Cria um Molde novo com a receita (nasce não aprovado: a pessoa vê antes de usar em série)."""
    from lampworks import moldes

    r = obter(slug)
    campos = _campos_aninhados({**r["campos"], "producao.receita": r["slug"], "producao.aprovado": False,
                                "producao.linguagem_visual": "; ".join(f"{p['o_que']}: {p['decisao']}"
                                                                       for p in r["passos"])[:1500]})
    dados = moldes.mesclar_campos(moldes.padrao(nome_canal, nicho=nicho, formato=formato,
                                                duracao_alvo_s=duracao_alvo_s), campos)
    m = moldes.criar(dados, f"criado da receita {r['slug']}")
    return {"molde_id": m.id, "receita": r["slug"], "aprovado": False}


# ---------- estilo próprio ----------

def _hex_hls(h: str) -> tuple[float, float, float]:
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return colorsys.rgb_to_hls(r, g, b)


def _hls_hex(h: float, l: float, s: float) -> str:
    r, g, b = colorsys.hls_to_rgb(h % 1.0, min(1, max(0, l)), min(1, max(0, s)))
    return "#%02X%02X%02X" % (round(r * 255), round(g * 255), round(b * 255))


def _vetor(r: dict) -> dict:
    c = r["campos"]
    return {"ritmo": _num(c.get("producao.ritmo_cena_s"), 3.0),
            "curva": c.get("producao.curva_movimento", "suave"),
            "cor": c.get("producao.cor_medida") or {}, "paleta": c.get("paleta") or []}


def _distancia(a: dict, b: dict) -> float:
    """0..1: quão diferente um estilo é do outro (ritmo, curva, cor e paleta)."""
    d_ritmo = min(1.0, abs(a["ritmo"] - b["ritmo"]) / max(1.0, b["ritmo"]))
    d_curva = 0.0 if a["curva"] == b["curva"] else 1.0
    d_cor = cor.distancia(a["cor"], b["cor"]) if a["cor"] and b["cor"] else 0.5
    if a["paleta"] and b["paleta"]:
        ha, hb = _hex_hls(a["paleta"][0])[0], _hex_hls(b["paleta"][0])[0]
        d_pal = min(1.0, min(abs(ha - hb), 1 - abs(ha - hb)) * 4)
    else:
        d_pal = 0.5
    return round(0.3 * d_ritmo + 0.15 * d_curva + 0.3 * d_cor + 0.25 * d_pal, 3)


def estilo_proprio(slugs: list[str], nome: str = "", semente: int | None = None, ousadia: float = 0.4,
                   distancia_minima: float = 0.18) -> dict:
    """Cria um estilo novo a partir de receitas. Cada decisão fica registrada com o porquê."""
    if not slugs:
        raise ValueError("Informe pelo menos uma receita.")
    bases = [obter(s) for s in slugs]
    semente = semente if semente is not None else random.SystemRandom().randrange(1, 10**6)
    ousadia = min(1.0, max(0.1, ousadia))
    vetores = [_vetor(b) for b in bases]
    tentativa, novo, passos = 0, None, []
    while tentativa < 8:
        rnd = random.Random(semente + tentativa * 7919)
        forca = ousadia * (1 + 0.25 * tentativa)
        passos = []

        def passo(o_que, medido, decisao, campos):
            passos.append({"n": len(passos) + 1, "o_que": o_que, "medido": medido, "decisao": decisao,
                           "campos": campos})

        ritmo_base = sum(v["ritmo"] for v in vetores) / len(vetores)
        ritmo = round(min(12.0, max(0.8, ritmo_base * (1 + rnd.uniform(-1, 1) * forca))), 1)
        passo("Ritmo", f"média das receitas: {ritmo_base:.1f} s", f"variação de {ritmo / ritmo_base - 1:+.0%}: "
              f"cenas de {ritmo} s", {"producao.ritmo_cena_s": ritmo})
        curvas_base = [v["curva"] for v in vetores]
        outras = [c for c in CURVAS if c not in curvas_base]
        curva = rnd.choice(outras) if outras and rnd.random() < forca else rnd.choice(curvas_base)
        passo("Aceleração da câmera", f"receitas usam: {', '.join(curvas_base)}",
              f"'{curva}'" + (" (nova, para fugir da referência)" if curva not in curvas_base else " (mantida)"),
              {"producao.curva_movimento": curva})
        cores = [v["cor"] for v in vetores if v["cor"]]
        if cores:
            media = {k: sum(c.get(k, 0) for c in cores) / len(cores) for k in cor.CHAVES}
            desloca = {"luz": 0.12, "contraste": 0.05, "saturacao": 0.15, "temperatura": 0.08}
            alvo = cor.alvo_valido({k: media[k] + rnd.uniform(-1, 1) * desloca[k] * forca * 1.6 for k in media})
            passo("Cor", ", ".join(f"{k} {v:.3f}" for k, v in media.items()),
                  "deslocada: " + ", ".join(f"{k} {v}" for k, v in alvo.items()),
                  {"producao.look": "medido", "producao.cor_medida": alvo})
        paletas = [v["paleta"] for v in vetores if v["paleta"]]
        if paletas:
            giro = rnd.uniform(0.12, 0.45) * rnd.choice((-1, 1))
            base_pal = paletas[rnd.randrange(len(paletas))]
            nova = []
            for h in base_pal[:5]:
                hh, ll, ss = _hex_hls(h)
                nova.append(_hls_hex(hh + giro, ll, min(1.0, ss * rnd.uniform(0.85, 1.25))))
            passo("Paleta", ", ".join(base_pal[:5]), f"girada {giro * 360:+.0f}° no círculo de cores: "
                  f"{', '.join(nova)}", {"paleta": nova})
        tecnicas = [p for b in bases for p in b["passos"] if p["o_que"].startswith("Técnica:")]
        if tecnicas:
            escolhidas = rnd.sample(tecnicas, k=max(1, min(len(tecnicas), round(len(tecnicas) * 0.6))))
            passo("Técnicas", f"{len(tecnicas)} técnicas nas receitas",
                  "combinar: " + "; ".join(t["o_que"].removeprefix("Técnica: ") for t in escolhidas), {})
        campos = {}
        for p in passos:
            campos.update(p["campos"])
        novo = {"ritmo": ritmo, "curva": curva, "cor": campos.get("producao.cor_medida") or {},
                "paleta": campos.get("paleta") or []}
        distancias = {b["slug"]: _distancia(novo, v) for b, v in zip(bases, vetores)}
        if min(distancias.values()) >= distancia_minima:
            break
        tentativa += 1
    else:
        raise ValueError("Não achei um estilo diferente o bastante das referências. Aumente a ousadia.")
    passo_final = {"n": len(passos) + 1, "o_que": "Distância das referências",
                   "medido": ", ".join(f"{k}: {v}" for k, v in distancias.items()),
                   "decisao": f"aceito (mínimo {distancia_minima}); tentativas: {tentativa + 1}", "campos": {}}
    passos.append(passo_final)
    nome = nome or f"Estilo próprio {semente}"
    receita = {"versao": 1, "tipo": "propria", "nome": nome, "slug": _slug(nome),
               "criada_em": datetime.now().isoformat(timespec="seconds"), "derivada_de": [b["slug"] for b in bases],
               "semente": semente, "ousadia": ousadia, "distancias": distancias, "passos": passos,
               "campos": {k: v for p in passos for k, v in p["campos"].items()},
               "aviso": "Estilo novo: refazer com a mesma semente e as mesmas receitas dá o mesmo resultado."}
    return _salvar(receita)


# ---------- pauta sorteada ----------

TEMAS = {
    "ciência": ["o som no espaço", "por que o céu é azul", "a água que bebemos tem bilhões de anos",
                "como um raio se forma", "o cheiro da chuva", "por que o gelo flutua"],
    "natureza": ["polvos com três corações", "árvores que conversam pelas raízes", "o pássaro que dorme voando",
                 "a migração das borboletas-monarca", "o tardígrado", "formigas que cultivam fungos"],
    "história": ["a biblioteca de Alexandria", "o primeiro relógio mecânico", "como os romanos faziam concreto",
                 "a invenção do papel", "o calendário maia", "a rota da seda"],
    "tecnologia": ["como o GPS sabe onde você está", "o primeiro computador", "por que o céu do avião é frio",
                   "como funciona um código QR", "a invenção da internet", "como uma bateria guarda energia"],
    "espaço": ["um dia em Vênus", "a Lua se afastando da Terra", "o que é um buraco negro",
               "as cores das estrelas", "a Voyager 1", "por que Marte é vermelho"],
    "corpo humano": ["por que bocejamos", "o osso mais forte do corpo", "o que acontece quando dormimos",
                     "por que temos impressões digitais", "como o cérebro esquece", "o soluço"],
}
ANGULOS = ["Por que {t}?", "O segredo por trás de {t}", "O que quase ninguém sabe sobre {t}",
           "{t}: a explicação em 3 passos", "E se não existisse {t}?", "A história curta de {t}"]
ESTRUTURAS = ["pergunta → pista → virada → revelação → pergunta ao público",
              "fato chocante → contexto → 3 provas → consequência → fecho",
              "mito comum → o que realmente acontece → exemplo do dia a dia → fecho",
              "história em 3 atos: antes → o momento que mudou → depois"]


def sortear_pauta(semente: int | None = None, nicho: str = "", formato: str = "short") -> dict:
    """Sorteia tema, ângulo e estrutura (banco local, sem internet)."""
    semente = semente if semente is not None else random.SystemRandom().randrange(1, 10**6)
    rnd = random.Random(semente)
    areas = [a for a in TEMAS if nicho and nicho.lower() in a] or list(TEMAS)
    area = rnd.choice(areas)
    tema = rnd.choice(TEMAS[area])
    return {"semente": semente, "area": area, "tema": tema,
            "angulo": rnd.choice(ANGULOS).format(t=tema), "estrutura": rnd.choice(ESTRUTURAS),
            "formato": formato, "duracao_s": 45 if formato == "short" else rnd.choice([180, 240, 300]),
            "instrucoes": ("Escreva o roteiro (Roteiro do LampWorks) com fatos que dá para conferir; sem números "
                           "inventados. Depois chame avaliar_roteiro: ele aprova ou devolve o que consertar.")}


# ---------- avaliação do roteiro ----------

ABSOLUTOS = re.compile(r"\b(100%|comprovad[oa]s?|cura|garantid[oa]|nunca falha|sempre funciona|milagr\w*)\b", re.I)
NUMERO = re.compile(r"\d")


def _frases(texto: str) -> list[str]:
    return [f for f in re.split(r"(?<=[.!?])\s+", texto.strip()) if f]


def avaliar_roteiro(roteiro: dict, duracao_alvo_s: int = 45, palavras_proibidas: list[str] | None = None,
                    receita: str = "", texto_referencia: str = "") -> dict:
    """Rubrica de 100 pontos. Aprova sozinho com nota >= 70 e sem bloqueio; senão diz o que consertar."""
    from lampworks.producao import roteiro as mod_rot
    from lampworks import estruturas

    rot = mod_rot.Roteiro.model_validate(roteiro)
    cenas = rot.cenas
    narr = [c.narracao for c in cenas]
    tudo = " ".join(narr)
    notas, motivos, consertos, bloqueios = {}, [], [], []

    primeira = narr[0] if narr else ""
    gancho = 0
    if len(primeira.split()) <= 18:
        gancho += 7
    if estruturas.PERGUNTA.search(primeira) or NUMERO.search(primeira) or estruturas.VIRADA.search(primeira):
        gancho += 8
    notas["gancho"] = gancho
    if gancho < 15:
        consertos.append("Gancho: primeira fala curta (até 18 palavras) com pergunta, número ou contraste.")

    frases = [f for n in narr for f in _frases(n)]
    media = sum(len(f.split()) for f in frases) / max(1, len(frases))
    notas["frases_curtas"] = 10 if media <= 14 else 6 if media <= 18 else 2
    motivos.append(f"frases com {media:.1f} palavras em média")
    if media > 14:
        consertos.append("Frases mais curtas (até 14 palavras).")

    estimado = len(tudo.split()) / 2.6
    erro = abs(estimado - duracao_alvo_s) / max(1, duracao_alvo_s)
    notas["duracao"] = 15 if erro <= 0.15 else 10 if erro <= 0.3 else 4
    motivos.append(f"duração estimada {estimado:.0f} s para alvo de {duracao_alvo_s} s")
    if erro > 0.15:
        consertos.append(f"Ajuste o texto: ~{round(duracao_alvo_s * 2.6)} palavras.")

    visuais = set()
    for c in cenas:
        if c.arte:
            visuais.add(("tecnica", c.arte.tecnica))
            visuais.add(("camera", c.arte.camera))
            visuais |= {("plano", p.enquadramento) for p in c.arte.planos}
            visuais |= {("camada", cam.tipo) for cam in c.arte.camadas}
    notas["variedade_visual"] = min(15, len(visuais) * 2)
    if len(visuais) < 6:
        consertos.append("Mais variedade visual: planos diferentes, câmeras e tipos de camada.")

    if receita:
        r = obter(receita)
        ritmo = _num(r["campos"].get("producao.ritmo_cena_s"), 0)
        if ritmo:
            ideal = duracao_alvo_s / ritmo
            notas["fiel_ao_estilo"] = 10 if abs(len(cenas) - ideal) <= max(2, ideal * 0.4) else 4
            motivos.append(f"{len(cenas)} cenas; o estilo pede ~{ideal:.0f}")
            if notas["fiel_ao_estilo"] < 10:
                consertos.append(f"Use ~{ideal:.0f} cenas (ritmo de {ritmo} s do estilo).")
        else:
            notas["fiel_ao_estilo"] = 7
    else:
        notas["fiel_ao_estilo"] = 7

    seguranca = 15
    absolutos = sorted({m.group(0).lower() for m in ABSOLUTOS.finditer(tudo)})
    if absolutos:
        seguranca -= 6
        consertos.append(f"Tire afirmações absolutas: {', '.join(absolutos)}.")
    proibidas = [p for p in (palavras_proibidas or []) if p and p.lower() in tudo.lower()]
    if proibidas:
        bloqueios.append(f"palavras proibidas do Molde: {', '.join(proibidas)}")
        seguranca = 0
    com_numero = [f for f in frases if NUMERO.search(f)]
    notas["seguranca"] = seguranca
    if com_numero:
        motivos.append(f"{len(com_numero)} frase(s) com número: confira a fonte antes de publicar")

    ultima = narr[-1] if narr else ""
    notas["fecho"] = 10 if (estruturas.FECHO.search(ultima) or "?" in ultima) else 5
    if notas["fecho"] < 10:
        consertos.append("Feche com pergunta ao público ou chamada.")

    originalidade = 10
    if texto_referencia:
        def trigramas(t):
            p = re.findall(r"\w+", t.lower())
            return {tuple(p[i:i + 3]) for i in range(len(p) - 2)}
        a, b = trigramas(tudo), trigramas(texto_referencia)
        sobra = len(a & b) / max(1, len(a))
        motivos.append(f"{sobra:.0%} das sequências de 3 palavras iguais à referência")
        if sobra > 0.15:
            bloqueios.append("texto parecido demais com a referência (cópia)")
            originalidade = 0
        elif sobra > 0.05:
            originalidade = 5
    notas["originalidade"] = originalidade

    total = sum(notas.values())
    aprovado = total >= NOTA_DE_CORTE and not bloqueios
    return {"nota": total, "nota_de_corte": NOTA_DE_CORTE, "aprovado": aprovado, "notas": notas,
            "motivos": motivos, "consertar": consertos, "bloqueios": bloqueios,
            "decisao": ("aprovado: pode produzir" if aprovado else
                        "reprovado: conserte e avalie de novo" + (f" ({'; '.join(bloqueios)})" if bloqueios else ""))}
