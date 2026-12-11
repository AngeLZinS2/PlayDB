"""Testes do catalogo de modelos do seletor do Perfil.

Nao ha rede aqui: as listas do OpenRouter e do OpenCode Zen sao testadas contra
respostas fabricadas, porque o que precisa valer nao e "qual modelo existe
hoje" (isso muda toda semana) e sim a CURADORIA - o que entra, o que fica de
fora, e em que ordem.
"""

from __future__ import annotations

import pytest

from services.ml import modelos_ia


@pytest.fixture(autouse=True)
def _cache_limpo():
    """O cache e de processo e vive uma hora - sem limpar, o primeiro teste
    contamina os outros."""
    modelos_ia._cache["em"] = 0.0
    modelos_ia._cache["itens"] = []
    modelos_ia._cache_opencode["em"] = 0.0
    modelos_ia._cache_opencode["itens"] = []
    modelos_ia._cache_opencode["rotas"] = {}
    yield
    modelos_ia._cache["em"] = 0.0
    modelos_ia._cache["itens"] = []
    modelos_ia._cache_opencode["em"] = 0.0
    modelos_ia._cache_opencode["itens"] = []
    modelos_ia._cache_opencode["rotas"] = {}


class _RespostaFalsa:
    def __init__(self, dados):
        self._dados = dados

    def raise_for_status(self):
        return None

    def json(self):
        return {"data": self._dados}


def _com_respostas(monkeypatch, *, openrouter=None, opencode=None):
    def _fake_get(url, *a, **k):
        if "opencode.ai" in url:
            return _RespostaFalsa(opencode if opencode is not None else [])
        return _RespostaFalsa(openrouter if openrouter is not None else [])

    monkeypatch.setattr(modelos_ia.requests, "get", _fake_get)


def test_modelos_diretos_nao_levam_prefixo_do_openrouter():
    """O id muda de caminho: no OpenRouter e "anthropic/claude-sonnet-5.5", na
    API direta da Anthropic e "claude-sonnet-5-5". Mandar um pelo outro da
    "modelo nao encontrado" na hora da pergunta, nao no cadastro - era
    exatamente o erro que o seletor existe para evitar."""
    for modelo in modelos_ia.listar("anthropic"):
        assert "/" not in modelo.id
    for modelo in modelos_ia.listar("google"):
        assert "/" not in modelo.id
    for modelo in modelos_ia.listar("grok"):
        assert "/" not in modelo.id

    assert "claude-sonnet-5-5" in {m.id for m in modelos_ia.listar("anthropic")}
    assert "gemini-4-hydrogen" in {m.id for m in modelos_ia.listar("google")}
    assert "grok-4.7" in {m.id for m in modelos_ia.listar("grok")}
    assert "openai/gpt-oss-120b" in {m.id for m in modelos_ia.listar("groq")}


def test_openrouter_cura_a_lista(monkeypatch):
    _com_respostas(
        monkeypatch,
        openrouter=[
            {"id": "algum/modelo:free", "name": "Algum: Modelo (free)"},
            {"id": "anthropic/claude-sonnet-5.5", "name": "Anthropic: Claude Sonnet 5.5"},
            # `:batch` e assincrono - nao serve para pergunta interativa.
            {"id": "anthropic/claude-sonnet-5.5:batch", "name": "Anthropic: Sonnet (batch)"},
            # Familia fora da curadoria: nao entra (senao sao 400+ opcoes).
            {"id": "obscuro/modelo-x", "name": "Obscuro: Modelo X"},
        ],
    )

    modelos = modelos_ia.listar("openrouter")
    ids = [m.id for m in modelos]

    assert "algum/modelo:free" in ids
    assert "anthropic/claude-sonnet-5.5" in ids
    assert "anthropic/claude-sonnet-5.5:batch" not in ids
    assert "obscuro/modelo-x" not in ids
    # Gratuitos primeiro - e a opcao que mais gente vai querer.
    assert modelos[0].gratuito is True
    assert modelos[0].grupo == "Gratuitos"


def test_opencode_filtra_chat_e_rotas(monkeypatch):
    _com_respostas(
        monkeypatch,
        opencode=[
            {
                "id": "big-pickle",
                "name": "Big Pickle",
                "type": "chat",
                "recommended_api": "chat-completions",
                "cost": {"text": {"input": {"price": 0}}},
                "capabilities": {"temperature": True},
                "api": {"chat-completions": {"base_url": "https://opencode.ai/inference/openai/v1"}},
            },
            {
                "id": "deepseek-v4.1-flash-free",
                "name": "DeepSeek V4.1 Flash Free",
                "type": "chat",
                "recommended_api": "chat-completions",
                "cost": {"text": {"input": {"price": 0}}},
                "api": {"chat-completions": {"base_url": "https://opencode.ai/inference/openai/v1"}},
            },
            {
                "id": "claude-sonnet-5-5",
                "name": "Claude Sonnet 5.5",
                "type": "chat",
                "release_date": "2026-09-01",
                "recommended_api": "messages",
                "cost": {"text": {"input": {"price": 2}}},
                "capabilities": {"temperature": False},
                "api": {"messages": {"base_url": "https://opencode.ai/inference/anthropic/v1"}},
            },
            # Embeddings / imagem / video nao entram no assistente de chat.
            {"id": "text-embedding-3-small", "name": "Embed", "type": "embedding"},
            {"id": "veo-3.1", "name": "Veo", "type": "video"},
        ],
    )

    modelos = modelos_ia.listar("opencode")
    ids = [m.id for m in modelos]

    assert "big-pickle" in ids
    assert "deepseek-v4.1-flash-free" in ids
    assert "claude-sonnet-5-5" in ids
    assert "text-embedding-3-small" not in ids
    assert "veo-3.1" not in ids
    assert modelos[0].gratuito is True
    assert modelos[0].grupo == "Gratuitos"
    # Tira sufixo redundante "Free" quando ja tem selo gratuito.
    deepseek = next(m for m in modelos if m.id == "deepseek-v4.1-flash-free")
    assert deepseek.nome == "DeepSeek V4.1 Flash"

    rota = modelos_ia.rota_opencode("claude-sonnet-5-5")
    assert rota["api"] == "messages"
    assert rota["base_url"] == "https://opencode.ai/inference/anthropic/v1"
    assert rota["temperature"] is False


def test_nome_da_opcao_nao_repete_familia_nem_o_free(monkeypatch):
    _com_respostas(
        monkeypatch,
        openrouter=[{"id": "algum/modelo:free", "name": "Algum: Modelo VL (free)"}],
    )

    modelo = modelos_ia.listar("openrouter")[0]

    # O grupo ja diz a familia e o selo ja diz que e gratis - repetir os dois
    # no rotulo so gasta a largura do select.
    assert modelo.nome == "Modelo VL"


def test_falha_da_api_devolve_fallback_em_vez_de_select_vazio(monkeypatch):
    def _explode(*a, **k):
        raise modelos_ia.requests.RequestException("sem rede")

    monkeypatch.setattr(modelos_ia.requests, "get", _explode)

    modelos_or = modelos_ia.listar("openrouter")
    modelos_oc = modelos_ia.listar("opencode")

    assert modelos_or, "select vazio deixaria a pessoa sem como escolher modelo"
    assert all(m.id for m in modelos_or)
    assert modelos_oc
    assert all(m.id for m in modelos_oc)


def test_catalogo_traz_todos_os_provedores(monkeypatch):
    _com_respostas(
        monkeypatch,
        openrouter=[{"id": "anthropic/claude-sonnet-5.5", "name": "x"}],
        opencode=[{"id": "big-pickle", "name": "Big Pickle", "type": "chat"}],
    )

    catalogo = modelos_ia.catalogo()

    assert set(catalogo) == {"openrouter", "anthropic", "google", "grok", "groq", "opencode"}
    assert all(catalogo.values())
