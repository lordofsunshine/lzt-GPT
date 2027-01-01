import contextlib
import json
import sys


def _extract_content(response):
    if isinstance(response, str):
        return response
    choices = getattr(response, "choices", None)
    if not choices:
        return ""
    message = getattr(choices[0], "message", None)
    return getattr(message, "content", "") or ""


def main():
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except Exception as error:
        sys.stdout.write("G4F_RESULT:" + json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False) + "\n")
        return

    result = None
    errors = []
    try:
        with contextlib.redirect_stdout(sys.stderr):
            from g4f import Provider
            from g4f.client import Client
    except Exception as error:
        sys.stdout.write(
            "G4F_RESULT:" + json.dumps({"ok": False, "error": f"{type(error).__name__}: {error}"}, ensure_ascii=False) + "\n"
        )
        return

    providers = payload.get("providers") or [None]
    model = payload.get("model") or ""
    messages = payload.get("messages") or []

    for provider_name in providers:
        label = provider_name or "default"
        try:
            provider = None
            if provider_name:
                provider = getattr(Provider, provider_name, None)
                if provider is None:
                    errors.append(f"{label}: unknown provider")
                    continue
            client = Client(provider=provider) if provider is not None else Client()
            with contextlib.redirect_stdout(sys.stderr):
                response = client.chat.completions.create(
                    model=model,
                    messages=messages,
                    web_search=False,
                )
            content = _extract_content(response).strip()
            if content:
                result = {"ok": True, "content": content, "provider": label}
                break
            errors.append(f"{label}: empty response")
        except Exception as error:
            errors.append(f"{label}: {type(error).__name__}: {error}")

    if result is None:
        result = {"ok": False, "error": "; ".join(errors) or "no providers"}

    sys.stdout.write("G4F_RESULT:" + json.dumps(result, ensure_ascii=False) + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
