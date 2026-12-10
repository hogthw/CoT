"""
Lightweight Zero-Dependency LLM Client supporting:
1. builtin        - Offline Symbolic & Rubric-Aligned Engine (0 API cost, works out of the box)
2. ollama         - Local Open-Weight Models via Ollama (e.g., qwen2.5:7b, llama3.1:8b)
3. gemini         - Google Gemini REST API (supports text & image OCR)
4. openai_compat  - OpenAI / Groq / OpenRouter / LM Studio (/v1/chat/completions)
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional


@dataclass
class LLMConfig:
    provider: str = "builtin"  # "builtin" | "ollama" | "gemini" | "openai_compat"
    model: str = "verified-symbolic-v1"
    base_url: str = "http://localhost:11434"
    api_key: str = ""
    temperature: float = 0.0
    timeout: int = 45

    def to_public_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["has_api_key"] = bool(self.api_key)
        d["api_key"] = ("*" * 8 + self.api_key[-4:]) if len(self.api_key) > 6 else ("***" if self.api_key else "")
        return d


def _post_json(url: str, payload: Dict[str, Any], headers: Optional[Dict[str, str]] = None, timeout: int = 45) -> Dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    req_headers = {"Content-Type": "application/json"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=data, headers=req_headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw)


def _get_json(url: str, headers: Optional[Dict[str, str]] = None, timeout: int = 10) -> Dict[str, Any]:
    req = urllib.request.Request(url, headers=headers or {}, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
        return json.loads(raw)


class LLMClient:
    def __init__(self, config: Optional[LLMConfig] = None):
        self.config = config or LLMConfig(
            provider=os.environ.get("COT_LLM_PROVIDER", "builtin"),
            model=os.environ.get("COT_LLM_MODEL", "verified-symbolic-v1"),
            base_url=os.environ.get("COT_LLM_BASE_URL", "http://localhost:11434"),
            api_key=os.environ.get("COT_LLM_API_KEY", ""),
        )

    def update_config(self, data: Dict[str, Any]) -> LLMConfig:
        if "provider" in data and data["provider"] in ("builtin", "ollama", "gemini", "openai_compat"):
            self.config.provider = data["provider"]
        if "model" in data and data["model"]:
            self.config.model = str(data["model"]).strip()
        if "base_url" in data and data["base_url"] is not None:
            self.config.base_url = str(data["base_url"]).strip().rstrip("/")
        if "api_key" in data and data["api_key"] is not None:
            key = str(data["api_key"]).strip()
            # Do not overwrite with masked value
            if key and not key.startswith("****"):
                self.config.api_key = key
            elif key == "":
                self.config.api_key = ""
        if "temperature" in data:
            try:
                self.config.temperature = max(0.0, min(1.0, float(data["temperature"])))
            except (TypeError, ValueError):
                pass
        return self.config

    def is_external(self) -> bool:
        return self.config.provider != "builtin"

    def test_connection(self) -> Dict[str, Any]:
        if self.config.provider == "builtin":
            return {
                "ok": True,
                "provider": "builtin",
                "model": self.config.model,
                "message": "Chế độ Built-in Symbolic & Rubric Verifier sẵn sàng (0 chi phí, chạy offline 100%).",
            }
        try:
            if self.config.provider == "ollama":
                tags = _get_json(f"{self.config.base_url}/api/tags", timeout=5)
                models = [m.get("name", "") for m in tags.get("models", [])]
                return {
                    "ok": True,
                    "provider": "ollama",
                    "model": self.config.model,
                    "available_models": models,
                    "message": f"Kết nối Ollama thành công! Có {len(models)} mô hình cục bộ.",
                }
            reply = self.chat(
                system_prompt="Bạn là trợ lý toán học.",
                user_prompt="Trả lời đúng 1 chữ: OK",
            )
            return {
                "ok": True,
                "provider": self.config.provider,
                "model": self.config.model,
                "message": f"Kết nối thành công! Phản hồi thử nghiệm: {reply[:60]}",
            }
        except Exception as exc:
            return {
                "ok": False,
                "provider": self.config.provider,
                "model": self.config.model,
                "message": f"Không thể kết nối ({self.config.provider}): {exc}",
            }

    def chat(self, system_prompt: str, user_prompt: str) -> str:
        if self.config.provider == "ollama":
            url = f"{self.config.base_url}/api/chat"
            payload = {
                "model": self.config.model,
                "stream": False,
                "options": {"temperature": self.config.temperature},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            res = _post_json(url, payload, timeout=self.config.timeout)
            return res.get("message", {}).get("content", "")

        if self.config.provider == "gemini":
            if not self.config.api_key:
                raise RuntimeError("Thiếu Gemini API Key.")
            model = self.config.model or "gemini-2.0-flash"
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                f"?key={self.config.api_key}"
            )
            payload = {
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {"temperature": self.config.temperature},
            }
            res = _post_json(url, payload, timeout=self.config.timeout)
            candidates = res.get("candidates", [])
            if not candidates:
                raise RuntimeError(f"Gemini không trả về kết quả: {res}")
            parts = candidates[0].get("content", {}).get("parts", [])
            return "".join(p.get("text", "") for p in parts)

        if self.config.provider == "openai_compat":
            base = self.config.base_url or "https://api.openai.com/v1"
            url = f"{base}/chat/completions" if not base.endswith("/chat/completions") else base
            headers = {}
            if self.config.api_key:
                headers["Authorization"] = f"Bearer {self.config.api_key}"
            payload = {
                "model": self.config.model or "gpt-4o-mini",
                "temperature": self.config.temperature,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            res = _post_json(url, payload, headers=headers, timeout=self.config.timeout)
            choices = res.get("choices", [])
            if not choices:
                raise RuntimeError(f"API không trả về lựa chọn nào: {res}")
            return choices[0].get("message", {}).get("content", "")

        raise RuntimeError("chat() không áp dụng cho chế độ builtin.")

    def ocr_image_base64(self, image_b64: str, mime_type: str = "image/png") -> Dict[str, Any]:
        """Extract math solution text from an uploaded image via Gemini/OpenAI Vision if configured."""
        prompt = (
            "Hãy đọc chính xác lời giải toán tự luận tiếng Việt trong ảnh này. "
            "Viết lại từng bước trên từng dòng rõ ràng, giữ nguyên phép tính và đáp số của học sinh, "
            "KHÔNG tự sửa lỗi sai của học sinh."
        )
        if self.config.provider == "gemini" and self.config.api_key:
            model = self.config.model or "gemini-2.0-flash"
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                f"?key={self.config.api_key}"
            )
            payload = {
                "contents": [
                    {
                        "role": "user",
                        "parts": [
                            {"text": prompt},
                            {"inline_data": {"mime_type": mime_type, "data": image_b64}},
                        ],
                    }
                ]
            }
            res = _post_json(url, payload, timeout=self.config.timeout)
            parts = res.get("candidates", [{}])[0].get("content", {}).get("parts", [])
            return {"ok": True, "text": "".join(p.get("text", "") for p in parts).strip()}

        if self.config.provider == "openai_compat" and self.config.api_key:
            base = self.config.base_url or "https://api.openai.com/v1"
            url = f"{base}/chat/completions" if not base.endswith("/chat/completions") else base
            payload = {
                "model": self.config.model or "gpt-4o-mini",
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{image_b64}"}},
                        ],
                    }
                ],
            }
            res = _post_json(
                url,
                payload,
                headers={"Authorization": f"Bearer {self.config.api_key}"},
                timeout=self.config.timeout,
            )
            text = res.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
            return {"ok": True, "text": text}

        return {
            "ok": False,
            "text": "",
            "message": "Tính năng OCR ảnh bài làm cần cấu hình Gemini Vision hoặc OpenAI Vision trong tab Cấu hình LLM (chế độ Offline hỗ trợ nhập/chọn bài mẫu trực tiếp).",
        }
