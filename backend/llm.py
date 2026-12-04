"""LLM + speech-to-text access through the official OpenAI and Anthropic SDKs."""
import os
from typing import AsyncIterator, Optional

import anthropic
import openai

OPENAI_KEY = os.environ.get("OPENAI_API_KEY", "")
ANTHROPIC_KEY = os.environ.get("ANTHROPIC_API_KEY", "")

_openai = openai.AsyncOpenAI(api_key=OPENAI_KEY) if OPENAI_KEY else None
_anthropic = anthropic.AsyncAnthropic(api_key=ANTHROPIC_KEY) if ANTHROPIC_KEY else None


REASONING_EFFORT = os.environ.get("REASONING_EFFORT", "low")


class BudgetError(Exception):
    """Raised when the provider account has no credit / quota left."""


def available(provider: str) -> bool:
    return bool(_openai if provider == "openai" else _anthropic)


def _require(provider: str):
    client = _openai if provider == "openai" else _anthropic
    if client is None:
        key = "OPENAI_API_KEY" if provider == "openai" else "ANTHROPIC_API_KEY"
        raise RuntimeError(f"{key} manquante dans backend/.env")
    return client


async def transcribe(file, model: str, language: str, prompt: str) -> str:
    client = _require("openai")
    res = await client.audio.transcriptions.create(file=file, model=model, response_format="json",
                                                   language=language, prompt=prompt, temperature=0.0)
    return res.text or ""


async def complete(system: str, prompt: str) -> str:
    """One-shot, non-streamed generation for background work (quality over speed)."""
    if _openai:
        res = await _openai.chat.completions.create(
            model=os.environ.get("BRIEF_MODEL", "gpt-5.6-terra"), reasoning_effort="medium",
            messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}])
        return res.choices[0].message.content or ""
    client = _require("anthropic")
    async with client.messages.stream(model="claude-sonnet-5-5", max_tokens=16000, system=system,
                                      messages=[{"role": "user", "content": prompt}]) as stream:
        msg = await stream.get_final_message()
    return "".join(b.text for b in msg.content if b.type == "text")


async def stream_answer(provider: str, model: str, system: str, prompt: str,
                        image_b64: Optional[str] = None) -> AsyncIterator[str]:
    try:
        if provider == "anthropic":
            client = _require("anthropic")
            content = [{"type": "text", "text": prompt}]
            if image_b64:
                content.insert(0, {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                                "data": image_b64}})
            async with client.messages.stream(model=model, max_tokens=4000, system=system,
                                              output_config={"effort": "low"},
                                              messages=[{"role": "user", "content": content}]) as stream:
                async for text in stream.text_stream:
                    yield text
        else:
            client = _require("openai")
            content = [{"type": "text", "text": prompt}]
            if image_b64:
                content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"}})
            messages = [{"role": "system", "content": system}, {"role": "user", "content": content}]
            try:
                # Little reasoning: the first word arrives ~1 s sooner, calculations stay right.
                stream = await client.chat.completions.create(model=model, stream=True, messages=messages,
                                                              reasoning_effort=REASONING_EFFORT)
            except openai.BadRequestError as e:
                if "reasoning" not in str(e).lower():
                    raise
                stream = await client.chat.completions.create(model=model, stream=True, messages=messages)
            async for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
    except (openai.RateLimitError, openai.PermissionDeniedError) as e:
        if "quota" in str(e).lower() or "billing" in str(e).lower():
            raise BudgetError(str(e)) from e
        raise
    except (anthropic.RateLimitError, anthropic.PermissionDeniedError, anthropic.BadRequestError) as e:
        if "credit" in str(e).lower() or "billing" in str(e).lower():
            raise BudgetError(str(e)) from e
        raise
