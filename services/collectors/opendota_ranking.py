"""Ranking mundial de Dota 2 via API oficial da OpenDota (/api/teams).

Usado como fallback automatico quando o DLTV (`dltv.org/ranking`) esta
bloqueado por desafio anti-bot/HTTP 503. A OpenDota publica o rating Glicko/Elo
de equipes profissionais em `/api/teams` sem scraping.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Sequence

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from config import Settings, get_settings
from models.models import DimJogo, RankingExterno
from models.session import session_scope
from services.collectors.base import BaseCollector, RawRecord
from services.collectors.http_client import RateLimitedClient
from services.etl.load_agenda import _preencher_escudos
from services.etl.load_liquipedia import _mapa_de_equipes
from services.etl.load_valve_standings import _resolver_valve
from services.etl.lotes import em_lotes
from services.etl.transform_dltv_ranking import JOGO, REGIAO, LinhaRanking, ResultadoRanking

logger = logging.getLogger(__name__)

FONTE = "opendota"
URL_TEAMS = "https://api.opendota.com/api/teams"
DIAS_ATIVIDADE = 180
LIMITE_TOP = 100


class OpenDotaRankingCollector(BaseCollector[ResultadoRanking]):
    """Snapshot do top 100 equipes ativas de Dota 2 pela OpenDota."""

    fonte = FONTE

    def __init__(
        self,
        raw_storage: Any,
        settings: Settings | None = None,
    ) -> None:
        super().__init__(raw_storage)
        self.settings = settings or get_settings()
        self.falhas = 0
        self.client = RateLimitedClient(
            nome="opendota",
            intervalo_minimo=2.0,
            max_retries=self.settings.http_max_retries,
            timeout=self.settings.http_timeout_seconds,
        )
        if self.settings.opendota_api_key:
            self.client.session.headers.update(
                {"Authorization": f"Bearer {self.settings.opendota_api_key}"}
            )

    def collect(self) -> list[RawRecord]:
        try:
            dados = self.client.get_json(URL_TEAMS)
        except Exception as exc:  # noqa: BLE001
            self.falhas += 1
            logger.warning(
                "coleta do ranking OpenDota falhou",
                extra={"fonte": self.fonte, "erro": f"{type(exc).__name__}: {exc}"},
            )
            return []
        finally:
            self.client.close()

        if not isinstance(dados, list):
            self.falhas += 1
            return []

        return [
            RawRecord(
                fonte=self.fonte,
                endpoint="/teams",
                identificador=datetime.now(timezone.utc).date().isoformat(),
                payload=dados,
            )
        ]

    def parse(self, registros: Sequence[RawRecord]) -> ResultadoRanking:
        agora = datetime.now(timezone.utc)
        corte = (agora - timedelta(days=DIAS_ATIVIDADE)).timestamp()
        candidatos: list[tuple[float, str, str | None]] = []

        for registro in registros:
            if not isinstance(registro.payload, list):
                continue
            for item in registro.payload:
                if not isinstance(item, dict):
                    continue
                nome = str(item.get("name") or "").strip()
                if not nome:
                    continue
                rating = item.get("rating")
                last_match = item.get("last_match_time")
                if not isinstance(rating, (int, float)) or rating <= 0:
                    continue
                if not isinstance(last_match, (int, float)) or last_match < corte:
                    continue
                logo = item.get("logo_url")
                logo_url = str(logo).strip() if isinstance(logo, str) and logo.strip() else None
                candidatos.append((float(rating), nome, logo_url))

        candidatos.sort(key=lambda x: x[0], reverse=True)

        linhas: list[LinhaRanking] = []
        vistos: set[str] = set()
        for rating, nome, logo_url in candidatos:
            chave = nome.lower()
            if chave in vistos:
                continue
            vistos.add(chave)
            linhas.append(
                LinhaRanking(
                    equipe_nome=nome[:120],
                    posicao=len(linhas) + 1,
                    pontos=round(rating),
                    logo_url=logo_url,
                )
            )
            if len(linhas) >= LIMITE_TOP:
                break

        return ResultadoRanking(data_referencia=agora.date(), linhas=linhas)

    def load(self, dados: ResultadoRanking) -> int:
        if not dados.linhas:
            logger.info("ranking da OpenDota vazio - nada a carregar")
            return 0

        agora = datetime.now(timezone.utc)
        with session_scope() as sessao:
            id_jogo = sessao.scalar(select(DimJogo.id_jogo).where(DimJogo.codigo == JOGO))
            if id_jogo is None:
                raise RuntimeError(f"jogo {JOGO!r} ausente em dim_jogo")

            mapa = _mapa_de_equipes(sessao, id_jogo)
            meta_time = {
                linha.equipe_nome: (linha.logo_url, None)
                for linha in dados.linhas
                if linha.logo_url
            }
            _preencher_escudos(sessao, id_jogo, mapa, meta_time)

            linhas = []
            casados = 0
            for linha in dados.linhas:
                id_equipe = _resolver_valve(linha.equipe_nome, mapa)
                if id_equipe is not None:
                    casados += 1
                linhas.append(
                    {
                        "fonte": FONTE,
                        "id_jogo": id_jogo,
                        "data_referencia": dados.data_referencia,
                        "regiao": REGIAO,
                        "id_equipe": id_equipe,
                        "equipe_nome": linha.equipe_nome[:120],
                        "posicao": linha.posicao,
                        "pontos": linha.pontos,
                        "vitorias": None,
                        "derrotas": None,
                        "coletado_em": agora,
                    }
                )

            for lote in em_lotes(linhas):
                stmt = pg_insert(RankingExterno).values(lote)
                atualizaveis = {
                    coluna: stmt.excluded[coluna]
                    for coluna in lote[0]
                    if coluna
                    not in ("fonte", "id_jogo", "data_referencia", "regiao", "equipe_nome")
                }
                sessao.execute(
                    stmt.on_conflict_do_update(
                        constraint="uq_ranking_externo_snapshot", set_=atualizaveis
                    )
                )

        logger.info(
            "ranking de Dota 2 da OpenDota carregado",
            extra={
                "fonte": FONTE,
                "data_referencia": dados.data_referencia.isoformat(),
                "linhas": len(linhas),
                "com_equipe_casada": casados,
            },
        )
        return len(linhas)
