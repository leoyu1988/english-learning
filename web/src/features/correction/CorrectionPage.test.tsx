import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, vi } from "vitest";

import { CorrectionPage } from "./CorrectionPage";

const correction = {
  id: "correction-1",
  created_at: "2026-08-22T10:00:00+08:00",
  model: "demo-model",
  original_dialogue: "I very like it.",
  corrected_dialogue: "I really like it.",
  issues: [
    {
      original: "I very like it.",
      suggestion: "I really like it.",
      explanation: "really 修饰动词。",
      type: "用词",
    },
  ],
  vocabulary: [
    {
      english: "really like",
      chinese: "非常喜欢",
      type: "phrase" as const,
      example: "I really like it.",
    },
  ],
  stats: { found: 1, added: 1, skipped: 0 },
  report_markdown_path: "data/corrections/20260822T100000-correction-1.md",
};

afterEach(() => {
  vi.unstubAllGlobals();
});

test("renders the natural rewrite before issue explanations and all write statistics", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(JSON.stringify(correction), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    ),
  );
  const user = userEvent.setup();

  render(<CorrectionPage />);
  await user.type(screen.getByLabelText("英文对话"), "I very like it.");
  await user.click(screen.getByRole("button", { name: "分析并保存" }));

  expect(
    await screen.findByRole("heading", { name: "地道版本" }),
  ).toBeInTheDocument();
  expect(
    screen.getByText("I really like it.", { selector: ".corrected-dialogue" }),
  ).toBeInTheDocument();
  expect(screen.getByText("用词")).toBeInTheDocument();
  expect(screen.getByText("really 修饰动词。")).toBeInTheDocument();
  expect(screen.getByText("找到 1 个词条")).toBeInTheDocument();
  expect(screen.getByText("新增 1 个，跳过 0 个重复词条")).toBeInTheDocument();
  expect(
    screen.getByText("data/corrections/20260822T100000-correction-1.md"),
  ).toBeInTheDocument();
});

test("explains when the original dialogue needs no corrections", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          ...correction,
          corrected_dialogue: "This sounds natural.",
          issues: [],
          vocabulary: [],
          stats: { found: 0, added: 0, skipped: 0 },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    ),
  );
  const user = userEvent.setup();

  render(<CorrectionPage />);
  await user.type(screen.getByLabelText("英文对话"), "This sounds natural.");
  await user.click(screen.getByRole("button", { name: "分析并保存" }));

  expect(
    await screen.findByText("原文表达自然，没有发现需要修改的问题。"),
  ).toBeInTheDocument();
});

test("disables empty and pending submissions, then restores the original input after an API error", async () => {
  let resolveRequest: (value: Response) => void;
  const pendingRequest = new Promise<Response>((resolve) => {
    resolveRequest = resolve;
  });
  vi.stubGlobal("fetch", vi.fn().mockReturnValueOnce(pendingRequest));
  const user = userEvent.setup();

  render(<CorrectionPage />);

  const submit = screen.getByRole("button", { name: "分析并保存" });
  expect(submit).toBeDisabled();

  const dialogue = screen.getByLabelText("英文对话");
  await user.type(dialogue, "I very like it. ");
  await user.click(submit);
  expect(screen.getByRole("button", { name: "正在分析…" })).toBeDisabled();

  resolveRequest!(
    new Response(
      JSON.stringify({
        error: { code: "model_unavailable", message: "分析服务暂不可用，请稍后重试。" },
      }),
      { status: 503, headers: { "Content-Type": "application/json" } },
    ),
  );

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "分析服务暂不可用，请稍后重试。",
  );
  expect(dialogue).toHaveValue("I very like it. ");
  expect(screen.getByRole("button", { name: "分析并保存" })).toBeEnabled();
});
