import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, vi } from "vitest";

import { WordbookPage } from "./WordbookPage";

const response = {
  total: 1,
  items: [
    {
      id: "word-1",
      english: "take it easy",
      normalized_english: "take it easy",
      chinese: "放轻松",
      type: "phrase" as const,
      example: "Take it easy.",
      source: "translation" as const,
      created_at: "2026-08-22T10:00:00+08:00",
      review: {
        stage: 2,
        status: "learning" as const,
        next_review_at: "2026-08-24T10:00:00+08:00",
        last_reviewed_at: null,
        last_result: null,
        last_prompt_side: null,
      },
    },
  ],
};

afterEach(() => {
  vi.unstubAllGlobals();
});

test("submits explicit search and filters, then shows read-only review metadata", async () => {
  const fetchMock = vi
    .fn()
    .mockImplementation(() =>
      new Response(JSON.stringify(response), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
  vi.stubGlobal("fetch", fetchMock);
  const user = userEvent.setup();

  render(<WordbookPage />);
  await screen.findByText("take it easy");
  await user.type(screen.getByLabelText("搜索单词本"), "easy");
  await user.selectOptions(screen.getByLabelText("类型"), "phrase");
  await user.selectOptions(screen.getByLabelText("状态"), "learning");
  await user.click(screen.getByRole("button", { name: "查询" }));

  const path = String(fetchMock.mock.calls.at(-1)?.[0]);
  expect(path).toContain("query=easy");
  expect(path).toContain("type=phrase");
  expect(path).toContain("status=learning");
  expect(screen.getByText("共 1 个词条")).toBeInTheDocument();
  expect(screen.getByText("放轻松")).toBeInTheDocument();
  expect(screen.getByText("短语 · 学习中 · 阶段 2")).toBeInTheDocument();
  expect(screen.getByText(/下次复习：/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /编辑|删除/ })).not.toBeInTheDocument();
});

test("announces loading and gives an accessible empty result", async () => {
  let resolveRequest: (value: Response) => void;
  const pendingRequest = new Promise<Response>((resolve) => {
    resolveRequest = resolve;
  });
  vi.stubGlobal("fetch", vi.fn().mockReturnValue(pendingRequest));

  render(<WordbookPage />);

  expect(screen.getByRole("status")).toHaveTextContent("正在加载单词本…");

  resolveRequest!(
    new Response(JSON.stringify({ total: 0, items: [] }), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    }),
  );

  expect(await screen.findByText("共 0 个词条")).toBeInTheDocument();
  expect(screen.getByRole("status")).toHaveTextContent("没有符合条件的词条。");
});

test("shows a localized alert when the wordbook cannot be loaded", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));

  render(<WordbookPage />);

  expect(await screen.findByRole("alert")).toHaveTextContent("无法读取单词本。");
});
