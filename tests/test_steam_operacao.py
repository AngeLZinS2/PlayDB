"""Regressoes dos incidentes de volume Steam e contagem de alertas."""
from collections import deque
from datetime import datetime, timezone
from unittest.mock import Mock

import pytest
from sqlalchemy.dialects import postgresql

import agendador
from services.collectors.base import CollectionResult
from services.collectors.steam_collector import SteamCollector
from services.etl.load_steam import _upsert_jogos, _upsert_noticias, _upsert_snapshots
from services.etl.transform_steam import JogoSteam, NoticiaSteam, ResultadoSteam, SnapshotSteam


@pytest.mark.parametrize("tipo", ["jogos", "snapshots"])
def test_carga_grande_respeita_limite_real_de_parametros(tipo):
    agora = datetime.now(timezone.utc)
    linhas = [
        JogoSteam(app_id=i, nome=f"Jogo {i}") if tipo == "jogos" else
        SnapshotSteam(app_id=i, janela_coleta=agora, data_coleta=agora)
        for i in range(6000)
    ]
    sessao = Mock()
    carregar = _upsert_jogos if tipo == "jogos" else _upsert_snapshots
    assert carregar(sessao, ResultadoSteam(**{tipo: linhas})) == 6000
    assert sessao.execute.call_count > 1
    ids = []
    for chamada in sessao.execute.call_args_list:
        compilado = chamada.args[0].compile(dialect=postgresql.dialect())
        assert len(compilado.params) <= 65535
        ids.extend(v for k, v in compilado.params.items() if k.startswith("app_id_m"))
    assert sorted(ids) == list(range(6000))


def test_noticia_sem_ficha_na_rodada_exige_jogo_no_banco():
    resultado = ResultadoSteam(noticias=[
        NoticiaSteam(app_id=570, gid="1", titulo="Jogo conhecido"),
        NoticiaSteam(app_id=5493090, gid="2", titulo="Sem jogo cadastrado"),
    ])
    sessao = Mock()
    sessao.scalars.return_value = iter([570])

    assert _upsert_noticias(sessao, resultado) == 1
    sessao.execute.assert_called_once()
    stmt = sessao.execute.call_args.args[0].compile(dialect=postgresql.dialect())
    assert stmt.params["app_id_m0"] == 570


def test_resumo_expira_eventos_e_conta_excecoes(monkeypatch):
    monkeypatch.setattr(agendador.time, "monotonic", lambda: 100000.0)
    monkeypatch.setattr(agendador, "_avisar", Mock())
    tarefa = agendador.Tarefa("fake", 60, Mock(side_effect=RuntimeError("erro")))
    tarefa.historico = deque([(1, False), (99999, True)])
    assert not agendador._executar(tarefa, None, None)
    assert tarefa.execucoes == 1
    resumo = agendador.montar_resumo([tarefa])
    assert "execucoes: 2" in resumo
    assert "falhas: 1" in resumo
    assert len(tarefa.historico) == 2


def test_rodizio_nao_prende_apps_pendentes_no_inicio(monkeypatch):
    monkeypatch.setattr(agendador, "_cursores_steam", {})
    assert agendador._lote_steam([5, 1, 2, 3, 4], "precos", 2) == [1, 2]
    agendador._cursores_steam["precos"] = 2
    assert agendador._lote_steam([1, 2, 3, 4, 5], "precos", 2) == [3, 4]
    agendador._cursores_steam["precos"] = 4
    assert agendador._lote_steam([1, 5], "precos", 2) == [5, 1]
    assert agendador._lote_steam([1, 2], "steam", 1) == [1]


def test_orcamento_preserva_app_concluido(monkeypatch):
    coletor = object.__new__(SteamCollector)
    coletor.app_ids = [1, 2, 3]
    coletor.orcamento_segundos = 10
    coletor.logger = Mock()
    coletor._coletar_app = Mock(return_value=["raw"])
    tempos = iter([0, 11])
    monkeypatch.setattr("services.collectors.steam_collector.time.monotonic", lambda: next(tempos))
    assert coletor.collect() == ["raw"]
    assert coletor.apps_processados == [1]
    coletor._coletar_app.assert_called_once_with(1)


def test_coleta_principal_nao_inclui_fila_de_precos(monkeypatch):
    settings = Mock(steam_top_jogados=0, agendador_steam_apps_por_rodada=30)
    monkeypatch.setattr(agendador, "_apps_monitorados", lambda: [570])
    rodar = Mock(return_value=CollectionResult(fonte="steam", sucesso=True))
    monkeypatch.setattr(agendador, "_rodar_lote_steam", rodar)
    fila = Mock(side_effect=AssertionError("fila exclusiva da tarefa de precos"))
    monkeypatch.setattr("services.collectors.steam_collector.apps_com_preco_alterado", fila)
    agendador._coletar_steam(settings, None)
    assert rodar.call_args.args[:3] == ([570], "steam", 30)
