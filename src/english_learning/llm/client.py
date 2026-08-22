import json
import re
from typing import TypeVar

import httpx2 as httpx
from pydantic import BaseModel, ValidationError

from english_learning.api_errors import AppError
from english_learning.settings import Settings


T = TypeVar("T", bound=BaseModel)
_JSON_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class StructuredModelClient:
    def __init__(self, settings: Settings, http_client: httpx.AsyncClient | None = None):
        self.settings = settings
        self._owns_http_client = http_client is None
        self.http_client = http_client or httpx.AsyncClient(timeout=settings.model_timeout_seconds)

    async def aclose(self) -> None:
        if self._owns_http_client:
            await self.http_client.aclose()

    async def complete(self, system_prompt: str, user_prompt: str, response_type: type[T]) -> T:
        if not self.settings.model_configured:
            raise AppError("model_not_configured", "请先配置模型地址、模型名称和 API Key。")

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        first = await self._request(messages)
        try:
            return self._parse(first, response_type)
        except (json.JSONDecodeError, ValidationError):
            pass

        repair_messages = messages + [
            {"role": "assistant", "content": first},
            {
                "role": "user",
                "content": "仅返回符合所给 JSON 结构的对象，不要使用 Markdown 代码块，也不要补充解释。",
            },
        ]
        repaired = await self._request(repair_messages)
        try:
            return self._parse(repaired, response_type)
        except (json.JSONDecodeError, ValidationError):
            pass
        raise AppError("model_invalid_response", "模型返回的数据格式无效，请重试。", 502)

    async def _request(self, messages: list[dict[str, str]]) -> str:
        try:
            response = await self.http_client.post(
                f"{self.settings.model_base_url.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {self.settings.model_api_key.get_secret_value()}"},
                json={"model": self.settings.model_name, "messages": messages, "temperature": 0.2},
            )
        except httpx.TimeoutException as exc:
            raise AppError("model_timeout", "模型请求超时，请稍后重试。", 504) from exc
        except httpx.HTTPError as exc:
            raise AppError("model_unavailable", "无法连接模型服务，请检查地址和网络。", 502) from exc

        if response.status_code == 401:
            raise AppError("model_authentication", "模型认证失败，请检查 API Key。", 401)
        if response.status_code == 429:
            raise AppError("model_rate_limited", "模型请求过于频繁，请稍后重试。", 429)
        if response.is_error:
            raise AppError("model_unavailable", "模型服务暂时不可用。", 502)
        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, ValueError):
            content = None
        if not isinstance(content, str):
            raise AppError("model_invalid_response", "模型返回的数据格式无效，请重试。", 502)
        return content

    @staticmethod
    def _parse(content: str, response_type: type[T]) -> T:
        cleaned = _JSON_FENCE.sub("", content.strip())
        return response_type.model_validate(json.loads(cleaned))
