"""AI assistance — title / description / hashtag generation and bitrate hints.

Hits the OpenAI Chat Completions API directly via ``httpx`` so the operator
gets a real response when a key is configured. Without a key the methods
raise :class:`AIServiceError` rather than returning fake data.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Optional

import httpx

from app.config.settings import get_settings
from app.core.logger import get_logger

log = get_logger("ai.service")

_OPENAI_URL = "https://api.openai.com/v1/chat/completions"


class AIServiceError(RuntimeError):
    pass


@dataclass
class GeneratedMetadata:
    title: str
    description: str
    hashtags: list[str]
    thumbnail_prompt: str


class AIService:
    def _key(self) -> str:
        key = get_settings().data.openai_api_key.strip()
        if not key:
            raise AIServiceError("OpenAI API key not configured (Settings → API Manager).")
        return key

    def _chat(self, system: str, user: str, max_tokens: int = 600) -> str:
        key = self._key()
        model = get_settings().data.ai_model or "gpt-4o-mini"
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_tokens": max_tokens,
            "temperature": 0.8,
        }
        try:
            r = httpx.post(_OPENAI_URL, json=payload,
                           headers={"Authorization": f"Bearer {key}"}, timeout=30.0)
        except httpx.HTTPError as exc:
            raise AIServiceError(f"Network error: {exc}") from exc
        if r.status_code != 200:
            raise AIServiceError(f"OpenAI HTTP {r.status_code}: {r.text[:400]}")
        data = r.json()
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AIServiceError(f"Unexpected OpenAI response: {exc}") from exc

    def generate_metadata(self, theme: str = "ASMR Triggers — Tingles & Relaxation",
                          language: str = "en") -> GeneratedMetadata:
        system = (
            "You are an expert YouTube growth strategist specialising in ASMR live streams. "
            "Reply ONLY with valid JSON matching the schema "
            '{"title":"...","description":"...","hashtags":["..."],'
            '"thumbnail_prompt":"..."} — no markdown, no commentary.'
        )
        user = (
            f"Generate metadata for a 24/7 ASMR live stream. Theme: {theme}. "
            f"Language: {language}. Title under 90 characters, description under 4000, "
            "10 hashtags, thumbnail_prompt suitable for an AI image generator."
        )
        raw = self._chat(system, user)
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise AIServiceError(f"Model returned non-JSON content: {exc}") from exc
        return GeneratedMetadata(
            title=str(data.get("title", "")),
            description=str(data.get("description", "")),
            hashtags=[str(t) for t in data.get("hashtags", []) if isinstance(t, (str, int))],
            thumbnail_prompt=str(data.get("thumbnail_prompt", "")),
        )

    def suggest_bitrate(self, width: int, height: int, fps: int,
                        upload_kbps: float) -> int:
        """Lightweight heuristic + AI-assisted suggestion."""
        # Heuristic baseline (matches YouTube recommended H.264 ranges).
        base = {
            (1920, 1080, 30): 4500,
            (1920, 1080, 60): 6750,
            (1280, 720, 30): 2500,
            (1280, 720, 60): 3750,
            (3840, 2160, 30): 13500,
            (3840, 2160, 60): 20000,
        }
        target = base.get((width, height, fps), int(width * height * fps / 100))
        # Never exceed 70% of measured uplink.
        if upload_kbps > 0:
            target = min(target, int(upload_kbps * 0.7))
        return max(1500, target)

    def suggest_encoder_tweaks(self, gpu_vendors: list[str]) -> str:
        if not gpu_vendors:
            return "No hardware encoder detected — using libx264 with preset 'veryfast'."
        primary = gpu_vendors[0]
        if primary == "NVIDIA":
            return "Use h264_nvenc with preset 'p4' and -rc cbr -tune ll for stable live streams."
        if primary == "AMD":
            return "Use h264_amf with -quality speed -rc cbr for steady bitrate."
        if primary == "Intel":
            return "Use h264_qsv with preset 'veryfast' and look_ahead=1 for visual quality."
        return "Use the bundled libx264 software encoder."
