import { apiRequest, ApiError } from "./client";

afterEach(() => {
  vi.unstubAllGlobals();
});

test("uses the safe Chinese API error message", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          error: {
            code: "model_timeout",
            message: "模型请求超时，请稍后重试。",
          },
        }),
        { status: 504, headers: { "Content-Type": "application/json" } },
      ),
    ),
  );

  await expect(apiRequest("/api/test")).rejects.toEqual(
    new ApiError("model_timeout", "模型请求超时，请稍后重试。", 504),
  );
});

test("uses a Chinese fallback for a non-JSON error response", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response("Internal Server Error: disk full", {
        status: 500,
        headers: { "Content-Type": "text/plain" },
      }),
    ),
  );

  await expect(apiRequest("/api/test")).rejects.toEqual(
    new Error("操作失败，请重试。"),
  );
});

test("uses a Chinese fallback when a successful response is not JSON", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response("not-json", {
        status: 200,
        headers: { "Content-Type": "text/plain" },
      }),
    ),
  );

  await expect(apiRequest("/api/test")).rejects.toEqual(
    new Error("服务器返回了无法识别的结果，请稍后重试。"),
  );
});

test("uses a Chinese fallback for network failures", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockRejectedValue(new TypeError("Failed to fetch secret host")),
  );

  await expect(apiRequest("/api/test")).rejects.toEqual(
    new Error("网络连接失败，请稍后重试。"),
  );
});
