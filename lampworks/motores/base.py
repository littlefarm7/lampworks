"""Camada de motores (6.0): a mesma interface para todo software que produz uma cena.

O LampWorks deixou de desenhar o vídeo: ele coordena motores reais (Blender, EffectCraft,
AniCraft, FilmCraft, HyperFrames, FFmpeg, bancos de imagem/vídeo e acervos 3D). Cada motor é um
adaptador com a mesma interface:

    detectar()          instalado? versão? CLI? MCP? o que falta?
    capacidades()       o que este motor sabe fazer (operações e formatos)
    criar_projeto()     prepara a pasta do motor dentro da cena
    executar(ops)       roda operações declarativas e registra cada uma no log
    previa(t)           um quadro (ou folha de quadros) para olhar antes do render final
    renderizar(perfil)  o arquivo final (vídeo ou quadro)
    erros()             falhas registradas no log do projeto
    cancelar()          pede para parar entre uma operação e outra

Regra de segurança: todo caminho vindo de fora passa por `resolver_caminho`, que só aceita
caminhos relativos e dentro da pasta do projeto (caixa de areia). Motor externo nunca recebe
código do agente: só operações declaradas e validadas pelo adaptador.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Pasta onde ficam os projetos audiovisuais (6.0), relativa à pasta de dados.
SUBPASTA_PROJETOS = "projetos"


class ErroMotor(Exception):
    """Falha de um motor (operação inválida, arquivo fora da caixa de areia, render falhou)."""


class MotorNaoInstalado(ErroMotor):
    """O motor existe no LampWorks, mas o programa não está instalado neste computador."""

    def __init__(self, nome: str, motivo: str = "", como_instalar: str = ""):
        self.motor = nome
        self.motivo = motivo
        self.como_instalar = como_instalar
        texto = f"O motor '{nome}' não está instalado"
        if motivo:
            texto += f": {motivo}"
        if como_instalar:
            texto += f". Como instalar: {como_instalar}"
        super().__init__(texto)


def resolver_caminho(pasta: Path | str, relativo: str | Path) -> Path:
    """Caixa de areia: resolve `relativo` dentro de `pasta` e recusa qualquer fuga.

    Recusa caminho absoluto, `..`, e link simbólico que aponte para fora da pasta. É por aqui que
    passam TODOS os caminhos de mídia, projeto e saída entregues aos motores externos.
    """
    raiz = Path(pasta).resolve()
    bruto = str(relativo).replace("\\", "/")
    if not bruto.strip():
        raise ErroMotor("caminho vazio")
    if Path(bruto).is_absolute() or bruto.startswith("/") or (len(bruto) > 1 and bruto[1] == ":"):
        raise ErroMotor(f"caminho precisa ser relativo à pasta do projeto: {relativo}")
    alvo = (raiz / bruto).resolve()
    try:
        alvo.relative_to(raiz)
    except ValueError:
        raise ErroMotor(f"caminho sai da pasta do projeto: {relativo}") from None
    return alvo


@dataclass
class Operacao:
    """Uma operação declarativa para um motor: `op` + parâmetros nomeados."""

    op: str
    params: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def de(cls, valor: "Operacao | dict") -> "Operacao":
        if isinstance(valor, Operacao):
            return valor
        if isinstance(valor, dict):
            op = str(valor.get("op") or "").strip()
            if not op:
                raise ErroMotor("operação sem 'op'")
            params = dict(valor.get("params") or {})
            for k, v in valor.items():
                if k not in ("op", "params"):
                    params.setdefault(k, v)
            return cls(op, params)
        raise ErroMotor(f"operação inválida: {valor!r}")

    def dict(self) -> dict:
        return {"op": self.op, **self.params}


class Motor:
    """Base dos adaptadores. Subclasses definem NOME, OPERACOES, CAPACIDADES e os métodos."""

    nome: str = ""
    titulo: str = ""
    descricao: str = ""
    licenca: str = ""
    site: str = ""
    # operação -> descrição curta (o que o agente pode mandar)
    OPERACOES: dict[str, str] = {}
    CAPACIDADES: list[str] = []

    # ---------- detecção ----------

    def binario(self) -> str | None:
        """Caminho do executável do motor, ou None."""
        return None

    def _versao(self, caminho: str, args: list[str] | None = None) -> str | None:
        try:
            proc = subprocess.run([caminho, *(args or ["--version"])], capture_output=True, text=True, timeout=15)
        except (OSError, subprocess.TimeoutExpired):
            return None
        saida = (proc.stdout or proc.stderr or "").strip()
        return saida.splitlines()[0][:120] if saida else None

    def detectar(self) -> dict:
        """Estado neste computador: instalado, versão, CLI, MCP e o que falta."""
        caminho = self.binario()
        instalado = bool(caminho)
        faltando = [] if instalado else [f"programa '{self.titulo or self.nome}' não encontrado"]
        return {
            "motor": self.nome,
            "titulo": self.titulo,
            "descricao": self.descricao,
            "licenca": self.licenca,
            "site": self.site,
            "instalado": instalado,
            "versao": self._versao(caminho) if caminho else None,
            "cli": caminho,
            "mcp": False,
            "faltando": faltando,
            "motivo": "" if instalado else faltando[0],
        }

    def capacidades(self) -> dict:
        return {"operacoes": sorted(self.OPERACOES), "capacidades": list(self.CAPACIDADES)}

    def exigir_instalado(self) -> str:
        estado = self.detectar()
        if not estado["instalado"]:
            raise MotorNaoInstalado(self.nome, estado.get("motivo", ""), self.site or "veja a aba Motores")
        return str(estado["cli"])

    # ---------- projeto e log ----------

    def pasta_motor(self, projeto: Path) -> Path:
        pasta = Path(projeto) / "motor"
        pasta.mkdir(parents=True, exist_ok=True)
        return pasta

    def criar_projeto(self, projeto: Path, **kwargs) -> dict:
        """Prepara a pasta do motor dentro do projeto (subclasse pode criar o arquivo do motor)."""
        pasta = self.pasta_motor(projeto)
        info = {"motor": self.nome, "pasta": str(pasta), "params": kwargs, "criado_em": time.time()}
        (pasta / "motor.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
        return info

    def _log(self, projeto: Path, registro: dict) -> None:
        arq = self.pasta_motor(projeto) / "operacoes.jsonl"
        with arq.open("a", encoding="utf-8") as f:
            f.write(json.dumps({**registro, "quando": round(time.time(), 3)}, ensure_ascii=False) + "\n")

    def _cancelado(self, projeto: Path) -> bool:
        return (self.pasta_motor(projeto) / "cancelar.flag").exists()

    def cancelar(self, projeto: Path) -> dict:
        """Pede para parar: o motor para antes da próxima operação e registra no log."""
        pasta = self.pasta_motor(projeto)
        (pasta / "cancelar.flag").write_text("1", encoding="utf-8")
        self._log(projeto, {"op": "cancelar", "ok": True})
        return {"motor": self.nome, "cancelado": True}

    def limpar_cancelamento(self, projeto: Path) -> None:
        flag = self.pasta_motor(projeto) / "cancelar.flag"
        if flag.exists():
            flag.unlink()

    # ---------- operações ----------

    def _validar(self, operacao: Operacao) -> None:
        if operacao.op not in self.OPERACOES:
            raise ErroMotor(
                f"o motor '{self.nome}' não sabe fazer '{operacao.op}'. "
                f"Operações aceitas: {', '.join(sorted(self.OPERACOES)) or 'nenhuma'}"
            )

    def executar(self, projeto: Path, operacoes: list["Operacao | dict"]) -> list[dict]:
        """Valida e roda as operações em ordem, registrando cada uma no log do motor."""
        projeto = Path(projeto)
        if self._cancelado(projeto):
            self._log(projeto, {"op": "executar", "ok": False, "erro": "cancelado antes de começar"})
            return [{"op": "executar", "ok": False, "erro": "cancelado"}]
        saida: list[dict] = []
        for bruta in operacoes:
            op = Operacao.de(bruta)
            registro: dict[str, Any] = {"op": op.op, "params": op.params}
            try:
                self._validar(op)
                resultado = self._executar_uma(projeto, op)
                registro.update({"ok": True, "resultado": resultado if isinstance(resultado, (dict, list, str, int, float, type(None))) else str(resultado)})
                if isinstance(resultado, dict):
                    registro["resultado"] = resultado
                else:
                    registro["resultado"] = {"valor": registro["resultado"]}
            except ErroMotor as e:
                registro.update({"ok": False, "erro": str(e)})
            except Exception as e:  # falha de motor nunca derruba a fila inteira sem registro
                registro.update({"ok": False, "erro": f"{type(e).__name__}: {e}"})
            self._log(projeto, registro)
            saida.append({"op": op.op, "ok": registro["ok"], **({"resultado": registro.get("resultado")} if registro["ok"] else {"erro": registro["erro"]})})
            if not registro["ok"]:
                break
            if self._cancelado(projeto):
                self._log(projeto, {"op": "cancelar", "ok": False, "erro": "interrompido pelo cancelamento"})
                saida.append({"op": "cancelar", "ok": False, "erro": "interrompido"})
                break
        return saida

    def _executar_uma(self, projeto: Path, op: Operacao) -> Any:  # pragma: no cover - subclasses implementam
        raise ErroMotor(f"motor '{self.nome}' não implementa a operação '{op.op}'")

    # ---------- prévia e render ----------

    def previa(self, projeto: Path, t: float = 0.0, **kwargs) -> Path:  # pragma: no cover
        raise MotorNaoInstalado(self.nome, "este motor não gera prévia sozinho", self.site)

    def renderizar(self, projeto: Path, perfil: str = "padrao", **kwargs) -> Path:  # pragma: no cover
        raise MotorNaoInstalado(self.nome, "este motor não renderiza sozinho", self.site)

    # ---------- erros ----------

    def erros(self, projeto: Path) -> list[dict]:
        arq = Path(projeto) / "motor" / "operacoes.jsonl"
        if not arq.exists():
            return []
        erros = []
        for linha in arq.read_text(encoding="utf-8").splitlines():
            try:
                registro = json.loads(linha)
            except ValueError:
                continue
            if registro.get("ok") is False:
                erros.append(registro)
        return erros


def rodar_comando(comando: list[str], cwd: Path, tempo: int = 600, entrada: str | None = None,
                  ambiente: dict | None = None) -> subprocess.CompletedProcess:
    """Roda um executável com timeout, sem shell, guardando stdout/stderr como texto."""
    try:
        return subprocess.run(comando, cwd=str(cwd), capture_output=True, text=True, timeout=tempo,
                              input=entrada, env=ambiente)
    except FileNotFoundError as e:
        raise MotorNaoInstalado(Path(comando[0]).name, "executável não encontrado") from e
    except subprocess.TimeoutExpired as e:
        raise ErroMotor(f"'{Path(comando[0]).name}' demorou mais de {tempo} s e foi interrompido") from e


def copiar_para(origem: Path, projeto: Path, relativo: str | Path) -> Path:
    """Copia um arquivo para dentro da pasta do projeto (destino validado pela caixa de areia)."""
    destino = resolver_caminho(projeto, relativo)
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(origem, destino)
    return destino
