import json

import httpx2 as httpx
import pytest
from pydantic import BaseModel

from english_learning.api_errors import AppError
from english_learning.llm.client import StructuredModelClient
from english_learning.settings import Settings


class Answer(BaseModel):
    value: str


def settings(tmp_path):
    return Settings(
        data_dir=tmp_path,
        model_base_url="https://model.test/v1",
        model_name="demo-model",
        model_api_key="top-secret",
    )


@pytest.mark.asyncio
async def test_valid_json_is_parsed(tmp_path):
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url == "https://model.test/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer top-secret"
        assert json.loads(request.content) == {
            "model": "demo-model",
            "messages": [
                {"role": "system", "content": "system"},
                {"role": "user", "content": "user"},
            ],
            "temperature": 0.2,
        }
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"value":"ok"}'}}]})

    http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    client = StructuredModelClient(settings(tmp_path), http_client)

    assert await client.complete("system", "user", Answer) == Answer(value="ok")


@pytest.mark.asyncio
async def test_invalid_first_response_gets_one_repair_attempt(tmp_path):
    responses = iter(("not-json", '{"value":"repaired"}'))
    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"content": next(responses)}}]})

    http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    client = StructuredModelClient(settings(tmp_path), http_client)

    assert await client.complete("system", "user", Answer) == Answer(value="repaired")
    assert len(requests) == 2
    assert json.loads(requests[1].content)["messages"][-2:] == [
        {"role": "assistant", "content": "not-json"},
        {
            "role": "user",
            "content": "仅返回符合所给 JSON 结构的对象，不要使用 Markdown 代码块，也不要补充解释。",
        },
    ]


@pytest.mark.asyncio
async def test_authentication_error_never_contains_api_key(tmp_path):
    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text="bad top-secret")

    http_client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    client = StructuredModelClient(settings(tmp_path), http_client)

    with pytest.raises(AppError) as captured:
        await client.complete("system", "user", Answer)

    assert captured.value.code == "model_authentication"
    assert "top-secret" not in captured.value.message


@pytest.mark.asyncio
async def test_aclose_keeps_an_injected_http_client_open(tmp_path):
    http_client = httpx.AsyncClient(transport=httpx.MockTransport(lambda _request: httpx.Response(200)))
    client = StructuredModelClient(settings(tmp_path), http_client)

    await client.aclose()

    assert http_client.is_closed is False
    await http_client.aclose()


@pytest.mark.asyncio
async def test_aclose_closes_an_internally_created_http_client(tmp_path):
    client = StructuredModelClient(settings(tmp_path))

    await client.aclose()

    assert client.http_client.is_closed is True
