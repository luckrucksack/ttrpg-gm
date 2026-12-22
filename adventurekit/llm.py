"""adventurekit.llm — the one place this package talks to a model.

Deliberately stdlib-only. The extraction stages are the only part of the
pipeline that needs a network, and the machine's system python has no `openai`
package, so the call is a plain HTTPS request against the OpenAI-compatible
endpoint the repo already uses (OpenRouter).

The `Completer` protocol is the seam that makes the pipeline testable without a
network: every stage takes a completer, and the tests pass a stub that answers
from a fixed table.
"""
from __future__ import annotations

import json
import os
import ssl
import time
import urllib.error
import urllib.request
from typing import Any, Protocol

DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_TIMEOUT = 300

#: The env files to read for a key, when the environment has none. Named by the
#: consumer, never by this package.
ENV_FILE_VAR = "ADVENTUREKIT_ENV_FILE"

#: How much of an answer to allow. A reasoning model bills its thinking against
#: this budget on the route this package uses, so the number has to hold the
#: thinking and the answer together. Measured on a 23,000-character chunk of a
#: setting book: 8,000 came back empty with every token spent on reasoning, 16,000
#: answered in full, and an unused ceiling costs nothing, so this sits well clear of
#: the measured need rather than close to it.
DEFAULT_MAX_TOKENS = 32_000

#: Bundles to fall back on when the interpreter trusts nothing of its own.
CA_BUNDLES = (
    "/etc/ssl/cert.pem",
    "/etc/openssl/cert.pem",
    "/usr/local/etc/ca-certificates.crt",
)

_ca_source = "unknown"
_context_cache: "ssl.SSLContext | None" = None


def _ssl_context() -> ssl.SSLContext:
    """An SSL context that actually trusts something.

    A python.org framework interpreter on macOS ships no CA bundle of its own: its
    default path points at a certifi bundle that exists only once `pip install
    certifi` has put one there. Until then every HTTPS call from it fails with
    CERTIFICATE_VERIFY_FAILED, which is what a launchd job sees while the same code
    works in a shell that happens to export SSL_CERT_FILE. The failure is caught per
    chunk and recorded as a gap, so the run reports success with an empty
    extraction instead of saying it could not reach the model.

    Order: whatever the interpreter already trusts, then certifi, then
    SSL_CERT_FILE, then the bundle the platform ships. A candidate that exists but
    will not load is skipped rather than fatal, because the next one is the better
    answer. The one that won is kept for `ca_source()`.
    """
    global _ca_source, _context_cache
    if _context_cache is not None:
        return _context_cache

    candidates: list[tuple[str, str]] = []
    try:
        import certifi  # noqa: PLC0415 - optional, and absent on a bare install

        candidates.append(("certifi", certifi.where()))
    except ImportError:
        pass
    from_env = os.environ.get("SSL_CERT_FILE")
    if from_env:
        candidates.append(("SSL_CERT_FILE", from_env))
    candidates += [(path, path) for path in CA_BUNDLES]

    # The interpreter's own store first: on Linux and Homebrew that is the
    # operating system's certificate store, and an operator's SSL_CERT_FILE is
    # already folded into it.
    context = ssl.create_default_context()
    if context.cert_store_stats().get("x509_ca"):
        _context_cache, _ca_source = context, "interpreter default"
        return _context_cache

    for name, path in candidates:
        if not os.path.exists(path):
            continue
        try:
            loaded = ssl.create_default_context(cafile=path)
        except (ssl.SSLError, OSError):
            continue
        if loaded.cert_store_stats().get("x509_ca"):
            _context_cache, _ca_source = loaded, f"{name} ({path})"
            return _context_cache

    _context_cache, _ca_source = context, "none"
    return _context_cache


def ca_source() -> str:
    """Which trust store the context resolved to, for the doctor to print."""
    _ssl_context()
    return _ca_source


class LlmError(RuntimeError):
    """The model could not be reached, or answered with something unusable."""


class Completer(Protocol):
    """Anything that turns a system prompt and a user prompt into a JSON object."""

    def __call__(self, system: str, user: str, *, max_tokens: int = DEFAULT_MAX_TOKENS) -> dict[str, Any]: ...


def env_files() -> list[str]:
    """Where to look for a key when the environment does not carry one.

    The library is installed by whoever wants it, so it has no opinion about
    where a key lives and names no profile, bot or campaign. A consumer that
    keeps its key in a file names it in `ADVENTUREKIT_ENV_FILE`, one path or
    several separated by `os.pathsep`; the `.env` beside the package is read last
    because that is where a hand-run install puts it.
    """
    named = [p for p in os.environ.get(ENV_FILE_VAR, "").split(os.pathsep) if p.strip()]
    package = os.path.dirname(os.path.abspath(__file__))
    return [*named, os.path.join(os.path.dirname(package), ".env")]


def api_key() -> str | None:
    """The key, from the environment or from the files `env_files()` names.

    A named file that exists and cannot be read is an error rather than a missing
    key: the key may be sitting in there behind a permissions problem, and a run
    that treats it as absent fails later and less clearly.
    """
    for name in ("OPENROUTER_API_KEY", "ADVENTUREKIT_API_KEY"):
        value = os.environ.get(name)
        if value:
            return value
    unreadable: list[str] = []
    for path in env_files():
        if not os.path.exists(path):
            continue
        try:
            handle = open(path, encoding="utf-8")
        except OSError as err:
            # An unreadable .env is not the same as a missing key: the key may be
            # sitting in there behind a permissions problem, so this is recorded
            # and reported rather than skipped.
            unreadable.append(f"{path} ({err.strerror or err})")
            continue
        with handle:
            for line in handle:
                line = line.strip()
                if line.startswith("OPENROUTER_API_KEY="):
                    value = line.split("=", 1)[1].strip().strip('"').strip("'")
                    if value:
                        return value
    if unreadable:
        raise LlmError(
            "no extraction key in the environment, and these env files could not be read: "
            + "; ".join(unreadable)
        )
    return None


def model() -> str:
    return os.environ.get("ADVENTUREKIT_MODEL", DEFAULT_MODEL)


def base_url() -> str:
    return os.environ.get("ADVENTUREKIT_BASE_URL", DEFAULT_BASE_URL)


def openrouter(
    system: str,
    user: str,
    *,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    temperature: float = 0.1,
    attempts: int = 3,
    usage_sink: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """One JSON-mode completion. Retries the transient failures, raises the rest.

    `usage_sink`, when given, receives the response's `usage` block. The recording
    in `evals/` needs the token counts to price a run, and nothing else does, so
    the caller asks for them rather than every caller carrying them.
    """
    key = api_key()
    if not key:
        raise LlmError(
            "no API key: set OPENROUTER_API_KEY, or point "
            f"{ENV_FILE_VAR} at a file that holds it"
        )
    payload = {
        "model": model(),
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "response_format": {"type": "json_object"},
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    body = json.dumps(payload).encode("utf-8")
    last: Exception | None = None
    for attempt in range(1, attempts + 1):
        request = urllib.request.Request(
            f"{base_url().rstrip('/')}/chat/completions",
            data=body,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://github.com/luckrucksack/ttrpg-gm",
                "X-Title": "ttrpg-gm adventurekit",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=DEFAULT_TIMEOUT,
                                        context=_ssl_context()) as response:
                raw = response.read().decode("utf-8")
        except urllib.error.HTTPError as err:
            detail = err.read().decode("utf-8", "replace")[:400]
            last = LlmError(f"HTTP {err.code} from {base_url()}: {detail}")
            if err.code in (408, 409, 429) or err.code >= 500:
                time.sleep(2 ** attempt)
                continue
            raise last from err
        except (urllib.error.URLError, TimeoutError) as err:
            last = LlmError(f"could not reach {base_url()}: {err}")
            time.sleep(2 ** attempt)
            continue

        try:
            envelope = json.loads(raw)
        except json.JSONDecodeError as err:
            raise LlmError(f"model returned non-JSON envelope: {raw[:200]}") from err

        if "error" in envelope:
            raise LlmError(f"model error: {str(envelope['error'])[:400]}")
        if usage_sink is not None:
            usage_sink.update(envelope.get("usage") or {})
        return read_completion(envelope, max_tokens)

    raise last or LlmError("completion failed with no error recorded")


def read_completion(envelope: dict[str, Any], max_tokens: int) -> dict[str, Any]:
    """The answer out of a response envelope, or an error that names the fault.

    Kept out of `openrouter` so a synthetic envelope can be tested without a
    network, because the faults handled here are the ones that reach a run as an
    empty extraction rather than as a failure.

    A reasoning model bills its thinking against `max_tokens`, and this route does
    not honour a cap on that thinking, so a budget too small for both is spent
    entirely on thought: the answer arrives empty, the caller retries into the same
    wall, and every chunk becomes a gap. Truncation is reported as the budget it is,
    and only after the answer has been tried, so a complete answer that happens to
    sit at the limit is still accepted.
    """
    choices = envelope.get("choices") or []
    if not choices:
        raise LlmError(f"model returned no choices: {str(envelope)[:200]}")

    choice = choices[0]
    message = choice.get("message") or {}
    content = message.get("content") or ""
    finish = choice.get("finish_reason")
    usage = envelope.get("usage") or {}
    reason_tokens = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens")
    spent_on_thought = (
        f" ({reason_tokens} of them on reasoning)" if reason_tokens else ""
    )

    if not content:
        if finish == "length":
            raise LlmError(
                f"the answer was cut off at max_tokens={max_tokens}{spent_on_thought} "
                f"and arrived empty; raise max_tokens for this call"
            )
        raise LlmError(
            f"model returned an empty message (finish_reason={finish!r}"
            + (f", {len(message.get('reasoning') or '')} characters of reasoning" if message.get("reasoning") else "")
            + ")"
        )

    try:
        return parse_json(content)
    except LlmError as err:
        if finish == "length":
            raise LlmError(
                f"the answer was cut off at max_tokens={max_tokens}{spent_on_thought} "
                f"after {len(content)} characters; raise max_tokens for this call"
            ) from err
        raise


def parse_json(text: str) -> dict[str, Any]:
    """Read a JSON object out of a model message.

    A model asked for JSON returns JSON, and sometimes returns JSON wrapped in a
    fence, or preceded by a sentence it decided to add. Both are recoverable, so
    both are recovered. A message that is genuinely malformed fails with the
    position of the fault and the text around it, because "not JSON" tells the
    person reading the log nothing they can act on.
    """
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        while lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as err:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start < 0 or end <= start:
            raise LlmError(f"model message holds no JSON object: {cleaned[:200]!r}") from err
        try:
            parsed = json.loads(cleaned[start:end + 1])
        except json.JSONDecodeError as inner:
            where = max(0, inner.pos)
            window = cleaned[max(0, where - 120):where + 120]
            raise LlmError(
                f"model message is malformed JSON at line {inner.lineno} column {inner.colno} "
                f"({inner.msg}); around there: {window!r}"
            ) from inner

    if not isinstance(parsed, dict):
        raise LlmError(f"model returned a {type(parsed).__name__}, not an object")
    return parsed


def describe() -> dict[str, Any]:
    """What the doctor prints: which model, whether a key was found, and which
    certificate store the interpreter resolved.

    The trust store is reported because a run that cannot verify a certificate
    records every chunk as a gap and then reports success, so "which store is this
    using" is the first question a hollow extraction raises.
    """
    return {
        "model": model(),
        "base_url": base_url(),
        "key": "found" if api_key() else "missing",
        "key_files": [os.path.expanduser(p) for p in env_files()],
        "ca_source": ca_source(),
    }