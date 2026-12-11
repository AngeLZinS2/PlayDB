"""Os modelos que a pessoa pode escolher ao cadastrar a propria chave de IA.

Existe porque o campo de modelo era texto livre: quem quisesse trocar o modelo
precisava saber de cabeca que a Anthropic no OpenRouter e
`anthropic/claude-sonnet-5.5` e que na API direta e `claude-sonnet-5-5`. Um typo
ali nao da erro de digitacao - da "modelo nao encontrado" na hora da pergunta,
muito depois, parecendo chave invalida.

As listas do OpenRouter e do OpenCode Zen sao BUSCADAS AO VIVO (a API publica
`/models`, sem chave): mudam com frequencia, entao qualquer copia nossa nasceria
velha. O que fazemos com elas e curar - modelos de chat apenas, familias
principais primeiro, teto por familia - para o `<select>` continuar navegavel.

Anthropic, Google, Grok (xAI) e Groq ficam em lista curada: a API de modelos
deles exige a chave DA PESSOA para consultar, e nos nao temos (nem queremos ter)
essa chave em texto puro aqui. A tela mantem "Outro - digitar o ID" para nao
travar quem quer um modelo recem-lancado.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from typing import Any

import requests

logger = logging.getLogger(__name__)

URL_MODELOS_OPENROUTER = "https://openrouter.ai/api/v1/models"
URL_MODELOS_OPENCODE = "https://opencode.ai/zen/v1/models"

#: A lista muda de semana em semana, nao de minuto em minuto.
_TTL_CACHE_S = 3600
_cache: dict[str, Any] = {"em": 0.0, "itens": []}
_cache_opencode: dict[str, Any] = {"em": 0.0, "itens": [], "rotas": {}}

#: Familias que entram na lista curada do OpenRouter, na ordem do select.
FAMILIAS = (
    ("anthropic/", "Anthropic (Claude)"),
    ("google/", "Google (Gemini)"),
    ("openai/", "OpenAI"),
    ("deepseek/", "DeepSeek"),
    ("meta-llama/", "Meta (Llama)"),
    ("qwen/", "Qwen"),
    ("mistralai/", "Mistral"),
    ("x-ai/", "xAI (Grok)"),
)

#: Familias que entram na lista curada do OpenCode Zen.
FAMILIAS_OPENCODE: tuple[tuple[tuple[str, ...], str], ...] = (
    (("claude-",), "Anthropic (Claude)"),
    (("gemini-",), "Google (Gemini)"),
    (("gpt-",), "OpenAI"),
    (("grok-",), "xAI (Grok)"),
    (("deepseek-",), "DeepSeek"),
    (("qwen",), "Qwen"),
    (("kimi-", "glm-", "minimax-", "mistral-"), "Outros"),
)

#: Teto por familia. Sem ele o select teria centenas de opcoes.
MAX_POR_FAMILIA = 8


@dataclass
class ModeloIA:
    id: str
    nome: str
    #: O `<optgroup>` onde a opcao entra.
    grupo: str
    gratuito: bool = False


#: Fallback do OpenRouter quando a API nao responde - so o essencial, para a
#: tela nunca ficar com o select vazio.
MODELOS_OPENROUTER_FALLBACK = (
    ModeloIA("anthropic/claude-sonnet-5.5", "Claude Sonnet 5.5", "Anthropic (Claude)"),
    ModeloIA("google/gemini-4-hydrogen", "Gemini 4 Hydrogen", "Google (Gemini)"),
    ModeloIA("openai/gpt-6.2-sol", "GPT-6.2 Sol", "OpenAI"),
    ModeloIA("x-ai/grok-4.7", "Grok 4.7", "xAI (Grok)"),
    ModeloIA("google/gemma-4-26b-a4b-it:free", "Gemma 4 26B", "Gratuitos", gratuito=True),
)

#: Ids da API DIRETA da Anthropic (nao levam prefixo `anthropic/`).
MODELOS_ANTHROPIC = (
    ModeloIA("claude-opus-5-5", "Claude Opus 5.5 (mais capaz)", "Anthropic (Claude)"),
    ModeloIA("claude-sonnet-5-5", "Claude Sonnet 5.5 (equilibrado)", "Anthropic (Claude)"),
    ModeloIA("claude-haiku-5-5", "Claude Haiku 5.5 (mais rápido)", "Anthropic (Claude)"),
    ModeloIA("claude-fable-5-2", "Claude Fable 5.2 (raciocínio profundo)", "Anthropic (Claude)"),
)

#: Ids da API direta do Google (Generative Language API).
MODELOS_GOOGLE = (
    ModeloIA("gemini-4-hydrogen", "Gemini 4 Hydrogen (equilibrado)", "Google (Gemini)"),
    ModeloIA("gemini-4-neon", "Gemini 4 Neon (rápido e avançado)", "Google (Gemini)"),
    ModeloIA("gemini-4-carbon", "Gemini 4 Carbon (mais capaz)", "Google (Gemini)"),
    ModeloIA("gemini-4-argon", "Gemini 4 Argon (raciocínio eficiente)", "Google (Gemini)"),
    ModeloIA("gemini-3.8-flash", "Gemini 3.8 Flash (econômico)", "Google (Gemini)"),
    ModeloIA("gemini-3.6-flash", "Gemini 3.6 Flash", "Google (Gemini)"),
)

#: Ids da API direta da xAI (Grok, nao levam prefixo `x-ai/`).
MODELOS_GROK = (
    ModeloIA("grok-4.7", "Grok 4.7 (mais recente)", "xAI (Grok)"),
    ModeloIA("grok-4.6", "Grok 4.6", "xAI (Grok)"),
    ModeloIA("grok-4.5", "Grok 4.5", "xAI (Grok)"),
    ModeloIA("grok-4.3", "Grok 4.3 (equilibrado)", "xAI (Grok)"),
    ModeloIA("grok-4.20", "Grok 4.20", "xAI (Grok)"),
    ModeloIA("grok-3-mini", "Grok 3 Mini (rápido)", "xAI (Grok)"),
)

#: Ids da API do Groq (verificados na API `/openai/v1/models`).
MODELOS_GROQ = (
    ModeloIA("openai/gpt-oss-120b", "GPT-OSS 120B (mais capaz)", "OpenAI (Groq)"),
    ModeloIA("openai/gpt-oss-20b", "GPT-OSS 20B (mais rápido)", "OpenAI (Groq)"),
    ModeloIA("qwen/qwen3.8-27b", "Qwen 3.8 27B", "Qwen (Groq)"),
    ModeloIA("allam-2-7b", "ALLaM 2 7B", "Outros (Groq)"),
)

#: Fallback do OpenCode Zen quando `/zen/v1/models` nao responde.
MODELOS_OPENCODE_FALLBACK = (
    ModeloIA("big-pickle", "Big Pickle", "Gratuitos", gratuito=True),
    ModeloIA("deepseek-v4.1-flash-free", "DeepSeek V4.1 Flash", "Gratuitos", gratuito=True),
    ModeloIA("mimo-v2.6-flash-free", "MiMo-V2.6-Flash", "Gratuitos", gratuito=True),
    ModeloIA("claude-sonnet-5-5", "Claude Sonnet 5.5", "Anthropic (Claude)"),
    ModeloIA("gemini-4-hydrogen", "Gemini 4 Hydrogen", "Google (Gemini)"),
    ModeloIA("gpt-6.2-sol", "GPT-6.2 Sol", "OpenAI"),
    ModeloIA("grok-4.7", "Grok 4.7", "xAI (Grok)"),
)


def _nome_curto(modelo: dict[str, Any]) -> str:
    """"Anthropic: Claude Sonnet 5" -> "Claude Sonnet 5".

    O prefixo da familia ja e o `<optgroup>` e o "(free)" do fim ja e o selo
    de gratuito da propria opcao; repetir os dois em cada linha so gasta a
    largura do select ("Ling 3.0 Flash VL (free) - gratis").
    """
    nome = (modelo.get("name") or modelo.get("id") or "").strip()
    if ": " in nome:
        nome = nome.split(": ", 1)[1]
    return nome.removesuffix("(free)").strip()


def _nome_curto_opencode(modelo: dict[str, Any], gratuito: bool) -> str:
    nome = (modelo.get("name") or modelo.get("id") or "").strip()
    if gratuito:
        nome = re.sub(r"\s*\(?free\)?$", "", nome, flags=re.IGNORECASE).strip()
    return nome or str(modelo.get("id") or "")


def _openrouter_ao_vivo() -> list[ModeloIA]:
    agora = time.monotonic()
    if agora - float(_cache["em"]) < _TTL_CACHE_S and _cache["itens"]:
        return list(_cache["itens"])

    try:
        resposta = requests.get(URL_MODELOS_OPENROUTER, timeout=10)
        resposta.raise_for_status()
        dados = (resposta.json() or {}).get("data") or []
    except (requests.RequestException, ValueError) as exc:
        logger.warning("lista de modelos do OpenRouter indisponivel: %s", exc)
        return list(_cache["itens"]) or list(MODELOS_OPENROUTER_FALLBACK)

    # `:batch` e assincrono (a resposta vem depois, por outro caminho) - nao
    # serve para uma pergunta que espera resposta na tela.
    uteis = [
        modelo
        for modelo in dados
        if isinstance(modelo.get("id"), str) and ":batch" not in modelo["id"]
    ]

    curados: list[ModeloIA] = [
        ModeloIA(modelo["id"], _nome_curto(modelo), "Gratuitos", gratuito=True)
        for modelo in uteis
        if modelo["id"].endswith(":free")
    ]

    for prefixo, grupo in FAMILIAS:
        da_familia = [
            ModeloIA(modelo["id"], _nome_curto(modelo), grupo)
            for modelo in uteis
            if modelo["id"].startswith(prefixo) and not modelo["id"].endswith(":free")
        ]
        curados.extend(da_familia[:MAX_POR_FAMILIA])

    if curados:
        _cache["em"] = agora
        _cache["itens"] = curados
    return curados or list(MODELOS_OPENROUTER_FALLBACK)


def _rota_padrao_opencode(modelo_id: str) -> dict[str, Any]:
    """Fallback deterministico de protocolo/endpoint no OpenCode Zen pelo prefixo."""
    if modelo_id.startswith("claude-"):
        return {
            "api": "messages",
            "base_url": "https://opencode.ai/inference/anthropic/v1",
            "temperature": False,
        }
    if modelo_id.startswith("gemini-"):
        return {
            "api": "generate-content",
            "base_url": "https://opencode.ai/inference/google/v1beta",
            "temperature": False,
        }
    if modelo_id.startswith(("gpt-", "grok-", "muse-", "subq-")):
        return {
            "api": "responses",
            "base_url": "https://opencode.ai/inference/openai/v1",
            "temperature": False,
        }
    return {
        "api": "chat-completions",
        "base_url": "https://opencode.ai/inference/openai/v1",
        "temperature": True,
    }


def _extrair_rota_opencode(modelo: dict[str, Any]) -> dict[str, Any]:
    mid = str(modelo.get("id") or "")
    padrao = _rota_padrao_opencode(mid)
    api_dict = modelo.get("api") or {}
    if not isinstance(api_dict, dict):
        api_dict = {}

    rec = modelo.get("recommended_api") or padrao["api"]
    if rec == "interactions" and "generate-content" in api_dict:
        rec = "generate-content"

    api_info = api_dict.get(rec)
    base_url = (
        api_info.get("base_url")
        if isinstance(api_info, dict) and isinstance(api_info.get("base_url"), str)
        else padrao["base_url"]
    )
    caps = modelo.get("capabilities") or {}
    suporta_temp = bool(caps.get("temperature", False)) if isinstance(caps, dict) else False
    return {
        "api": rec,
        "base_url": base_url.rstrip("/"),
        "temperature": suporta_temp,
    }


def _opencode_ao_vivo() -> list[ModeloIA]:
    agora = time.monotonic()
    if agora - float(_cache_opencode["em"]) < _TTL_CACHE_S and _cache_opencode["itens"]:
        return list(_cache_opencode["itens"])

    try:
        resposta = requests.get(URL_MODELOS_OPENCODE, timeout=10)
        resposta.raise_for_status()
        dados = (resposta.json() or {}).get("data") or []
    except (requests.RequestException, ValueError) as exc:
        logger.warning("lista de modelos do OpenCode indisponivel: %s", exc)
        return list(_cache_opencode["itens"]) or list(MODELOS_OPENCODE_FALLBACK)

    # Aceita apenas modelos de chat (descarta embedding, image, video, speech, decision etc.).
    # Em payloads enxutos de teste sem chave "type", assume chat se houver id valido.
    chats = [
        modelo
        for modelo in dados
        if isinstance(modelo.get("id"), str)
        and (modelo.get("type") == "chat" or "type" not in modelo)
    ]

    rotas: dict[str, dict[str, Any]] = {}
    gratuitos: list[ModeloIA] = []
    nao_gratuitos: list[dict[str, Any]] = []

    for modelo in chats:
        mid = modelo["id"]
        rotas[mid] = _extrair_rota_opencode(modelo)
        preco_in = ((modelo.get("cost") or {}).get("text") or {}).get("input") or {}
        eh_gratuito = (
            mid.endswith("-free")
            or mid == "big-pickle"
            or preco_in.get("price") == 0
        )
        if eh_gratuito:
            gratuitos.append(
                ModeloIA(
                    mid,
                    _nome_curto_opencode(modelo, gratuito=True),
                    "Gratuitos",
                    gratuito=True,
                )
            )
        else:
            nao_gratuitos.append(modelo)

    curados: list[ModeloIA] = list(gratuitos)
    vistos: set[str] = {m.id for m in gratuitos}

    for prefixos, grupo in FAMILIAS_OPENCODE:
        da_familia = [
            modelo
            for modelo in nao_gratuitos
            if modelo["id"] not in vistos and modelo["id"].startswith(prefixos)
        ]
        # Mais recentes primeiro dentro da familia quando houver `release_date`.
        da_familia.sort(key=lambda m: str(m.get("release_date") or ""), reverse=True)
        for modelo in da_familia[:MAX_POR_FAMILIA]:
            mid = modelo["id"]
            vistos.add(mid)
            curados.append(
                ModeloIA(mid, _nome_curto_opencode(modelo, gratuito=False), grupo)
            )

    if rotas:
        _cache_opencode["rotas"] = rotas
    if curados:
        _cache_opencode["em"] = agora
        _cache_opencode["itens"] = curados
    return curados or list(MODELOS_OPENCODE_FALLBACK)


def rota_opencode(modelo_id: str) -> dict[str, Any]:
    """Protocolo e base URL corretos para um modelo no OpenCode Zen."""
    if not _cache_opencode["rotas"]:
        _opencode_ao_vivo()
    rota = _cache_opencode["rotas"].get(modelo_id)
    if rota:
        return dict(rota)
    return _rota_padrao_opencode(modelo_id)


def listar(provedor: str) -> list[ModeloIA]:
    """Os modelos oferecidos para aquele provedor, ja na ordem do select."""
    if provedor == "anthropic":
        return list(MODELOS_ANTHROPIC)
    if provedor == "google":
        return list(MODELOS_GOOGLE)
    if provedor == "grok":
        return list(MODELOS_GROK)
    if provedor == "groq":
        return list(MODELOS_GROQ)
    if provedor == "opencode":
        return _opencode_ao_vivo()
    return _openrouter_ao_vivo()


def catalogo() -> dict[str, list[ModeloIA]]:
    """Todos os provedores suportados de uma vez - a tela carrega uma vez so."""
    return {
        "openrouter": listar("openrouter"),
        "anthropic": listar("anthropic"),
        "google": listar("google"),
        "grok": listar("grok"),
        "groq": listar("groq"),
        "opencode": listar("opencode"),
    }
