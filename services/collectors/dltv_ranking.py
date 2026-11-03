"""Ranking mundial de Dota 2: o DLTV, no lugar do ranking oficial que não existe.

A Valve encerrou o Dota Pro Circuit depois de 2023 e não publica classificação.
O DLTV (dltv.org/ranking) mantém o ranking mundial que a cena acompanha.

Políticas de cortesia (Polite Collector):
- User-Agent transparente e identificável (GamingAnalyticsTCC com repositório e contato),
  sem imitar navegador ou forjar cabeçalhos.
- Respeita o cabeçalho Retry-After retornado pelo servidor (com teto).
- Disjuntor (circuit breaker): após 3 respostas consecutivas com 503 ou 429
  (ou desafio anti-bot), encerra o ciclo e assume status 'bloqueado' com cooldown.
- Persistência de estado: disjuntor e contador diário persistidos em arquivo JSON
  (dltv_estado_caminho), sobrevivendo a reinícios do container/agendador e
  permitindo inspeção direta pelo sistema de monitoramento.
- Em bloqueio ou degradação, `run()` retorna `sucesso=False`, `degradado=True` e `erro="bloqueado"`.
- Emite um único registro de 'degradado' (warning) por ciclo, sem tracebacks
  nem exceções não tratadas no agendador.
- Limite máximo diário de tentativas configurável (dltv_max_tentativas_diarias).
- ZERO técnicas de evasão anti-bot (sem headless furtivo, proxies ou headers falsos).
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import requests

from config import get_settings
from services.collectors.base import BaseCollector, CollectionResult, RawRecord
from services.collectors.http_client import RateLimitedClient
from services.etl.transform_dltv_ranking import (
    FONTE,
    JOGO,
    ResultadoRanking,
    parse_ranking,
)

logger = logging.getLogger(__name__)

URL = "https://dltv.org/ranking"
_UA = (
    "GamingAnalyticsTCC/0.1 (projeto academico; "
    "https://github.com/AngeLZinS2/TCC-Game_Analytics - angelo.neri@playdb.info)"
)

#: Cooldown em segundos quando o disjuntor entra em estado 'bloqueado' (24h).
COOLDOWN_BLOQUEADO_SEGUNDOS = 24 * 3600.0

#: Teto maximo para honrar Retry-After sem travar o agendador (1 hora).
TETO_RETRY_AFTER_SEGUNDOS = 3600.0


@dataclass(slots=True)
class DltvCollectionResult(CollectionResult):
    """Resultado da coleta do DLTV com indicador de estado degradado."""

    degradado: bool = False


def extrair_retry_after(resposta: requests.Response | None) -> float | None:
    """Extrai e converte o cabecalho Retry-After para segundos."""
    if resposta is None or not hasattr(resposta, "headers"):
        return None
    val = resposta.headers.get("Retry-After")
    if not val:
        return None
    try:
        return float(val.strip())
    except ValueError:
        pass
    try:
        from email.utils import parsedate_to_datetime

        dt = parsedate_to_datetime(val)
        agora = datetime.now(timezone.utc)
        return max(0.0, (dt - agora).total_seconds())
    except Exception:
        return None


def eh_desafio_antibot(html: str) -> bool:
    """Detecta se o HTML recebido corresponde a uma tela de desafio/bloqueio anti-bot."""
    if not html or not isinstance(html, str):
        return False
    marcadores = (
        "Checking your browser",
        "checking your browser",
        "cf-challenge",
        "challenge-running",
        "Just a moment...",
        "Attention Required! | Cloudflare",
    )
    if any(m in html for m in marcadores) and "ranking__list-case__item" not in html:
        return True
    return False


class DltvCircuitBreaker:
    """Disjuntor e controle de limites para o coletor DLTV com persistencia."""

    LIMITE_FALHAS_CONSECUTIVAS: int = 3

    def __init__(self, estado_caminho: str | Path | None = None) -> None:
        self.estado_caminho = Path(estado_caminho) if estado_caminho else None
        self.falhas_consecutivas: int = 0
        self.status: str = "ok"  # "ok", "degradado", "bloqueado"
        self.bloqueado_ate: float = 0.0
        self.retry_after_ate: float = 0.0
        self.tentativas_hoje: int = 0
        self.data_tentativas: date = date.today()
        self.ultimo_erro: str | None = None

        if self.estado_caminho and self.estado_caminho.is_file():
            self.carregar()

    def reset(self) -> None:
        """Reinicia todo o estado interno e limpa persistencia (util para testes)."""
        self.falhas_consecutivas = 0
        self.status = "ok"
        self.bloqueado_ate = 0.0
        self.retry_after_ate = 0.0
        self.tentativas_hoje = 0
        self.data_tentativas = date.today()
        self.ultimo_erro = None
        if self.estado_caminho and self.estado_caminho.is_file():
            try:
                self.estado_caminho.unlink()
            except OSError:
                pass

    def obter_estado(self) -> dict[str, Any]:
        """Dicionario estruturado com o estado atual do disjuntor."""
        return {
            "status": self.status,
            "degradado": self.status != "ok",
            "falhas_consecutivas": self.falhas_consecutivas,
            "bloqueado_ate": self.bloqueado_ate,
            "bloqueado_ate_iso": (
                datetime.fromtimestamp(self.bloqueado_ate, tz=timezone.utc).isoformat()
                if self.bloqueado_ate > 0
                else None
            ),
            "retry_after_ate": self.retry_after_ate,
            "tentativas_hoje": self.tentativas_hoje,
            "data_tentativas": self.data_tentativas.isoformat(),
            "ultimo_erro": self.ultimo_erro,
            "atualizado_em": datetime.now(timezone.utc).isoformat(),
        }

    def salvar(self) -> None:
        """Grava estado atomicamente em disco."""
        if not self.estado_caminho:
            return
        try:
            self.estado_caminho.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.estado_caminho.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(self.obter_estado(), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            tmp.replace(self.estado_caminho)
        except Exception as exc:
            logger.warning(
                "falha ao persistir estado do DLTV em %s: %s",
                self.estado_caminho,
                exc,
                extra={"erro": str(exc)},
            )

    def carregar(self) -> bool:
        """Carrega estado persistido em disco."""
        if not self.estado_caminho or not self.estado_caminho.is_file():
            return False
        try:
            dados = json.loads(self.estado_caminho.read_text(encoding="utf-8"))
            self.status = dados.get("status", "ok")
            self.falhas_consecutivas = int(dados.get("falhas_consecutivas", 0))
            self.bloqueado_ate = float(dados.get("bloqueado_ate", 0.0))
            self.retry_after_ate = float(dados.get("retry_after_ate", 0.0))
            self.tentativas_hoje = int(dados.get("tentativas_hoje", 0))
            data_str = dados.get("data_tentativas")
            if data_str:
                self.data_tentativas = date.fromisoformat(data_str)
            self.ultimo_erro = dados.get("ultimo_erro")
            return True
        except Exception as exc:
            logger.warning(
                "falha ao carregar estado do DLTV de %s: %s",
                self.estado_caminho,
                exc,
                extra={"erro": str(exc)},
            )
            return False

    def verificar_reset_diario(self) -> None:
        hoje = date.today()
        if hoje != self.data_tentativas:
            self.data_tentativas = hoje
            self.tentativas_hoje = 0
            self.salvar()

    def esta_bloqueado(self, agora_epoch: float | None = None) -> bool:
        if agora_epoch is None:
            agora_epoch = time.time()
        if self.status == "bloqueado":
            if agora_epoch < self.bloqueado_ate:
                return True
            # Cooldown encerrou: transiciona para degradado e permite nova tentativa
            self.status = "degradado"
            self.falhas_consecutivas = 0
            self.salvar()
        return False

    def esta_em_retry_after(self, agora_epoch: float | None = None) -> bool:
        if agora_epoch is None:
            agora_epoch = time.time()
        return agora_epoch < self.retry_after_ate

    def registrar_sucesso(self) -> None:
        self.falhas_consecutivas = 0
        self.status = "ok"
        self.retry_after_ate = 0.0
        self.ultimo_erro = None
        self.salvar()

    def registrar_falha(
        self,
        status_code: int | None = None,
        retry_after: float | None = None,
        motivo: str = "erro_http",
        agora_epoch: float | None = None,
    ) -> None:
        if agora_epoch is None:
            agora_epoch = time.time()

        self.falhas_consecutivas += 1

        if retry_after is not None and retry_after > 0:
            espera = min(retry_after, TETO_RETRY_AFTER_SEGUNDOS)
            self.retry_after_ate = agora_epoch + espera

        if self.falhas_consecutivas >= self.LIMITE_FALHAS_CONSECUTIVAS:
            self.status = "bloqueado"
            self.bloqueado_ate = agora_epoch + COOLDOWN_BLOQUEADO_SEGUNDOS
            self.ultimo_erro = "bloqueado"
        else:
            self.status = "degradado"
            self.ultimo_erro = f"HTTP_{status_code}" if status_code else motivo

        self.salvar()


def _obter_circuit_breaker() -> DltvCircuitBreaker:
    settings = get_settings()
    caminho = getattr(settings, "dltv_estado_caminho", "/app/data/dltv_estado.json")
    return DltvCircuitBreaker(estado_caminho=caminho)


#: Instancia padrao do disjuntor para o ciclo de vida do processo
circuit_breaker = _obter_circuit_breaker()


class DltvRankingCollector(BaseCollector[ResultadoRanking]):
    """Snapshot do ranking mundial de Dota 2 do DLTV com coletor educado (polite)."""

    fonte = FONTE

    def __init__(self, raw_storage: Any, cb: DltvCircuitBreaker | None = None) -> None:
        super().__init__(raw_storage=raw_storage)
        self.cb = cb or circuit_breaker

    def run(self, carregar: bool = True) -> DltvCollectionResult:
        """Executa a coleta do DLTV com retorno estruturado de degradado/bloqueado."""
        inicio = time.monotonic()
        self.cb.verificar_reset_diario()

        # 1. Se ja estiver em bloqueio pelo disjuntor
        if self.cb.esta_bloqueado():
            restante_s = int(max(0.0, self.cb.bloqueado_ate - time.time()))
            logger.warning(
                "coleta dltv degradada: disjuntor acionado (status 'bloqueado') - proxima tentativa em %ds",
                restante_s,
                extra={
                    "fonte": self.fonte,
                    "status": "bloqueado",
                    "degradado": True,
                    "falhas_consecutivas": self.cb.falhas_consecutivas,
                    "segundos_restantes": restante_s,
                },
            )
            return DltvCollectionResult(
                fonte=self.fonte,
                sucesso=False,
                degradado=True,
                erro="bloqueado",
                duracao_segundos=round(time.monotonic() - inicio, 3),
            )

        # 2. Executa a tentativa de coleta
        registros = self.collect()

        # 3. Avalia o status pos-coleta
        if self.cb.status == "bloqueado":
            return DltvCollectionResult(
                fonte=self.fonte,
                sucesso=False,
                degradado=True,
                erro="bloqueado",
                duracao_segundos=round(time.monotonic() - inicio, 3),
            )

        if self.cb.status == "degradado" or not registros:
            return DltvCollectionResult(
                fonte=self.fonte,
                sucesso=False,
                degradado=True,
                erro=self.cb.ultimo_erro or "degradado",
                duracao_segundos=round(time.monotonic() - inicio, 3),
            )

        # 4. Fluxo de sucesso: armazena raw, processa e persiste
        self.save_raw(registros)
        dados = self.parse(registros)
        carregados = 0
        if carregar:
            carregados = self.load(dados)

        return DltvCollectionResult(
            fonte=self.fonte,
            sucesso=True,
            degradado=False,
            registros_coletados=len(registros),
            registros_processados=dados.total,
            registros_carregados=carregados,
            duracao_segundos=round(time.monotonic() - inicio, 3),
        )

    def collect(self) -> list[RawRecord]:
        settings = get_settings()
        self.cb.verificar_reset_diario()

        # 1. Checagem de limite diario de tentativas
        limite_diario = getattr(settings, "dltv_max_tentativas_diarias", 4)
        if self.cb.tentativas_hoje >= limite_diario:
            self.cb.status = "degradado"
            self.cb.ultimo_erro = "limite_diario_atingido"
            self.cb.salvar()
            logger.warning(
                "coleta dltv degradada: limite diario atingido (%d/%d tentativas hoje) - pulando rodada",
                self.cb.tentativas_hoje,
                limite_diario,
                extra={
                    "fonte": self.fonte,
                    "tentativas_hoje": self.cb.tentativas_hoje,
                    "limite_diario": limite_diario,
                    "status": "limite_atingido",
                },
            )
            return []

        # 2. Checagem de disjuntor (status 'bloqueado')
        if self.cb.esta_bloqueado():
            return []

        # 3. Checagem de Retry-After pendente
        if self.cb.esta_em_retry_after():
            restante_s = int(max(0.0, self.cb.retry_after_ate - time.time()))
            self.cb.status = "degradado"
            self.cb.ultimo_erro = "esperando_retry_after"
            logger.warning(
                "coleta dltv degradada: respeitando Retry-After do servidor - proxima tentativa em %ds",
                restante_s,
                extra={
                    "fonte": self.fonte,
                    "status": "esperando_retry_after",
                    "segundos_restantes": restante_s,
                },
            )
            return []

        # 4. Executa a tentativa de coleta respeitando politicas de rede
        self.cb.tentativas_hoje += 1
        self.cb.salvar()

        cliente = RateLimitedClient(
            nome="dltv",
            intervalo_minimo=2.0,
            max_retries=0,  # Retorna imediatamente status 503/429 sem travar thread em loops
            timeout=settings.http_timeout_seconds,
            user_agent=_UA,
        )

        try:
            html = cliente.get_text(URL)
        except requests.HTTPError as exc:
            resposta = getattr(exc, "response", None)
            status_code = getattr(resposta, "status_code", None)
            retry_after = extrair_retry_after(resposta)

            self.cb.registrar_falha(
                status_code=status_code,
                retry_after=retry_after,
                motivo=f"HTTP_{status_code}",
            )
            logger.warning(
                "coleta dltv degradada: servidor retornou HTTP %s - status: %s (falhas consecutivas: %d/%d)",
                status_code,
                self.cb.status,
                self.cb.falhas_consecutivas,
                self.cb.LIMITE_FALHAS_CONSECUTIVAS,
                extra={
                    "fonte": self.fonte,
                    "status_http": status_code,
                    "circuit_breaker": self.cb.status,
                    "falhas_consecutivas": self.cb.falhas_consecutivas,
                    "retry_after": retry_after,
                },
            )
            return []
        except (requests.RequestException, OSError) as exc:
            self.cb.registrar_falha(motivo=type(exc).__name__)
            logger.warning(
                "coleta dltv degradada: falha de conexao com %s (%s) - status: %s",
                URL,
                type(exc).__name__,
                self.cb.status,
                extra={
                    "fonte": self.fonte,
                    "erro": str(exc),
                    "circuit_breaker": self.cb.status,
                },
            )
            return []
        finally:
            cliente.close()

        # 5. Verifica se o HTML retornado e uma tela de desafio anti-bot
        if eh_desafio_antibot(html):
            self.cb.registrar_falha(status_code=503, motivo="desafio_antibot")
            logger.warning(
                "coleta dltv degradada: desafio anti-bot detectado na resposta - status: %s (falhas consecutivas: %d/%d)",
                self.cb.status,
                self.cb.falhas_consecutivas,
                self.cb.LIMITE_FALHAS_CONSECUTIVAS,
                extra={
                    "fonte": self.fonte,
                    "motivo": "desafio_antibot",
                    "circuit_breaker": self.cb.status,
                    "falhas_consecutivas": self.cb.falhas_consecutivas,
                },
            )
            return []

        # Sucesso: ranking disponivel
        self.cb.registrar_sucesso()
        return [
            RawRecord(
                fonte=self.fonte,
                endpoint="ranking",
                identificador=date.today().isoformat(),
                payload=html,
            )
        ]

    def parse(self, registros: Sequence[RawRecord]) -> ResultadoRanking:
        linhas: list[Any] = []
        for registro in registros:
            if registro.fonte != self.fonte or not isinstance(registro.payload, str):
                continue
            linhas.extend(parse_ranking(registro.payload))
        return ResultadoRanking(data_referencia=date.today(), linhas=linhas)

    def load(self, dados: ResultadoRanking) -> int:
        from services.etl.load_dltv_ranking import carregar

        return carregar(dados)
