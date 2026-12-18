"""Projeto audiovisual (6.0): a pasta que guarda tudo o que uma produção fez.

Estrutura em `pasta_dados()/projetos/<id>/`:

    projeto.json                 manifesto (cenas, motors, versões, montagem, final)
    cenas/01/
        ficha.json               direção visual da cena (FichaCena)
        assets/                  mídia baixada + .json de licença e crédito
        versoes/v1/              cada reconstrução é uma versão nova; a anterior nunca é apagada
            ficha.json
            motor/               arquivos do motor (cena_3d.json, .ecproj, operacoes.jsonl...)
            render.mp4           o clipe da cena
            previa.jpg / folha.jpg
            avaliacao.json       nota do QA visual (agente/pessoa)
    montagem.fcproj              projeto do FilmCraft (ou montagem.json quando a reserva em FFmpeg monta)
    final.mp4                    vídeo montado
    final.json                   qual motor montou, cenas e versões usadas
"""

from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from lampworks import estilos
from lampworks.direcao_visual import FichaCena
from lampworks.motores import pasta_projetos

ID_VALIDO = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")
SCHEMA = "lampworks.projeto/1"


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _id_unico(titulo: str) -> str:
    base = estilos.slug_de(titulo or "projeto")[:40].strip("-") or "projeto"
    if not ID_VALIDO.match(base):
        base = "projeto"
    raiz = pasta_projetos()
    if not (raiz / base).exists():
        return base
    for i in range(2, 1000):
        candidato = f"{base}-{i}"
        if not (raiz / candidato).exists():
            return candidato
    return f"{base}-{int(datetime.now().timestamp())}"


class Projeto:
    """Um projeto audiovisual em disco. Mantenha sempre `salvar()` depois de alterar."""

    def __init__(self, pasta: Path, dados: dict):
        self.pasta = Path(pasta)
        self.dados = dados

    # ---------- leitura ----------

    @property
    def id(self) -> str:
        return str(self.dados.get("id") or self.pasta.name)

    @property
    def titulo(self) -> str:
        return str(self.dados.get("titulo") or self.id)

    @property
    def formato(self) -> str:
        return str(self.dados.get("formato") or "longo")

    @property
    def largura(self) -> int:
        return int(self.dados.get("largura") or (1080 if self.formato == "short" else 1920))

    @property
    def altura(self) -> int:
        return int(self.dados.get("altura") or (1920 if self.formato == "short" else 1080))

    @property
    def fps(self) -> int:
        return int(self.dados.get("fps") or 30)

    def cena_dir(self, n: int) -> Path:
        return self.pasta / "cenas" / f"{int(n):02d}"

    def _cena(self, n: int) -> dict:
        return self.dados.setdefault("cenas", {}).setdefault(str(int(n)), {
            "n": int(n), "status": "vazia", "motor": None, "versao_atual": None, "versoes": []})

    def cenas(self) -> list[dict]:
        return [self._cena(int(k)) for k in sorted(self.dados.get("cenas", {}), key=lambda x: int(x))]

    def ficha(self, n: int) -> dict | None:
        arq = self.cena_dir(n) / "ficha.json"
        if not arq.exists():
            return None
        try:
            return json.loads(arq.read_text(encoding="utf-8"))
        except ValueError:
            return None

    def versoes(self, n: int) -> list[dict]:
        return list(self._cena(n).get("versoes", []))

    def versao(self, n: int, numero: int | None = None) -> dict | None:
        alvo = numero if numero is not None else self._cena(n).get("versao_atual")
        if alvo is None:
            return None
        return next((v for v in self.versoes(n) if int(v.get("numero", 0)) == int(alvo)), None)

    def versao_dir(self, n: int, numero: int) -> Path:
        return self.cena_dir(n) / "versoes" / f"v{int(numero)}"

    # ---------- escrita ----------

    def salvar(self) -> None:
        self.pasta.mkdir(parents=True, exist_ok=True)
        self.dados["atualizado_em"] = _agora()
        (self.pasta / "projeto.json").write_text(json.dumps(self.dados, ensure_ascii=False, indent=2), encoding="utf-8")

    def salvar_ficha(self, n: int, ficha: FichaCena | dict) -> dict:
        if isinstance(ficha, dict):
            ficha = FichaCena.model_validate(ficha)
        elif not isinstance(ficha, FichaCena):
            raise TypeError("ficha precisa ser FichaCena ou dict")
        n = int(n)
        if n < 1:
            raise ValueError("a cena começa em 1")
        pasta = self.cena_dir(n)
        pasta.mkdir(parents=True, exist_ok=True)
        texto = ficha.model_dump_json(indent=2)
        (pasta / "ficha.json").write_text(texto, encoding="utf-8")
        cena = self._cena(n)
        cena["motor"] = ficha.motor
        cena["plano_b"] = ficha.plano_b
        cena["linguagem"] = ficha.linguagem
        cena["duracao_s"] = ficha.duracao_s
        if cena.get("status") in (None, "vazia"):
            cena["status"] = "dirigida"
        self.salvar()
        return ficha.model_dump()

    def nova_versao(self, n: int, ficha: FichaCena | dict | None = None, motor: str = "",
                    motivo: str = "") -> dict:
        """Cria uma pasta de versão nova (v1, v2...) sem apagar nenhuma anterior."""
        n = int(n)
        cena = self._cena(n)
        versoes = cena.setdefault("versoes", [])
        numero = (max((int(v.get("numero", 0)) for v in versoes), default=0) + 1)
        dir_ = self.versao_dir(n, numero)
        dir_.mkdir(parents=True, exist_ok=True)
        ficha_d = self.ficha(n) if ficha is None else (
            ficha.model_dump() if isinstance(ficha, FichaCena) else dict(ficha))
        if ficha_d is not None:
            (dir_ / "ficha.json").write_text(json.dumps(ficha_d, ensure_ascii=False, indent=2), encoding="utf-8")
        registro = {"numero": numero, "pasta": f"cenas/{n:02d}/versoes/v{numero}", "motor": motor or (ficha_d or {}).get("motor", ""),
                    "motivo": motivo, "status": "produzindo", "criado_em": _agora(), "nota": None, "aprovada": None}
        versoes.append(registro)
        cena["versao_atual"] = numero
        cena["status"] = "produzindo"
        self.salvar()
        return registro

    def atualizar_versao(self, n: int, numero: int, **campos) -> dict:
        cena = self._cena(n)
        for v in cena.setdefault("versoes", []):
            if int(v.get("numero", 0)) == int(numero):
                v.update(campos)
                if campos.get("status") in ("produzida", "erro"):
                    cena["status"] = campos["status"] if campos["status"] != "erro" else "erro"
                if "motor" in campos:
                    cena["motor"] = campos["motor"]
                if "nota" in campos:
                    cena["nota"] = campos["nota"]
                if "aprovada" in campos:
                    cena["aprovada"] = campos["aprovada"]
                self.salvar()
                return v
        raise ValueError(f"versão {numero} não existe na cena {n}")

    def atualizar_cena(self, n: int, **campos) -> dict:
        cena = self._cena(n)
        cena.update(campos)
        self.salvar()
        return cena

    def registrar_montagem(self, dados: dict) -> None:
        self.dados["montagem"] = {**(self.dados.get("montagem") or {}), **dados}
        if dados.get("final"):
            self.dados["final"] = {
                "arquivo": dados.get("saida") or Path(str(dados["final"])).name,
                "motor": dados.get("motor"), "em": dados.get("quando") or _agora(),
                "bytes": dados.get("bytes"),
            }
        self.salvar()

    def resumo(self) -> dict:
        cenas = []
        for c in self.cenas():
            v = self.versao(int(c["n"]))
            cenas.append({
                "n": int(c["n"]), "status": c.get("status"), "motor": c.get("motor"),
                "plano_b": c.get("plano_b"), "linguagem": c.get("linguagem"),
                "versao_atual": c.get("versao_atual"), "versoes": len(c.get("versoes", [])),
                "nota": c.get("nota"), "aprovada": c.get("aprovada"),
                "motor_usado": (v or {}).get("motor"), "erro": (v or {}).get("erro"),
            })
        return {"id": self.id, "titulo": self.titulo, "formato": self.formato,
                "resolucao": [self.largura, self.altura], "fps": self.fps, "pasta": str(self.pasta),
                "cenas": cenas, "montagem": self.dados.get("montagem"), "final": self.dados.get("final"),
                "criado_em": self.dados.get("criado_em"), "atualizado_em": self.dados.get("atualizado_em")}


def criar(titulo: str, formato: str = "longo", largura: int | None = None, altura: int | None = None,
          fps: int = 30, descricao: str = "", molde_id: int | None = None) -> Projeto:
    """Cria um projeto audiovisual vazio (as cenas entram depois, com dirigir_cena)."""
    formato = (formato or "longo").lower()
    if formato not in ("longo", "short"):
        raise ValueError("formato precisa ser 'longo' ou 'short'")
    l = int(largura or (1080 if formato == "short" else 1920))
    a = int(altura or (1920 if formato == "short" else 1080))
    if not (64 <= l <= 7680 and 64 <= a <= 7680):
        raise ValueError("resolução fora do intervalo aceito (64 a 7680)")
    pid = _id_unico(titulo)
    pasta = pasta_projetos() / pid
    (pasta / "cenas").mkdir(parents=True, exist_ok=True)
    dados = {"schema": SCHEMA, "id": pid, "titulo": (titulo or "Projeto").strip()[:160], "formato": formato,
             "largura": l, "altura": a, "fps": int(fps), "descricao": (descricao or "")[:600],
             "molde_id": molde_id, "criado_em": _agora(), "atualizado_em": _agora(), "cenas": {},
             "montagem": None, "final": None}
    proj = Projeto(pasta, dados)
    proj.salvar()
    return proj


def obter(pid: str) -> Projeto | None:
    pid = str(pid or "")
    if not ID_VALIDO.match(pid):
        return None
    pasta = pasta_projetos() / pid
    arq = pasta / "projeto.json"
    if not arq.is_file():
        return None
    try:
        dados = json.loads(arq.read_text(encoding="utf-8"))
    except ValueError:
        return None
    return Projeto(pasta, dados)


def exigir(pid: str) -> Projeto:
    proj = obter(pid)
    if proj is None:
        raise ValueError(f"Projeto não encontrado: {pid}")
    return proj


def listar() -> list[Projeto]:
    saida: list[Projeto] = []
    for pasta in sorted(pasta_projetos().iterdir()):
        if pasta.is_dir() and (pasta / "projeto.json").is_file():
            proj = obter(pasta.name)
            if proj is not None:
                saida.append(proj)
    saida.sort(key=lambda p: p.dados.get("atualizado_em") or "", reverse=True)
    return saida


def apagar(pid: str) -> bool:
    proj = obter(pid)
    if proj is None:
        return False
    shutil.rmtree(proj.pasta)
    return True
