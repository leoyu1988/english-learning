import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, vi } from "vitest";

import { TranslationPage } from "./TranslationPage";

afterEach(() => {
  vi.unstubAllGlobals();
});

test("submits dialogue and renders alternating Chinese and English with stats", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          id: "translation-1",
          created_at: "2026-08-22T10:00:00+08:00",
          model: "demo-model",
          original_dialogue: "小王：你今天有空吗？",
          pairs: [
            {
              speaker: "小王",
              chinese: "你今天有空吗？",
              english: "Are you free today?",
            },
          ],
          vocabulary: [
            {
              english: "be free",
              chinese: "有空",
              type: "phrase",
              example: "Are you free today?",
            },
          ],
          stats: { found: 1, added: 1, skipped: 0 },
          report_markdown_path:
            "data/translations/20260822T100000-translation-1.md",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    ),
  );
  const user = userEvent.setup();

  render(<TranslationPage />);
  await user.type(screen.getByLabelText("中文对话"), "小王：你今天有空吗？");
  await user.click(screen.getByRole("button", { name: "翻译并保存" }));

  expect(await screen.findByText("Are you free today?")).toBeInTheDocument();
  expect(
    screen.getByText("小王：你今天有空吗？", {
      selector: ".dialogue-pair-chinese",
    }),
  ).toBeInTheDocument();
  expect(screen.getByText("新增 1 个，跳过 0 个重复词条")).toBeInTheDocument();
  expect(screen.getByText("找到 1 个词条")).toBeInTheDocument();
  expect(
    screen.getByText("data/translations/20260822T100000-translation-1.md"),
  ).toBeInTheDocument();
});

test("keeps submission unavailable for empty dialogue and while translating", async () => {
  let resolveRequest: (value: Response) => void;
  const pendingRequest = new Promise<Response>((resolve) => {
    resolveRequest = resolve;
  });
  vi.stubGlobal("fetch", vi.fn().mockReturnValue(pendingRequest));
  const user = userEvent.setup();

  render(<TranslationPage />);

  const submit = screen.getByRole("button", { name: "翻译并保存" });
  expect(submit).toBeDisabled();

  await user.type(screen.getByLabelText("中文对话"), "你好");
  await user.click(submit);

  expect(screen.getByRole("button", { name: "正在翻译…" })).toBeDisabled();

  resolveRequest!(
    new Response(
      JSON.stringify({
        id: "translation-2",
        created_at: "2026-08-22T10:00:00+08:00",
        model: "demo-model",
        original_dialogue: "你好",
        pairs: [{ speaker: null, chinese: "你好", english: "Hello." }],
        vocabulary: [],
        stats: { found: 0, added: 0, skipped: 0 },
        report_markdown_path: "data/translations/translation-2.md",
      }),
      { status: 200, headers: { "Content-Type": "application/json" } },
    ),
  );

  expect(await screen.findByText("Hello.")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "翻译并保存" })).toBeEnabled();
});

test("shows the API error message without replacing the current dialogue", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          error: { code: "model_unavailable", message: "翻译服务暂不可用，请稍后重试。" },
        }),
        { status: 503, headers: { "Content-Type": "application/json" } },
      ),
    ),
  );
  const user = userEvent.setup();

  render(<TranslationPage />);
  const dialogue = screen.getByLabelText("中文对话");
  await user.type(dialogue, "今天下雨了。 ");
  await user.click(screen.getByRole("button", { name: "翻译并保存" }));

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "翻译服务暂不可用，请稍后重试。",
  );
  expect(dialogue).toHaveValue("今天下雨了。 ");
  expect(screen.getByRole("button", { name: "翻译并保存" })).toBeEnabled();
});
