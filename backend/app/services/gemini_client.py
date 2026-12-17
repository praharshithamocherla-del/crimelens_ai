import json
import mimetypes
from pathlib import Path
from typing import Any, Optional, Tuple
from google import genai
from google.genai import types

from app.config import get_settings


class GeminiService:
    """Wrapper around the official google-genai SDK with clean Demo Mode fallback."""

    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def is_live(self) -> bool:
        return self.settings.is_live_gemini

    @property
    def model_name(self) -> str:
        return self.settings.GEMINI_MODEL

    def _get_client(self) -> Optional[genai.Client]:
        if not self.is_live:
            return None
        return genai.Client(api_key=self.settings.GEMINI_API_KEY.strip())

    def generate_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
    ) -> Tuple[Optional[str], str]:
        client = self._get_client()
        if client is None:
            return None, "DEMO"
        try:
            response = client.models.generate_content(
                model=self.model_name,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=temperature,
                ),
            )
            text = (response.text or "").strip()
            return text if text else None, "LIVE"
        except Exception as exc:
            # Fail closed on errors rather than hallucinating
            raise RuntimeError(f"Gemini API error ({self.model_name}): {exc}") from exc

    def generate_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
    ) -> Tuple[Optional[Any], str]:
        client = self._get_client()
        if client is None:
            return None, "DEMO"
        try:
            response = client.models.generate_content(
                model=self.model_name,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=temperature,
                    response_mime_type="application/json",
                ),
            )
            raw = (response.text or "").strip()
            if not raw:
                return None, "LIVE"
            return json.loads(raw), "LIVE"
        except Exception:
            return None, "LIVE"

    def analyze_image_json(
        self,
        *,
        image_path: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
    ) -> Tuple[Optional[dict[str, Any]], str]:
        client = self._get_client()
        if client is None:
            return None, "DEMO"
        path = Path(image_path)
        if not path.exists():
            return None, "LIVE"
        mime_type, _ = mimetypes.guess_type(str(path))
        if not mime_type:
            mime_type = "image/jpeg"
        image_bytes = path.read_bytes()
        try:
            response = client.models.generate_content(
                model=self.model_name,
                contents=[
                    types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                    user_prompt,
                ],
                config=types.GenerateContentConfig(
                    system_instruction=system_prompt,
                    temperature=temperature,
                    response_mime_type="application/json",
                ),
            )
            raw = (response.text or "").strip()
            if not raw:
                return None, "LIVE"
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else None, "LIVE"
        except Exception:
            return None, "LIVE"


gemini_service = GeminiService()
