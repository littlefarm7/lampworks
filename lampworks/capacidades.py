"""Capacidades do LampWorks (4.0): o que o estúdio sabe fazer, com prova.

- Nativas: os motores do app (personagens, gráficos, 3D no Blender, ambiências...). Já testadas pela suíte.
- Plugins: técnicas novas que o agente aprende. O agente escreve um arquivo `capacidade.py` com uma função
  `quadro(t, duracao, largura, altura, params)` que devolve uma imagem RGBA (Pillow), ou `svg(...)` que devolve
  um SVG. O código só roda depois que a PESSOA aprova (o hash do código aprovado fica gravado; se o código
  mudar, precisa aprovar de novo). Roda num processo separado, sem as chaves do app no ambiente, com limite
  de memória e tempo. Não é uma sandbox completa: por isso a aprovação da pessoa é obrigatória.

Ciclo: pesquisando → experimental (código salvo) → teste real (demo renderizada) → validada (o diretor olhou
a demo e aprovou) ou reprovada. Só capacidade validada entra em produção.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from pydantic import BaseModel, Field
from sqlmodel import select

from lampworks import midia
from lampworks.config import pasta_dados
from lampworks.db import Capacidade, agora, sessao

SLUG = re.compile(r"^[a-z][a-z0-9_]{2,40}$")
LIMITE_MEMORIA = 3 * 1024 ** 3  # 3 GB por processo de plugin
TEMPO_QUADRO_S = 30

NATIVAS = [
    ("camadas_svg", "Camadas SVG animadas", "animação 2D", "Desenho vetorial em camadas com paralaxe, câmera, "
     "entradas e movimentos."),
    ("personagem_2d", "Personagem 2D", "animação 2D", "Boneco com ações (andar, correr, apontar, falar...), "
     "6 expressões e boca sincronizada."),
    ("planos_e_cortes", "Planos e cortes", "edição", "Geral, médio, close e detalhe com foco, inclinação e corte seco."),
    ("grafico_barras", "Gráfico de barras animado", "motion graphics", "Barras que crescem, horizontais ou verticais."),
    ("grafico_linha", "Gráfico de linha animado", "motion graphics", "Linha que se desenha com área."),
    ("contador", "Contador", "motion graphics", "Número que sobe até o valor."),
    ("texto_cinetico", "Texto cinético", "motion graphics", "Máquina de escrever, palavras, subir, escala, letras."),
    ("mapa_rota", "Mapa com rota", "motion graphics", "Pontos e rota que se desenha."),
    ("linha_do_tempo", "Linha do tempo", "motion graphics", "Eventos que aparecem em sequência."),
    ("hud", "HUD", "motion graphics", "Alvo, scanner, grade e radar."),
    ("particulas_2d", "Partículas 2D", "efeitos", "Fumaça, poeira, chuva, neve, faíscas, brasas, bolhas, vapor."),
    ("cena_3d_blender", "Cena 3D no Blender", "animação 3D", "Ambientes, boneco que anda, modelos importados, luzes, "
     "névoa, partículas, travelling, órbita e foco. Precisa do Blender."),
    ("ambiencias", "Ambiências", "áudio", "Vento, chuva, fábrica, noite, oceano, cidade, fogo, caverna."),
    ("trilha_original", "Trilha original sintetizada", "áudio", "Música por clima com camada de tensão."),
    ("efeitos_sonoros", "Efeitos sonoros sintetizados", "áudio", "Whoosh, impacto, clique, mecânico, sino, vapor..."),
    ("hyperframes_html", "HyperFrames local (HTML → MP4)", "motion graphics", "Composições HTML animadas com GSAP "
     "renderizadas no Chrome local + FFmpeg, sem conta da HeyGen. Precisa de Node.js 22.19+ (hyperframes_status)."),
    ("acabamento_cor", "Looks e acabamento", "pós-produção", "Looks de cor, granulação, vinheta, barras, marca d'água."),
]


def pasta_capacidades() -> Path:
    p = pasta_dados() / "capacidades"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _hash(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def semear_nativas() -> None:
    with sessao() as s:
        existentes = {c.slug for c in s.exec(select(Capacidade))}
        for slug, titulo, cat, desc in NATIVAS:
            if slug not in existentes:
                s.add(Capacidade(slug=slug, titulo=titulo, categoria=cat, descricao=desc, tipo="nativa",
                                 status="validada", testes=json.dumps([{"quando": agora().isoformat(), "ok": True,
                                                                        "detalhe": "coberta pela suíte de testes do app"}])))
        s.commit()


def obter(slug: str) -> Capacidade | None:
    semear_nativas()
    with sessao() as s:
        return s.exec(select(Capacidade).where(Capacidade.slug == slug)).first()


def listar(status: str | None = None) -> list[Capacidade]:
    semear_nativas()
    with sessao() as s:
        q = select(Capacidade).order_by(Capacidade.tipo, Capacidade.slug)
        if status:
            q = q.where(Capacidade.status == status)
        return list(s.exec(q))


def para_dict(c: Capacidade, codigo: bool = False) -> dict:
    d = {"slug": c.slug, "titulo": c.titulo, "categoria": c.categoria, "descricao": c.descricao, "tipo": c.tipo,
         "status": c.status, "versao": c.versao, "parametros": json.loads(c.parametros or "{}"),
         "dependencias": json.loads(c.dependencias or "[]"), "limitacoes": c.limitacoes,
         "fontes": json.loads(c.fontes or "[]"), "testes": json.loads(c.testes or "[]")[-5:], "demo": c.demo,
         "aprovada_pela_pessoa": c.tipo == "nativa" or (bool(c.aprovada_hash) and c.aprovada_hash == c.codigo_hash)}
    if codigo and c.tipo == "plugin":
        arq = pasta_capacidades() / c.slug / "capacidade.py"
        d["codigo"] = arq.read_text(encoding="utf-8") if arq.exists() else ""
    return d


# ---------- propor (o agente escreve o código) ----------

class Proposta(BaseModel):
    slug: str = Field(description="nome curto: letras minúsculas, números e _ (ex.: terminal_ascii)")
    titulo: str = Field(min_length=3, max_length=80)
    categoria: str = Field(min_length=2, max_length=60)
    descricao: str = Field(min_length=10, max_length=1500)
    codigo: str = Field(min_length=40, max_length=120_000, description="conteúdo de capacidade.py")
    parametros: dict = Field(default_factory=dict, description="exemplo de parâmetros para o teste")
    dependencias: list[str] = Field(default_factory=list, description="pacotes além de numpy, Pillow e resvg")
    limitacoes: str = Field("", max_length=1500)
    fontes: list[dict] = Field(default_factory=list, description="[{url, titulo}] de onde veio a técnica")


PROIBIDO = re.compile(r"\b(subprocess|socket|shutil\.rmtree|os\.system|os\.remove|os\.unlink|ctypes|"
                      r"keyring|requests|httpx|urllib|__import__\(|eval\(|exec\()")


def propor(dados: dict) -> dict:
    p = Proposta.model_validate(dados)
    if not SLUG.match(p.slug):
        raise ValueError("slug inválido: use letras minúsculas, números e _ (3 a 41 caracteres).")
    if any(s == p.slug for s, *_ in NATIVAS):
        raise ValueError("Esse nome é de uma capacidade nativa.")
    if "def quadro(" not in p.codigo and "def svg(" not in p.codigo:
        raise ValueError("O código precisa ter def quadro(t, duracao, largura, altura, params) ou def svg(...).")
    achados = sorted(set(m.group(0) for m in PROIBIDO.finditer(p.codigo)))
    if achados:
        raise ValueError(f"O código usa recursos proibidos num plugin de imagem: {', '.join(achados)}. "
                         "Plugins só desenham quadros: sem rede, sem processos e sem apagar arquivos.")
    compile(p.codigo, f"{p.slug}/capacidade.py", "exec")  # erro de sintaxe aparece já
    pasta = pasta_capacidades() / p.slug
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "capacidade.py").write_text(p.codigo, encoding="utf-8")
    h = _hash(p.codigo)
    semear_nativas()
    with sessao() as s:
        c = s.exec(select(Capacidade).where(Capacidade.slug == p.slug)).first()
        if c is None:
            c = Capacidade(slug=p.slug, titulo=p.titulo)
        elif c.codigo_hash != h:
            c.versao += 1
        c.titulo, c.categoria, c.descricao = p.titulo, p.categoria, p.descricao
        c.parametros = json.dumps(p.parametros, ensure_ascii=False)
        c.dependencias = json.dumps(p.dependencias, ensure_ascii=False)
        c.limitacoes, c.fontes = p.limitacoes, json.dumps(p.fontes, ensure_ascii=False)
        c.tipo, c.status, c.codigo_hash = "plugin", "experimental", h
        c.atualizado_em = agora()
        s.add(c)
        s.commit()
        s.refresh(c)
        aprovada = c.aprovada_hash == h
    return {"slug": p.slug, "status": "experimental", "versao": c.versao, "aprovada_pela_pessoa": aprovada,
            "depois": "Mostre o código à pessoa e peça a aprovação (aprovar_capacidade). Depois rode testar_capacidade."
            if not aprovada else "Código igual ao aprovado: rode testar_capacidade."}


def aprovar(slug: str) -> dict:
    """A PESSOA aprova o código atual do plugin (tela do Lab, CLI ou confirmação explícita no chat)."""
    c = obter(slug)
    if c is None or c.tipo != "plugin":
        raise ValueError("Capacidade não encontrada ou não é um plugin.")
    with sessao() as s:
        c = s.exec(select(Capacidade).where(Capacidade.slug == slug)).first()
        c.aprovada_hash = c.codigo_hash
        c.atualizado_em = agora()
        s.add(c)
        s.commit()
    return {"slug": slug, "aprovada_pela_pessoa": True}


def _registrar_teste(slug: str, teste: dict, **campos) -> None:
    with sessao() as s:
        c = s.exec(select(Capacidade).where(Capacidade.slug == slug)).first()
        testes = json.loads(c.testes or "[]")
        testes.append(teste)
        c.testes = json.dumps(testes[-30:], ensure_ascii=False)
        for k, v in campos.items():
            setattr(c, k, v)
        c.atualizado_em = agora()
        s.add(c)
        s.commit()


# ---------- execução isolada ----------

def _ambiente_limpo() -> dict:
    proibidas = ("KEY", "TOKEN", "SECRET", "PASS", "CLIENT", "COOKIE", "AUTH")
    env = {k: v for k, v in os.environ.items() if not any(p in k.upper() for p in proibidas)}
    extra = pasta_dados() / "ferramentas" / "site"
    if extra.exists():
        env["PYTHONPATH"] = str(extra)
    return env


def _comando() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "capacidade-rodar"]
    return [sys.executable, "-m", "lampworks.capacidades"]


def _limites():  # pragma: no cover - só em POSIX
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (LIMITE_MEMORIA, LIMITE_MEMORIA))
    except (ImportError, ValueError, OSError):
        pass


class Processo:
    """Plugin rodando num processo separado; devolve quadros RGBA sob demanda (acesso em qualquer ordem)."""

    def __init__(self, slug: str, params: dict, largura: int, altura: int, duracao: float):
        c = obter(slug)
        if c is None:
            raise ValueError(f"Capacidade {slug} não existe.")
        if c.tipo != "plugin":
            raise ValueError(f"{slug} é nativa: use a primitiva/motor dela.")
        if not c.aprovada_hash or c.aprovada_hash != c.codigo_hash:
            raise PermissionError(f"A capacidade {slug} ainda não foi aprovada pela pessoa (ou o código mudou).")
        arq = pasta_capacidades() / slug / "capacidade.py"
        if _hash(arq.read_text(encoding="utf-8")) != c.aprovada_hash:
            raise PermissionError(f"O código de {slug} no disco não é o aprovado.")
        self.largura, self.altura = largura, altura
        self.tmp = tempfile.TemporaryDirectory(prefix="lw_cap_")
        cfg = {"arquivo": str(arq), "params": params, "largura": largura, "altura": altura, "duracao": duracao}
        self.proc = subprocess.Popen(_comando() + [json.dumps(cfg)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, cwd=self.tmp.name, env=_ambiente_limpo(),
                                     preexec_fn=_limites if os.name == "posix" else None)
        self._trava = threading.Lock()

    def quadro(self, t: float):
        from PIL import Image

        n = self.largura * self.altura * 4
        with self._trava:
            if self.proc.poll() is not None:
                raise RuntimeError(f"O plugin parou: {self.proc.stderr.read().decode(errors='replace')[-600:]}")
            self.proc.stdin.write(f"{t:.4f}\n".encode())
            self.proc.stdin.flush()
            vigia = threading.Timer(TEMPO_QUADRO_S, self.proc.kill)
            vigia.start()
            try:
                dados = self.proc.stdout.read(n)
            finally:
                vigia.cancel()
        if len(dados) != n:
            erro = self.proc.stderr.read().decode(errors="replace")[-800:] if self.proc.poll() is not None else ""
            raise RuntimeError(f"O plugin não devolveu o quadro em {t:.2f} s. {erro}")
        return Image.frombuffer("RGBA", (self.largura, self.altura), dados, "raw", "RGBA", 0, 1)

    def fechar(self) -> None:
        try:
            if self.proc.poll() is None:
                self.proc.stdin.close()
                self.proc.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            self.proc.kill()
        self.tmp.cleanup()

    def __del__(self):  # pragma: no cover
        try:
            self.fechar()
        except Exception:
            pass


def _servir(cfg_json: str) -> None:
    """Lado do processo do plugin: lê tempos no stdin e escreve quadros RGBA no stdout."""
    import importlib.util

    from PIL import Image

    cfg = json.loads(cfg_json)
    spec = importlib.util.spec_from_file_location("capacidade_plugin", cfg["arquivo"])
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    w, h, dur, params = cfg["largura"], cfg["altura"], cfg["duracao"], cfg["params"]
    saida = sys.stdout.buffer
    for linha in sys.stdin:
        t = float(linha.strip() or 0)
        if hasattr(mod, "quadro"):
            img = mod.quadro(t, dur, w, h, params)
        else:
            from lampworks.producao import motor2d

            img = motor2d.rasterizar(mod.svg(t, dur, w, h, params), w, h)
        if not isinstance(img, Image.Image):
            raise TypeError("quadro() precisa devolver uma imagem Pillow")
        img = img.convert("RGBA")
        if img.size != (w, h):
            img = img.resize((w, h))
        saida.write(img.tobytes())
        saida.flush()


# ---------- teste real ----------

def testar(slug: str, params: dict | None = None, largura: int = 640, altura: int = 360, duracao: float = 3.0,
           fps: int = 12) -> dict:
    """Renderiza uma demo de verdade, mede se anima e grava o resultado. Não valida sozinho: o diretor olha."""
    c = obter(slug)
    if c is None:
        raise ValueError("Capacidade não encontrada.")
    params = params if params is not None else json.loads(c.parametros or "{}")
    pasta = pasta_capacidades() / slug / "testes" / time.strftime("%Y%m%d-%H%M%S")
    pasta.mkdir(parents=True, exist_ok=True)
    inicio = time.monotonic()
    import numpy as np
    from PIL import Image

    proc = Processo(slug, params, largura, altura, duracao)
    n = max(2, int(duracao * fps))
    quadros_png, difs, cobertura, mudados = [], [], [], []
    erro = ""
    anterior = None
    video = pasta / "demo.mp4"
    cmd = [midia._binario("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt",
           "rgb24", "-s", f"{largura}x{altura}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p",
           "-preset", "veryfast", str(video)]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for i in range(n):
            img = proc.quadro(i / fps)
            fundo = Image.new("RGBA", img.size, (24, 24, 24, 255))
            fundo.alpha_composite(img)
            rgb = fundo.convert("RGB")
            enc.stdin.write(rgb.tobytes())
            arr = np.asarray(rgb, dtype=np.float32)
            cobertura.append(float((np.asarray(img)[..., 3] > 8).mean()))
            if anterior is not None:
                delta = np.abs(arr - anterior).max(axis=2)
                difs.append(float(delta.mean() / 255))
                mudados.append(float((delta > 12).mean()))
            anterior = arr
            if i in (0, n // 3, 2 * n // 3, n - 1):
                arq = pasta / f"quadro_{i:03d}.png"
                rgb.save(arq)
                quadros_png.append(str(arq))
    except Exception as e:  # o erro do plugin vira resultado do teste
        erro = f"{type(e).__name__}: {e}"
    finally:
        proc.fechar()
        enc.stdin.close()
        enc.wait()
    seg = time.monotonic() - inicio
    # anima se a imagem muda em média, OU se em pelo menos 1/4 das trocas de quadro alguma coisa muda de
    # verdade (texto digitado sobre fundo liso muda poucos pixels, mas muda)
    pares_mudando = float(np.mean([m > 0.0002 for m in mudados])) if mudados else 0.0
    anima = bool(difs) and (float(np.mean(difs)) > 0.002 or pares_mudando >= 0.25)
    visivel = bool(cobertura) and float(np.mean(cobertura)) > 0.01
    ok = not erro and anima and visivel
    teste = {"quando": agora().isoformat(), "ok": ok, "erro": erro, "anima": anima, "visivel": visivel,
             "movimento_medio": round(float(np.mean(difs)), 4) if difs else 0,
             "pixels_que_mudam_pct": round(100 * float(np.mean(mudados)), 3) if mudados else 0,
             "quadros_com_mudanca_pct": round(100 * pares_mudando, 1),
             "cobertura_media": round(float(np.mean(cobertura)), 3) if cobertura else 0,
             "segundos_por_quadro": round(seg / max(1, len(cobertura)), 3), "demo": str(video) if not erro else "",
             "quadros": quadros_png, "resolucao": [largura, altura]}
    _registrar_teste(slug, teste, demo=str(video) if ok else c.demo)
    teste["depois"] = ("Olhe os quadros e a demo; se estiver bom, chame validar_capacidade(aprovado=true) com o "
                       "que viu." if ok else "Corrija o código com propor_capacidade (vai precisar de nova aprovação).")
    return teste


def validar(slug: str, aprovado: bool, nota: str, evidencias: list[str] | None = None) -> dict:
    """Decisão do diretor depois de olhar a demo. Só valida se houver teste real com sucesso."""
    c = obter(slug)
    if c is None:
        raise ValueError("Capacidade não encontrada.")
    testes = json.loads(c.testes or "[]")
    if aprovado and not (testes and testes[-1].get("ok")):
        raise ValueError("Sem teste real com sucesso: rode testar_capacidade antes de validar.")
    _registrar_teste(slug, {"quando": agora().isoformat(), "ok": aprovado, "revisao": nota[:800],
                            "evidencias": (evidencias or [])[:10]},
                     status="validada" if aprovado else "reprovada")
    return {"slug": slug, "status": "validada" if aprovado else "reprovada"}


def disponivel_para_producao(slug: str) -> str | None:
    """None se pode usar; senão o motivo."""
    c = obter(slug)
    if c is None:
        return f"capacidade {slug} não existe"
    if c.tipo == "plugin" and (not c.aprovada_hash or c.aprovada_hash != c.codigo_hash):
        return f"capacidade {slug} ainda não aprovada pela pessoa"
    if c.status != "validada":
        return f"capacidade {slug} está '{c.status}', não validada"
    return None


if __name__ == "__main__":  # processo do plugin
    _servir(sys.argv[1])
