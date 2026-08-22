import { apiRequest, ApiError } from "./client";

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
