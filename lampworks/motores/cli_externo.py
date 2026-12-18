"""Base comum dos motores externos (FilmCraft, EffectCraft, AniCraft).

São programas alfa, instalados numa versão fixa na pasta do LampWorks. O adaptador:
- encontra o executável (pasta do LampWorks, PATH ou variável LAMPWORKS_<NOME>_CLI);
- roda o CLI sem shell, sempre com o diretório de trabalho na pasta do projeto;
- valida todo caminho antes de passar ao programa (caixa de areia);
- transforma saída JSON em dicionário e erro em `ErroMotor` com a última parte do stderr.
"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from lampworks.config import pasta_dados
from lampworks.motores import instalacao
from lampworks.motores.base import ErroMotor, Motor, Operacao, resolver_caminho, rodar_comando


class MotorCli(Motor):
    BINARIO: str = ""
    REPO: str = ""
    VERSAO_FIXA: str = ""

    def __init__(self) -> None:
        info = instalacao.MOTORES_EXTERNOS.get(self.nome, {})
        self.titulo = self.titulo or info.get("titulo", self.nome)
        self.descricao = self.descricao or info.get("descricao", "")
        self.licenca = self.licenca or info.get("licenca", "")
        self.site = self.site or info.get("site", "")
        self.REPO = self.REPO or info.get("repo", "")
        self.VERSAO_FIXA = self.VERSAO_FIXA or info.get("versao", "")
        if not self.BINARIO:
            self.BINARIO = info.get("binario", "")

    def _env_override(self) -> str | None:
        valor = os.environ.get(f"LAMPWORKS_{self.nome.upper()}_CLI") or ""
        if valor and Path(valor).is_file():
            return valor
        return None

    def binario(self) -> str | None:
        if self._env_override():
            return self._env_override()
        if self.nome in instalacao.MOTORES_EXTERNOS:
            proprio = instalacao.pasta_motor(self.nome) / "bin" / (self.BINARIO + (".exe" if os.name == "nt" else ""))
            if proprio.is_file():
                return str(proprio)
            registro = instalacao.registro_instalado(self.nome) or {}
            if registro.get("binario") and Path(registro["binario"]).is_file():
                return registro["binario"]
        achado = shutil.which(self.BINARIO)
        if achado:
            return achado
        # pacotes extraídos sem instalar: procura em ferramentas/<nome>
        if self.nome in instalacao.MOTORES_EXTERNOS:
            base = instalacao.pasta_motor(self.nome)
            if base.exists():
                achado_bin = instalacao._achar_binario(base, self.BINARIO)
                if achado_bin:
                    return str(achado_bin)
        return None

    def detectar(self) -> dict:
        estado = super().detectar()
        fixa = self.VERSAO_FIXA or (instalacao.MOTORES_EXTERNOS.get(self.nome) or {}).get("versao")
        estado.update({
            "mcp": True,
            "mcp_comando": [estado["cli"], *self.mcp_args()] if estado["cli"] else None,
            "versao_fixa": fixa,
            "instalavel": self.nome in instalacao.MOTORES_EXTERNOS,
            "tamanho_mb": instalacao.TAMANHOS_MB.get(self.nome),
            "aviso": "projeto em alfa: versão fixa + testes do adaptador + reserva em FFmpeg",
        })
        if not estado["instalado"]:
            estado["faltando"] = [f"{self.titulo} {fixa} (instale pela aba Motores, CLI ou ferramenta instalar_motor)"]
            estado["motivo"] = estado["faltando"][0]
        return estado

    def mcp_args(self) -> list[str]:
        return ["mcp", "--headless"]

    def _rodar(self, projeto: Path, args: list[str], tempo: int = 900, entrada: str | None = None):
        exe = self.exigir_instalado()
        return rodar_comando([exe, *args], cwd=Path(projeto).resolve(), tempo=tempo, entrada=entrada)

    def _json(self, proc, padrao: str = "") -> dict:
        saida = (proc.stdout or "").strip()
        if not saida:
            return {"saida": (proc.stderr or padrao or "")[-500:]}
        try:
            dado = json.loads(saida)
            return dado if isinstance(dado, dict) else {"resultado": dado}
        except ValueError:
            pass
        for linha in reversed(saida.splitlines()):
            linha = linha.strip()
            if linha.startswith("{"):
                try:
                    dado = json.loads(linha)
                    return dado if isinstance(dado, dict) else {"resultado": dado}
                except ValueError:
                    continue
        return {"saida": saida[-2000:]}

    def _validar_caminhos(self, projeto: Path, params: dict, chaves=("caminho", "arquivo", "origem", "destino",
                                                                     "entrada", "saida", "path", "out")) -> dict:
        """Valida parâmetros que parecem caminhos: precisam ficar dentro da pasta do projeto."""
        limpos = {}
        for k, v in (params or {}).items():
            if k in chaves and isinstance(v, str) and v:
                limpos[k] = str(resolver_caminho(projeto, v))
            else:
                limpos[k] = v
        return limpos

    def _cmd_comum(self, nome: str, args: list[str], tempo: int = 900, entrada: str | None = None) -> dict:
        proc = self._rodar(Path("."), args, tempo=tempo, entrada=entrada)
        return self._json(proc, f"{nome} concluído")
