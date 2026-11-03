"""Testes do coletor educado (polite) do DLTV com persistência e disjuntor."""

from __future__ import annotations

import json
import logging
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import requests

from services.collectors.base import RawRecord
from services.collectors.dltv_ranking import (
    DltvCircuitBreaker,
    DltvCollectionResult,
    DltvRankingCollector,
    eh_desafio_antibot,
    extrair_retry_after,
)

FIXTURE_503 = (
    Path(__file__).parent / "fixtures" / "dltv_503_challenge.html"
).read_text(encoding="utf-8")

VALID_RANKING_HTML = """
<div class="ranking__list-case">
  <div class="ranking__list-case__item">
    <div class="item__info"><div class="item__info-num">#1</div>
    <div class="item__info-team"><a class="item__info-team__name"><div class="name">Team Liquid</div></a></div></div>
  </div>
</div>
"""


class DummyStorage:
    def salvar_muitos(self, registros):
        return len(registros)


def _criar_resposta_mock(
    status_code: int = 503, headers: dict | None = None, text: str = ""
):
    resp = requests.Response()
    resp.status_code = status_code
    if headers:
        resp.headers.update(headers)
    resp._content = text.encode("utf-8")
    return resp


def test_extrair_retry_after():
    resp_num = _criar_resposta_mock(503, headers={"Retry-After": "120"})
    assert extrair_retry_after(resp_num) == 120.0

    resp_none = _criar_resposta_mock(503)
    assert extrair_retry_after(resp_none) is None

    resp_invalido = _criar_resposta_mock(503, headers={"Retry-After": "invalido"})
    assert extrair_retry_after(resp_invalido) is None


def test_eh_desafio_antibot():
    assert eh_desafio_antibot(FIXTURE_503) is True
    assert eh_desafio_antibot(VALID_RANKING_HTML) is False
    assert eh_desafio_antibot("") is False


def test_respeita_retry_after(tmp_path):
    caminho = tmp_path / "dltv_state.json"
    cb = DltvCircuitBreaker(estado_caminho=caminho)
    collector = DltvRankingCollector(raw_storage=DummyStorage(), cb=cb)

    resp_503 = _criar_resposta_mock(
        503, headers={"Retry-After": "60"}, text=FIXTURE_503
    )
    http_error = requests.HTTPError(response=resp_503)

    with patch("services.collectors.dltv_ranking.RateLimitedClient") as MockClient:
        instance = MockClient.return_value
        instance.get_text.side_effect = http_error

        # 1ª tentativa: recebe 503 com Retry-After: 60
        registros = collector.collect()
        assert registros == []
        assert cb.falhas_consecutivas == 1
        assert cb.status == "degradado"
        assert cb.esta_em_retry_after() is True

        # 2ª tentativa: durante Retry-After, deve pular sem chamar rede
        instance.get_text.reset_mock()
        registros_2 = collector.collect()
        assert registros_2 == []
        instance.get_text.assert_not_called()


def test_disjuntor_bloqueia_apos_3_falhas_consecutivas(tmp_path):
    caminho = tmp_path / "dltv_state.json"
    cb = DltvCircuitBreaker(estado_caminho=caminho)
    collector = DltvRankingCollector(raw_storage=DummyStorage(), cb=cb)

    resp_503 = _criar_resposta_mock(503)
    http_error = requests.HTTPError(response=resp_503)

    with patch("services.collectors.dltv_ranking.RateLimitedClient") as MockClient:
        instance = MockClient.return_value
        instance.get_text.side_effect = http_error

        # 1ª falha
        collector.collect()
        assert cb.falhas_consecutivas == 1
        assert cb.status == "degradado"
        assert cb.esta_bloqueado() is False

        # Zera espera para simular próximo ciclo
        cb.retry_after_ate = 0.0

        # 2ª falha
        collector.collect()
        assert cb.falhas_consecutivas == 2
        assert cb.status == "degradado"
        assert cb.esta_bloqueado() is False

        # Zera espera para simular próximo ciclo
        cb.retry_after_ate = 0.0

        # 3ª falha -> disjuntor deve desarmar (status 'bloqueado')
        collector.collect()
        assert cb.falhas_consecutivas == 3
        assert cb.status == "bloqueado"
        assert cb.esta_bloqueado() is True

        # 4ª tentativa: com disjuntor bloqueado, pula requisição
        instance.get_text.reset_mock()
        registros_4 = collector.collect()
        assert registros_4 == []
        instance.get_text.assert_not_called()


def test_persistencia_do_estado_entre_reinicios(tmp_path):
    caminho = tmp_path / "dltv_state.json"
    cb1 = DltvCircuitBreaker(estado_caminho=caminho)
    collector1 = DltvRankingCollector(raw_storage=DummyStorage(), cb=cb1)

    resp_503 = _criar_resposta_mock(503)
    http_error = requests.HTTPError(response=resp_503)

    with patch("services.collectors.dltv_ranking.RateLimitedClient") as MockClient:
        instance = MockClient.return_value
        instance.get_text.side_effect = http_error

        # Executa 3 falhas consecutivas para bloquear
        collector1.collect()
        cb1.retry_after_ate = 0.0
        collector1.collect()
        cb1.retry_after_ate = 0.0
        collector1.collect()

        assert cb1.status == "bloqueado"
        assert cb1.falhas_consecutivas == 3
        assert caminho.is_file()

    # Simula reinício do processo / container criando nova instância
    cb2 = DltvCircuitBreaker(estado_caminho=caminho)
    assert cb2.status == "bloqueado"
    assert cb2.falhas_consecutivas == 3
    assert cb2.tentativas_hoje == 3
    assert cb2.esta_bloqueado() is True
    assert cb2.ultimo_erro == "bloqueado"


def test_retorno_run_em_bloqueio_com_degradado_true(tmp_path):
    caminho = tmp_path / "dltv_state.json"
    cb = DltvCircuitBreaker(estado_caminho=caminho)
    collector = DltvRankingCollector(raw_storage=DummyStorage(), cb=cb)

    # Força estado de bloqueio
    cb.status = "bloqueado"
    cb.bloqueado_ate = 9999999999.0  # futuro distante
    cb.ultimo_erro = "bloqueado"
    cb.salvar()

    resultado = collector.run(carregar=True)

    assert isinstance(resultado, DltvCollectionResult)
    assert resultado.sucesso is False
    assert resultado.degradado is True
    assert resultado.erro == "bloqueado"
    assert resultado.registros_coletados == 0


def test_recuperacao_reseta_disjuntor(tmp_path):
    caminho = tmp_path / "dltv_state.json"
    cb = DltvCircuitBreaker(estado_caminho=caminho)
    cb.falhas_consecutivas = 2
    cb.status = "degradado"
    collector = DltvRankingCollector(raw_storage=DummyStorage(), cb=cb)

    with patch("services.collectors.dltv_ranking.RateLimitedClient") as MockClient:
        instance = MockClient.return_value
        instance.get_text.return_value = VALID_RANKING_HTML

        registros = collector.collect()
        assert len(registros) == 1
        assert cb.falhas_consecutivas == 0
        assert cb.status == "ok"


def test_limite_diario_configuravel_e_persistido(tmp_path):
    caminho = tmp_path / "dltv_state.json"
    cb = DltvCircuitBreaker(estado_caminho=caminho)
    collector = DltvRankingCollector(raw_storage=DummyStorage(), cb=cb)

    resp_503 = _criar_resposta_mock(503)
    http_error = requests.HTTPError(response=resp_503)

    with patch("services.collectors.dltv_ranking.RateLimitedClient") as MockClient, \
         patch("services.collectors.dltv_ranking.get_settings") as MockSettings:

        settings_mock = MagicMock()
        settings_mock.dltv_max_tentativas_diarias = 2
        settings_mock.http_timeout_seconds = 10.0
        MockSettings.return_value = settings_mock

        instance = MockClient.return_value
        instance.get_text.side_effect = http_error

        # 1ª tentativa
        collector.collect()
        assert cb.tentativas_hoje == 1

        # Libera Retry-After para simular próximo ciclo
        cb.retry_after_ate = 0.0

        # 2ª tentativa (atinge limite)
        collector.collect()
        assert cb.tentativas_hoje == 2

        # 3ª tentativa: deve ser bloqueada pelo limite diário sem bater na rede
        instance.get_text.reset_mock()
        registros_3 = collector.collect()
        assert registros_3 == []
        instance.get_text.assert_not_called()

    # Confirma que após reinício o contador persiste no mesmo dia
    cb_reiniciado = DltvCircuitBreaker(estado_caminho=caminho)
    assert cb_reiniciado.tentativas_hoje == 2


def test_desafio_antibot_fixture_detectado(tmp_path):
    caminho = tmp_path / "dltv_state.json"
    cb = DltvCircuitBreaker(estado_caminho=caminho)
    collector = DltvRankingCollector(raw_storage=DummyStorage(), cb=cb)

    with patch("services.collectors.dltv_ranking.RateLimitedClient") as MockClient:
        instance = MockClient.return_value
        # Servidor devolve 200 OK mas com a tela de desafio
        instance.get_text.return_value = FIXTURE_503

        registros = collector.collect()
        assert registros == []
        assert cb.falhas_consecutivas == 1
        assert cb.status == "degradado"


def test_unico_log_warning_por_rodada(caplog, tmp_path):
    caminho = tmp_path / "dltv_state.json"
    cb = DltvCircuitBreaker(estado_caminho=caminho)
    collector = DltvRankingCollector(raw_storage=DummyStorage(), cb=cb)

    resp_503 = _criar_resposta_mock(503)
    http_error = requests.HTTPError(response=resp_503)

    with patch("services.collectors.dltv_ranking.RateLimitedClient") as MockClient, \
         caplog.at_level(logging.DEBUG):

        instance = MockClient.return_value
        instance.get_text.side_effect = http_error

        caplog.clear()
        collector.collect()

        # Verifica que logs de WARNING foram emitidos, mas NENHUM ERROR ou CRITICAL
        warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
        errors = [r for r in caplog.records if r.levelno >= logging.ERROR]

        assert len(warnings) == 1
        assert "coleta dltv degradada" in warnings[0].message
        assert len(errors) == 0
        assert not any("Traceback" in r.message for r in caplog.records)


def test_run_sucesso_retorna_degradado_false(tmp_path):
    caminho = tmp_path / "dltv_state.json"
    cb = DltvCircuitBreaker(estado_caminho=caminho)
    collector = DltvRankingCollector(raw_storage=DummyStorage(), cb=cb)

    with patch("services.collectors.dltv_ranking.RateLimitedClient") as MockClient, \
         patch.object(collector, "load", return_value=1):

        instance = MockClient.return_value
        instance.get_text.return_value = VALID_RANKING_HTML

        resultado = collector.run(carregar=True)
        assert isinstance(resultado, DltvCollectionResult)
        assert resultado.sucesso is True
        assert resultado.degradado is False
        assert resultado.registros_coletados == 1
        assert resultado.erro is None


def test_user_agent_honesto():
    from services.collectors.dltv_ranking import _UA
    assert "GamingAnalyticsTCC" in _UA
    assert "https://github.com/AngeLZinS2/TCC-Game_Analytics" in _UA
    assert "angelo.neri@playdb.info" in _UA
    assert "Mozilla" not in _UA
    assert "Chrome" not in _UA
    assert "@gmail.com" not in _UA
