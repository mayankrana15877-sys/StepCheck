"""Live check of the Claude API key and model names (PLAN section 4).

Run from the repo root after putting ANTHROPIC_API_KEY in .env:
    python scripts/smoke_llm.py

Makes one short text call and one small image call. Never prints the key and
never touches uploads/ or the database.

Ignores MOCK_MODE - always tests the real API if key is set.
"""

import base64
import io
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Unset Claude Code's internal base URL if present (we want real API)
if "ANTHROPIC_BASE_URL" in os.environ:
    del os.environ["ANTHROPIC_BASE_URL"]


def load_env() -> bool:
    env_file = ROOT / ".env"
    load_dotenv(dotenv_path=env_file)
    return env_file.is_file()


def mask_status(value: str | None) -> str:
    return f"set ({len(value)} chars)" if value else "NOT SET"


def make_test_image() -> bytes:
    image = Image.new("RGB", (640, 240), "white")
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.load_default(size=40)
    except TypeError:
        font = ImageFont.load_default()
    draw.text((40, 50), "2(x + 3) = 10", fill="black", font=font)
    draw.text((40, 140), "2x + 6 = 10", fill="black", font=font)
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def first_text(message) -> str:
    for block in message.content:
        if getattr(block, "type", None) == "text":
            return block.text
    return ""


def print_reply(message, name="response") -> None:
    print(f"   model: {message.model}  stop_reason: {message.stop_reason}")
    text = first_text(message)
    if text:
        print(f"   {name}: {text!r}")
    usage = getattr(message, "usage", None)
    if usage is not None:
        print(f"   tokens: in={usage.input_tokens} out={usage.output_tokens}")
    if message.stop_reason == "max_tokens":
        print("   WARNING: reply was cut off at max_tokens")


def report_error(anthropic, exc) -> None:
    request_id = getattr(exc, "request_id", None)
    suffix = f" (request_id {request_id})" if request_id else ""
    if isinstance(exc, anthropic.AuthenticationError):
        print(f"   FAILED: API key rejected (401){suffix}. Check ANTHROPIC_API_KEY in .env.")
    elif isinstance(exc, anthropic.PermissionDeniedError):
        print(f"   FAILED: key has no access to this model (403){suffix}. Check LLM_MODEL_* in .env.")
    elif isinstance(exc, anthropic.NotFoundError):
        print(f"   FAILED: model name or endpoint not found (404){suffix}. Check LLM_MODEL_* in .env.")
    elif isinstance(exc, anthropic.RateLimitError):
        print(f"   FAILED: rate limited or spend cap reached (429){suffix}.")
    elif isinstance(exc, anthropic.APITimeoutError):
        print(f"   FAILED: request timed out{suffix}.")
    elif isinstance(exc, anthropic.APIConnectionError):
        print(f"   FAILED: could not reach the API ({exc}){suffix}.")
    elif isinstance(exc, anthropic.APIStatusError):
        print(f"   FAILED: API error {exc.status_code}: {exc.message}{suffix}")
    else:
        print(f"   FAILED: {type(exc).__name__}: {exc}{suffix}")


def main() -> int:
    env_present = load_env()
    key = (os.getenv("ANTHROPIC_API_KEY") or "").strip()

    try:
        import anthropic
    except ImportError:
        print("anthropic SDK is not installed. Run: pip install -r requirements.txt")
        return 2

    from core.llm import LLM_MODEL_TEXT, LLM_MODEL_VISION

    print("StepCheck LLM smoke test")
    print(f"  .env file:          {'found' if env_present else 'not found'} ({ROOT / '.env'})")
    print(f"  ANTHROPIC_API_KEY:  {mask_status(key)}")
    print(f"  LLM_MODEL_VISION:   {LLM_MODEL_VISION}")
    print(f"  LLM_MODEL_TEXT:     {LLM_MODEL_TEXT}")
    print(f"  MOCK_MODE:          {os.getenv('MOCK_MODE', '(unset)')} (ignored by this script)")
    print(f"  anthropic SDK:      {anthropic.__version__}")

    if not key:
        print()
        print("FAILED: ANTHROPIC_API_KEY is not set.")
        print("Copy .env.example to .env in the repo root and add your Claude API key")
        print("(Console key with billing; not a chat subscription). Never commit .env.")
        return 2

    client = anthropic.Anthropic(api_key=key, timeout=60.0, max_retries=2)

    try:
        print("\n1. Text call")
        text_response = client.messages.create(
            model=LLM_MODEL_TEXT,
            max_tokens=256,
            system="Reply with exactly one word: OK",
            messages=[{"role": "user", "content": "Reply OK."}],
        )
        print_reply(text_response, "reply")

        print("\n2. Vision call")
        image_b64 = base64.standard_b64encode(make_test_image()).decode("ascii")
        vision_response = client.messages.create(
            model=LLM_MODEL_VISION,
            max_tokens=1024,
            system="You transcribe handwritten math. Copy each line exactly as written. Use Python syntax with explicit multiplication.",
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/png",
                                "data": image_b64,
                            },
                        },
                        {"type": "text", "text": "Transcribe the lines written in this image."},
                    ],
                }
            ],
        )
        print_reply(vision_response, "transcription")
    except anthropic.APIError as exc:
        report_error(anthropic, exc)
        return 1

    print("\nSMOKE TEST PASSED: the key and both model names work.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())