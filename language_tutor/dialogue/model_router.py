"""Pick the first configured API key and model that accepts a request.

Keys stay in the environment. Attempt notes name the host and model only.
"""

from __future__ import annotations

import json
import multiprocessing
import queue
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from language_tutor.progress import report

XAI_BASE = "https://api.x.ai/v1"
GROK_PROXY_BASE = "https://cli-chat-proxy.grok.com/v1"
OPENAI_BASE = "https://api.openai.com/v1"
OPENROUTER_BASE = "https://openrouter.ai/api/v1"
GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta/openai"
GROQ_BASE = "https://api.groq.com/openai/v1"
ANTHROPIC_BASE = "https://api.anthropic.com/v1"
MISTRAL_BASE = "https://api.mistral.ai/v1"
DEEPSEEK_BASE = "https://api.deepseek.com/v1"
NVIDIA_BASE = "https://integrate.api.nvidia.com/v1"

XAI_MODELS = ("grok-4.7", "grok-4.6", "grok-4.5", "grok-3")
GROK_PROXY_MODELS = ("grok-4.7", "grok-build")
OPENAI_MODELS = ("gpt-4o-mini", "gpt-4o")
OPENROUTER_MODELS = ("meta-llama/llama-3.3-70b-instruct",)
# The lite models answer on the free Gemini tier without the long wait of the full flash models.
GEMINI_MODELS = ("gemini-3.5-flash-lite", "gemini-3.8-flash")
# These are the chat models Groq still serves on the free tier.
GROQ_MODELS = ("openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b")
ANTHROPIC_MODELS = ("claude-haiku-4-5", "claude-sonnet-4-5")
MISTRAL_MODELS = ("mistral-small-latest",)
DEEPSEEK_MODELS = ("deepseek-chat",)
NVIDIA_MODELS = (
    "deepseek-ai/deepseek-v4.1-flash",
    "openai/gpt-oss-20b",
    "nvidia/nemotron-3.5-super-vl-120b-a12b",
)

# A key on its own line is used only for that model. NVIDIA_API_KEY still tries NVIDIA_MODELS.
NVIDIA_KEY_MODELS = {
    "NVIDIA_NEMOTRON_3_5_BOLT_E4B_API_KEY": "nvidia/nemotron-3.5-bolt-e4b",
    "NVIDIA_NEMOTRON_3_5_LIGHTNING_30B_API_KEY": "nvidia/nemotron-3.5-lightning-30b-a3b",
    "NVIDIA_GLM_5_3_FLASH_API_KEY": "z-ai/glm-5.3-flash",
    "NVIDIA_STEP_5_PREVIEW_API_KEY": "stepfun-ai/step-5-preview",
    "NVIDIA_GPT_OSS_20B_API_KEY": "openai/gpt-oss-20b",
}

KEY_NAMES = (
    "NVIDIA_API_KEY",
    "NVIDIA_NEMOTRON_3_5_BOLT_E4B_API_KEY",
    "NVIDIA_NEMOTRON_3_5_LIGHTNING_30B_API_KEY",
    "NVIDIA_GLM_5_3_FLASH_API_KEY",
    "NVIDIA_STEP_5_PREVIEW_API_KEY",
    "NVIDIA_GPT_OSS_20B_API_KEY",
    "OPENAI_API_KEY",
    "OPENROUTER_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "ANTHROPIC_API_KEY",
    "GROQ_API_KEY",
    "MISTRAL_API_KEY",
    "DEEPSEEK_API_KEY",
    "XAI_API_KEY",
    "GROK_API_KEY",
)


@dataclass(frozen=True)
class ModelRoute:
    key_name: str
    api_key: str
    base_url: str
    model: str
    extra_headers: dict[str, str] = field(default_factory=dict)
    api_style: str = "chat"
    use_bearer: bool = True

    @property
    def label(self) -> str:
        host = self.base_url.removeprefix("https://").split("/")[0]
        return f"{self.model} at {host} ({self.key_name})"


def key_warnings(environ: dict[str, str]) -> list[str]:
    """Explain keys that cannot reach the provider named on their line."""
    notes: list[str] = []
    first_seen: dict[str, str] = {}
    for key_name in KEY_NAMES:
        secret = environ.get(key_name, "").strip()
        if not secret:
            continue
        if secret in first_seen:
            notes.append(
                f"{key_name} repeats {first_seen[secret]} and starts with {_public_prefix(secret)}. "
                f"An {_provider_label(_expected_kind(key_name))} key is required before that provider is called."
            )
            continue
        first_seen[secret] = key_name
        actual = _kind(secret)
        expected = _expected_kind(key_name)
        if expected == "xai" and actual == "grok":
            continue
        if actual != expected and actual != "unknown":
            notes.append(
                f"{key_name} starts with {_public_prefix(secret)}, so it is not an {_provider_label(expected)} key."
            )
    return notes


def collect_routes(environ: dict[str, str]) -> list[ModelRoute]:
    preferred = environ.get("LLM_MODEL", "").strip()
    openrouter_model = environ.get("OPENROUTER_MODEL", "").strip()
    custom_base = environ.get("LLM_BASE_URL", "").strip().rstrip("/")
    routes: list[ModelRoute] = []
    seen: set[str] = set()
    for key_name in KEY_NAMES:
        secret = environ.get(key_name, "").strip()
        if not secret or secret in seen:
            continue
        seen.add(secret)
        routes.extend(_routes_for_key(key_name, secret, preferred, custom_base, openrouter_model))
    return routes


def walk_routes(routes: list[ModelRoute], call) -> tuple[ModelRoute | None, list[str]]:
    """Ask every route at once. The first usable reply wins and the rest are abandoned."""
    return _race_calls(routes, call, lambda status, _detail: status == 200)


def find_working_route(routes: list[ModelRoute], transport=None) -> tuple[ModelRoute, list[str]]:
    send = transport or probe_route
    return _race_calls(routes, send, lambda status, detail: status == 200 and _has_choice(detail))


def race_posts(
    routes: list[ModelRoute],
    messages: list[dict],
    temperature: float,
    accept,
    timeout: int = 120,
    attempts: int = 2,
) -> tuple[ModelRoute | None, list[str]]:
    """Ask every model in its own process. The first reply accept() keeps wins, and the other processes are stopped."""
    if not routes:
        return None, []
    if len(routes) == 1:
        return _one_post(routes[0], messages, temperature, accept, timeout, attempts)

    for route in routes:
        report(f"Trying {route.label}. A quiet model can take up to two minutes.")
    context = multiprocessing.get_context("spawn")
    answers: queue.Queue = context.Queue()
    processes = [
        context.Process(
            target=_post_route_to_queue,
            args=(index, route, messages, temperature, timeout, attempts, answers),
            daemon=True,
        )
        for index, route in enumerate(routes)
    ]
    for process in processes:
        process.start()

    notes: list[str] = []
    winner: ModelRoute | None = None
    seen: set[int] = set()
    try:
        while winner is None and len(seen) < len(routes):
            try:
                index, status, body = answers.get(timeout=0.5)
            except queue.Empty:
                if all(not process.is_alive() for process in processes):
                    break
                continue
            if index in seen:
                continue
            seen.add(index)
            route = routes[index]
            ok, detail = _kept(accept, route, status, body)
            if ok:
                winner = route
                report(f"Reply received from {route.model}.")
                notes.append(f"Using {route.label}.")
                break
            shown = status if status != 200 else 422
            report(f"No reply from {route.model}: {shown} {_one_line(detail)}")
            notes.append(f"{route.label}: {shown} {detail}".strip())
    finally:
        _stop_processes(processes)
        answers.close()
    return winner, notes


def _race_calls(routes: list[ModelRoute], call, succeed) -> tuple[ModelRoute | None, list[str]]:
    if not routes:
        return None, []
    notes: list[str] = []
    winner: ModelRoute | None = None
    lock = threading.Lock()
    done = threading.Event()

    def run(route: ModelRoute) -> None:
        nonlocal winner
        if done.is_set():
            return
        report(f"Trying {route.label}. A quiet model can take up to two minutes.")
        try:
            status, detail = call(route)
        except Exception as exc:
            status, detail = 0, str(exc)
        with lock:
            if done.is_set():
                return
            if succeed(status, detail):
                winner = route
                notes.append(f"Using {route.label}.")
                report(f"Reply received from {route.model}.")
                done.set()
                return
            report(f"No reply from {route.model}: {status} {_one_line(detail)}")
            notes.append(f"{route.label}: {status} {detail}".strip())

    threads = [threading.Thread(target=run, args=(route,), daemon=True) for route in routes]
    for thread in threads:
        thread.start()
    while any(thread.is_alive() for thread in threads):
        if done.wait(0.05):
            break
    return winner, notes


def _one_post(route: ModelRoute, messages: list[dict], temperature: float, accept, timeout: int, attempts: int):
    report(f"Trying {route.label}. A quiet model can take up to two minutes.")
    url, payload = request_parts(route, messages, temperature)
    status, body = post_json_retry(url, payload, route.api_key, route.extra_headers, timeout, route.use_bearer, attempts=attempts)
    ok, detail = _kept(accept, route, status, body)
    if ok:
        report(f"Reply received from {route.model}.")
        return route, [f"Using {route.label}."]
    shown = status if status != 200 else 422
    report(f"No reply from {route.model}: {shown} {_one_line(detail)}")
    return None, [f"{route.label}: {shown} {detail}".strip()]


def _kept(accept, route: ModelRoute, status: int, body: str) -> tuple[bool, str]:
    try:
        ok, detail = accept(route, status, body)
    except Exception as exc:
        return False, str(exc)
    return bool(ok), str(detail)


def _post_route_to_queue(index: int, route: ModelRoute, messages: list, temperature: float, timeout: int, attempts: int, answers) -> None:
    try:
        url, payload = request_parts(route, messages, temperature)
        status, body = post_json_retry(
            url, payload, route.api_key, route.extra_headers, timeout, route.use_bearer, attempts=attempts
        )
        answers.put((index, status, body))
    except Exception as exc:
        answers.put((index, 0, str(exc)))


def _stop_processes(processes) -> None:
    for process in processes:
        if process.is_alive():
            process.terminate()
    for process in processes:
        process.join(timeout=1)


def probe_route(route: ModelRoute, timeout: int = 25) -> tuple[int, str]:
    url, payload = request_parts(route, [{"role": "user", "content": "Say OK"}], temperature=0, max_tokens=1)
    return post_json_retry(url, payload, route.api_key, route.extra_headers, timeout, route.use_bearer)


def request_parts(route: ModelRoute, messages: list[dict], temperature: float, max_tokens: int | None = None) -> tuple[str, dict]:
    if route.api_style == "anthropic":
        system = "\n".join(message["content"] for message in messages if message["role"] == "system")
        dialog = [message for message in messages if message["role"] != "system"]
        payload = {"model": route.model, "max_tokens": max_tokens or 1200, "messages": dialog}
        if system:
            payload["system"] = system
        return f"{route.base_url}/messages", payload
    if "openrouter.ai" in route.base_url and temperature > 0:
        temperature = 0.6
    payload = {
        "model": route.model,
        "temperature": temperature,
        "messages": messages,
        "max_tokens": max_tokens if max_tokens is not None else _output_limit(route),
    }
    if "openrouter.ai" in route.base_url:
        payload["response_format"] = {"type": "json_object"}
    if _hides_its_answer(route):
        # Otherwise the answer stays in the thinking field and the message is empty.
        payload["chat_template_kwargs"] = {"enable_thinking": False}
    return f"{route.base_url}/chat/completions", payload


def _hides_its_answer(route: ModelRoute) -> bool:
    """NVIDIA and the free Nemotron routes keep the lesson in a thinking field unless this is off."""
    if "nvidia.com" in route.base_url and route.model in {
        "nvidia/nemotron-3.5-super-vl-120b-a12b",
        "nvidia/nemotron-3.5-lightning-30b-a3b",
        "openai/gpt-oss-20b",
    }:
        return True
    return "openrouter.ai" in route.base_url and "nemotron" in route.model and route.model.endswith(":free")


def _output_limit(route: ModelRoute) -> int:
    """A lesson fits in this many tokens. OpenRouter reserves the whole amount up front."""
    if "openrouter.ai" in route.base_url:
        return 1400
    return 2200


def extract_message(body: str) -> str:
    data = json.loads(body)
    if isinstance(data, dict) and data.get("choices"):
        message = data["choices"][0].get("message") or {}
        content = message.get("content")
        if content:
            return str(content)
        for key in ("reasoning_content", "reasoning"):
            if message.get(key):
                return str(message[key])
        raise ValueError("The language model response has no message.")
    if isinstance(data, dict) and data.get("content"):
        block = data["content"][0]
        return str(block.get("text") or block.get("content") or "")
    raise ValueError("The language model response has no message.")


def post_json_retry(
    url: str,
    payload: dict,
    api_key: str,
    extra_headers: dict[str, str] | None = None,
    timeout: int = 120,
    use_bearer: bool = True,
    attempts: int = 3,
    post=None,
    sleeper=None,
) -> tuple[int, str]:
    send = post or post_json
    pause = sleeper or time.sleep
    status, body = 0, ""
    sent = dict(payload)
    for attempt in range(attempts):
        if attempt:
            report(f"The model was busy. Trying it again, attempt {attempt + 1} of {attempts}.")
        status, body = send(url, sent, api_key, extra_headers, timeout, use_bearer)
        if (
            "openrouter.ai" in url
            and "response_format" in sent
            and status != 200
            and not _is_auth_failure(status, body)
        ):
            sent = {key: value for key, value in sent.items() if key != "response_format"}
            status, body = send(url, sent, api_key, extra_headers, timeout, use_bearer)
        if not _is_temporary(status, body) or attempt == attempts - 1:
            return status, body
        pause(2 * (attempt + 1))
    return status, body


def _one_line(detail: str, limit: int = 120) -> str:
    text = " ".join(str(detail).split())
    if len(text) <= limit:
        return text
    return text[:limit] + "..."


def route_failure_message(notes: list[str]) -> str:
    tried = "\n".join(f"- {note}" for note in notes)
    blob = " ".join(notes).lower()
    if "503" in blob or "high demand" in blob:
        return (
            "Gemini is busy right now. Your key was not rejected. "
            "Wait a minute and run python main.py again.\n" + tried
        )
    return f"None of the configured API keys were accepted.\n{tried}"


def post_json(
    url: str,
    payload: dict,
    api_key: str,
    extra_headers: dict[str, str] | None = None,
    timeout: int = 120,
    use_bearer: bool = True,
) -> tuple[int, str]:
    headers = {"Content-Type": "application/json"}
    if "groq.com" in url:
        headers["User-Agent"] = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        )
    if use_bearer:
        headers["Authorization"] = f"Bearer {api_key}"
    headers.update(extra_headers or {})
    request = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8", errors="replace")
            return response.status, _redact(body, api_key)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return exc.code, _short_error(_redact(body, api_key))
    except urllib.error.URLError as exc:
        return 0, _redact(str(exc.reason), api_key)
    except TimeoutError:
        return 0, "The read operation timed out"


def _routes_for_key(key_name: str, secret: str, preferred: str, custom_base: str, openrouter_model: str = "") -> list[ModelRoute]:
    dedicated = NVIDIA_KEY_MODELS.get(key_name)
    if dedicated:
        return [ModelRoute(key_name, secret, NVIDIA_BASE, dedicated)]
    kind = _kind_for(key_name, secret)
    routes: list[ModelRoute] = []
    if custom_base and preferred:
        routes.append(ModelRoute(key_name, secret, custom_base, preferred, _headers_for(custom_base, kind)))
    builders = {
        "xai": lambda: _model_routes(key_name, secret, XAI_BASE, _prefer(XAI_MODELS, preferred), {}),
        "grok": lambda: _model_routes(key_name, secret, XAI_BASE, _prefer(XAI_MODELS, preferred), {})
        + _model_routes(key_name, secret, GROK_PROXY_BASE, GROK_PROXY_MODELS, {"X-XAI-Token-Auth": "xai-grok-cli"}),
        "openai": lambda: _model_routes(key_name, secret, OPENAI_BASE, _prefer(OPENAI_MODELS, preferred), {}),
        "openrouter": lambda: _model_routes(
            key_name,
            secret,
            OPENROUTER_BASE,
            (openrouter_model,) if openrouter_model else _prefer(OPENROUTER_MODELS, preferred),
            {"HTTP-Referer": "http://localhost", "X-Title": "Language tutor"},
        ),
        "gemini": lambda: _model_routes(key_name, secret, GEMINI_BASE, _prefer(GEMINI_MODELS, preferred), {}),
        "groq": lambda: _model_routes(key_name, secret, GROQ_BASE, GROQ_MODELS, {}),
        "anthropic": lambda: _model_routes(
            key_name,
            secret,
            ANTHROPIC_BASE,
            ANTHROPIC_MODELS,
            {"x-api-key": secret, "anthropic-version": "2023-06-01"},
            api_style="anthropic",
            use_bearer=False,
        ),
        "mistral": lambda: _model_routes(key_name, secret, MISTRAL_BASE, MISTRAL_MODELS, {}),
        "deepseek": lambda: _model_routes(key_name, secret, DEEPSEEK_BASE, DEEPSEEK_MODELS, {}),
        "nvidia": lambda: _model_routes(key_name, secret, NVIDIA_BASE, _prefer(NVIDIA_MODELS, preferred), {}),
    }
    if kind in builders:
        routes.extend(builders[kind]())
    elif kind == "unknown":
        routes.extend(builders["openai"]())
        routes.extend(builders["openrouter"]())
        routes.extend(builders["gemini"]())
    return _unique(routes)


def _model_routes(
    key_name: str,
    secret: str,
    base_url: str,
    models: tuple[str, ...],
    headers: dict[str, str],
    api_style: str = "chat",
    use_bearer: bool = True,
) -> list[ModelRoute]:
    return [
        ModelRoute(key_name, secret, base_url, model, dict(headers), api_style, use_bearer) for model in models
    ]


def _prefer(models: tuple[str, ...], preferred: str) -> tuple[str, ...]:
    if not preferred or preferred in models:
        ordered = ((preferred,) if preferred else ()) + tuple(model for model in models if model != preferred)
        return ordered
    return (preferred,) + models


def _kind_for(key_name: str, secret: str) -> str:
    prefix = _kind(secret)
    named = _expected_kind(key_name)
    if prefix in {"openrouter", "anthropic", "gemini", "groq", "grok", "xai", "nvidia"} and prefix != named:
        return prefix
    return named or prefix


def _expected_kind(key_name: str) -> str:
    return {
        "XAI_API_KEY": "xai",
        "GROK_API_KEY": "grok",
        "OPENAI_API_KEY": "openai",
        "OPENROUTER_API_KEY": "openrouter",
        "GEMINI_API_KEY": "gemini",
        "GOOGLE_API_KEY": "gemini",
        "ANTHROPIC_API_KEY": "anthropic",
        "GROQ_API_KEY": "groq",
        "MISTRAL_API_KEY": "mistral",
        "DEEPSEEK_API_KEY": "deepseek",
        "NVIDIA_API_KEY": "nvidia",
        "NVIDIA_NEMOTRON_3_5_BOLT_E4B_API_KEY": "nvidia",
        "NVIDIA_NEMOTRON_3_5_LIGHTNING_30B_API_KEY": "nvidia",
        "NVIDIA_GLM_5_3_FLASH_API_KEY": "nvidia",
        "NVIDIA_STEP_5_PREVIEW_API_KEY": "nvidia",
        "NVIDIA_GPT_OSS_20B_API_KEY": "nvidia",
    }.get(key_name, "")


def _provider_label(kind: str) -> str:
    return {
        "xai": "xAI key starting with xai-",
        "grok": "Grok key starting with grok_",
        "openai": "OpenAI key starting with sk-",
        "openrouter": "OpenRouter key starting with sk-or-",
        "gemini": "Gemini key starting with AIza",
        "groq": "Groq key starting with gsk_",
        "anthropic": "Anthropic key starting with sk-ant-",
        "mistral": "Mistral key",
        "deepseek": "DeepSeek key",
        "nvidia": "NVIDIA key starting with nvapi-",
    }.get(kind, kind)


def _public_prefix(secret: str) -> str:
    for prefix in ("sk-or-", "sk-ant-", "grok_", "xai-", "gsk_", "nvapi-", "AIza", "sk-"):
        if secret.startswith(prefix):
            return prefix
    return "an unrecognized prefix"


def _kind(secret: str) -> str:
    if secret.startswith("sk-or-"):
        return "openrouter"
    if secret.startswith("sk-ant-"):
        return "anthropic"
    if secret.startswith("AIza"):
        return "gemini"
    if secret.startswith("xai-"):
        return "xai"
    if secret.startswith("grok_"):
        return "grok"
    if secret.startswith("gsk_"):
        return "groq"
    if secret.startswith("nvapi-"):
        return "nvidia"
    if secret.startswith("sk-"):
        return "openai"
    return "unknown"


def _headers_for(base_url: str, kind: str) -> dict[str, str]:
    if "cli-chat-proxy.grok.com" in base_url or kind == "grok" and "grok.com" in base_url:
        return {"X-XAI-Token-Auth": "xai-grok-cli"}
    return {}


def _unique(routes: list[ModelRoute]) -> list[ModelRoute]:
    kept: list[ModelRoute] = []
    seen: set[tuple[str, str, str]] = set()
    for route in routes:
        marker = (route.base_url, route.model, route.key_name)
        if marker in seen:
            continue
        seen.add(marker)
        kept.append(route)
    return kept


def _has_choice(body: str) -> bool:
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return False
    if not isinstance(data, dict):
        return False
    return bool(data.get("choices") or data.get("content"))


def _is_temporary(status: int, detail: str) -> bool:
    if status in {408, 429, 500, 502, 503, 504}:
        return True
    text = detail.lower()
    return status == 0 and ("timed out" in text or "temporarily unavailable" in text)


def _is_auth_failure(status: int, detail: str) -> bool:
    text = detail.lower()
    if status in {401, 403}:
        return True
    return status == 400 and any(
        phrase in text for phrase in ("api key", "invalid_api_key", "unauthorized")
    )


def _short_error(body: str) -> str:
    text = body.strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return text[:180]
    if isinstance(data, dict):
        error = data.get("error", data)
        if isinstance(error, dict):
            return str(error.get("message") or error.get("error") or error)[:180]
        return str(error)[:180]
    return text[:180]


def _redact(text: str, secret: str) -> str:
    if secret and secret in text:
        return text.replace(secret, "[key]")
    return text
