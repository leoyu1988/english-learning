import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, vi } from "vitest";

import type { ReviewCard } from "../../api/types";
import { ReviewPage } from "./ReviewPage";

const cards: ReviewCard[] = [
  {
    item_id: "word-1",
    prompt_side: "chinese",
    prompt: "放轻松",
    answer: "take it easy",
  },
  {
    item_id: "word-2",
    prompt_side: "english",
    prompt: "be free",
    answer: "有空",
  },
];

type FetchCall = {
  url: string;
  method: string;
  body?: string;
};

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function installFetch(reviewCards: ReviewCard[] = cards) {
  const calls: FetchCall[] = [];
  const fetchMock = vi.fn(
    async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      calls.push({
        url,
        method: init?.method ?? "GET",
        body: init?.body as string | undefined,
      });
      return url === "/api/reviews/due"
        ? jsonResponse(reviewCards)
        : jsonResponse({ id: "saved" });
    },
  );
  vi.stubGlobal("fetch", fetchMock);
  return { calls, fetchMock };
}

function expectStat(label: string, value: number) {
  expect(screen.getByText(label).closest("div")).toHaveTextContent(
    `${label}${value}`,
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
});

test("loads cards with only the requested prompt side visible", async () => {
  installFetch();

  render(<ReviewPage />);

  expect(screen.getByText("正在加载今日复习…")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "已记住" })).not.toBeInTheDocument();
  expect(await screen.findByText("放轻松")).toBeInTheDocument();
  expect(screen.getByText("中文")).toBeInTheDocument();
  expect(screen.queryByText("take it easy")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "已记住" })).toBeEnabled();
  expect(screen.getByRole("button", { name: "模糊" })).toBeEnabled();
  expect(screen.getByRole("button", { name: "不记得" })).toBeEnabled();
});

test("posts fuzzy immediately, reveals the answer, and advances without a second post", async () => {
  const { calls } = installFetch();
  const user = userEvent.setup();
  render(<ReviewPage />);
  await screen.findByText("放轻松");

  await user.click(screen.getByRole("button", { name: "模糊" }));

  expect(await screen.findByText("take it easy")).toBeInTheDocument();
  expect(screen.getByText("英文答案")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "下一个" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "已记住" })).not.toBeInTheDocument();
  expect(calls).toEqual([
    { url: "/api/reviews/due", method: "GET", body: undefined },
    {
      url: "/api/reviews/word-1/result",
      method: "POST",
      body: JSON.stringify({ result: "fuzzy", prompt_side: "chinese" }),
    },
  ]);

  await user.click(screen.getByRole("button", { name: "下一个" }));

  expect(screen.getByText("be free")).toBeInTheDocument();
  expect(screen.getByText("英文")).toBeInTheDocument();
  expect(screen.queryByText("有空")).not.toBeInTheDocument();
  expect(calls).toHaveLength(2);
});

test("posts forgotten immediately and counts it in the failure total", async () => {
  const { calls } = installFetch([cards[0]]);
  const user = userEvent.setup();
  render(<ReviewPage />);
  await screen.findByText("放轻松");

  await user.click(screen.getByRole("button", { name: "不记得" }));
  expect(await screen.findByText("take it easy")).toBeInTheDocument();

  expect(JSON.parse(calls[1].body ?? "{}")).toEqual({
    result: "forgotten",
    prompt_side: "chinese",
  });
  expectStat("不记得或记错", 1);
});

test("delays remembered until Next and sends the English prompt direction", async () => {
  const { calls } = installFetch([cards[1]]);
  const user = userEvent.setup();
  render(<ReviewPage />);
  await screen.findByText("be free");

  await user.click(screen.getByRole("button", { name: "已记住" }));

  expect(screen.getByText("有空")).toBeInTheDocument();
  expect(screen.getByText("中文答案")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "记错了" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "下一个" })).toBeInTheDocument();
  expect(calls).toHaveLength(1);

  await user.click(screen.getByRole("button", { name: "下一个" }));

  await screen.findByText("今日任务已完成。");
  expect(calls).toHaveLength(2);
  expect(calls[1]).toEqual({
    url: "/api/reviews/word-2/result",
    method: "POST",
    body: JSON.stringify({ result: "remembered", prompt_side: "english" }),
  });
  expectStat("已完成", 1);
  expectStat("已记住", 1);
});

test("changes a revealed remembered card to mistaken without posting remembered", async () => {
  const { calls } = installFetch([cards[0]]);
  const user = userEvent.setup();
  render(<ReviewPage />);
  await screen.findByText("放轻松");

  await user.click(screen.getByRole("button", { name: "已记住" }));
  await user.click(screen.getByRole("button", { name: "记错了" }));

  expect(calls).toHaveLength(2);
  expect(JSON.parse(calls[1].body ?? "{}")).toEqual({
    result: "mistaken",
    prompt_side: "chinese",
  });
  expect(screen.getByRole("button", { name: "下一个" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "记错了" })).not.toBeInTheDocument();
  expectStat("不记得或记错", 1);
});

test("retries only the attempted mistaken result after its save fails", async () => {
  const { fetchMock } = installFetch([cards[0]]);
  fetchMock.mockImplementationOnce(async () => jsonResponse([cards[0]]));
  fetchMock.mockImplementationOnce(async () =>
    jsonResponse(
      { error: { code: "save_failed", message: "记错结果保存失败。" } },
      503,
    ),
  );
  fetchMock.mockImplementationOnce(async () => jsonResponse({ id: "saved" }));
  const user = userEvent.setup();
  render(<ReviewPage />);
  await screen.findByText("放轻松");

  await user.click(screen.getByRole("button", { name: "已记住" }));
  await user.click(screen.getByRole("button", { name: "记错了" }));

  expect(await screen.findByRole("alert")).toHaveTextContent("记错结果保存失败。");
  const retry = screen.getByRole("button", { name: "重试保存记错了" });
  expect(retry).toHaveFocus();
  expect(screen.queryByRole("button", { name: "下一个" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "记错了" })).not.toBeInTheDocument();

  await user.click(retry);

  const postedResults = fetchMock.mock.calls
    .slice(1)
    .map(([, init]) => JSON.parse(String(init?.body)).result);
  expect(postedResults).toEqual(["mistaken", "mistaken"]);
  expect(await screen.findByRole("button", { name: "下一个" })).toHaveFocus();
  expectStat("不记得或记错", 1);
});

test("moves focus to the announced answer when a card is revealed", async () => {
  installFetch([cards[0]]);
  const user = userEvent.setup();
  render(<ReviewPage />);
  await screen.findByText("放轻松");

  await user.click(screen.getByRole("button", { name: "已记住" }));

  const answer = screen.getByText("take it easy").closest(".review-card-answer");
  expect(answer).toHaveFocus();
  expect(screen.getByRole("status")).toHaveTextContent("答案：take it easy");
});

test("moves focus to the announced prompt after advancing to the next card", async () => {
  installFetch();
  const user = userEvent.setup();
  render(<ReviewPage />);
  await screen.findByText("放轻松");
  await user.click(screen.getByRole("button", { name: "模糊" }));

  await user.click(await screen.findByRole("button", { name: "下一个" }));

  const prompt = screen.getByText("be free").closest(".review-card-prompt");
  expect(prompt).toHaveFocus();
  expect(screen.getByRole("status")).toHaveTextContent("第 2 张，英文：be free");
});

test("moves focus to the announced completion message after the final card", async () => {
  installFetch([cards[0]]);
  const user = userEvent.setup();
  render(<ReviewPage />);
  await screen.findByText("放轻松");
  await user.click(screen.getByRole("button", { name: "模糊" }));

  await user.click(await screen.findByRole("button", { name: "下一个" }));

  const completion = screen.getByRole("status");
  expect(completion).toHaveTextContent("今日任务已完成。");
  expect(completion).toHaveFocus();
});

test("disables every question action while an immediate result is saving", async () => {
  let resolveSave!: (response: Response) => void;
  const pendingSave = new Promise<Response>((resolve) => {
    resolveSave = resolve;
  });
  const { fetchMock } = installFetch([cards[0]]);
  fetchMock.mockImplementationOnce(async () => jsonResponse([cards[0]]));
  fetchMock.mockImplementationOnce(() => pendingSave);
  const user = userEvent.setup();
  render(<ReviewPage />);
  await screen.findByText("放轻松");

  await user.click(screen.getByRole("button", { name: "模糊" }));

  expect(screen.getByRole("button", { name: "已记住" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "模糊" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "不记得" })).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "不记得" }));
  expect(fetchMock).toHaveBeenCalledTimes(2);

  resolveSave(jsonResponse({ id: "saved" }));
  expect(await screen.findByText("take it easy")).toBeInTheDocument();
});

test("disables remembered reveal actions while saving and prevents duplicate success", async () => {
  let resolveSave!: (response: Response) => void;
  const pendingSave = new Promise<Response>((resolve) => {
    resolveSave = resolve;
  });
  const { fetchMock } = installFetch([cards[0]]);
  fetchMock.mockImplementationOnce(async () => jsonResponse([cards[0]]));
  fetchMock.mockImplementationOnce(() => pendingSave);
  const user = userEvent.setup();
  render(<ReviewPage />);
  await screen.findByText("放轻松");
  await user.click(screen.getByRole("button", { name: "已记住" }));

  await user.click(screen.getByRole("button", { name: "下一个" }));

  expect(screen.getByRole("button", { name: "记错了" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "下一个" })).toBeDisabled();
  await user.click(screen.getByRole("button", { name: "下一个" }));
  expect(fetchMock).toHaveBeenCalledTimes(2);

  resolveSave(jsonResponse({ id: "saved" }));
  expect(await screen.findByText("今日任务已完成。")).toBeInTheDocument();
});

test("keeps a failed immediate result recoverable on the same concealed card", async () => {
  const { fetchMock } = installFetch([cards[0]]);
  fetchMock.mockImplementationOnce(async () => jsonResponse([cards[0]]));
  fetchMock.mockImplementationOnce(async () =>
    jsonResponse(
      { error: { code: "save_failed", message: "保存失败，请重试。" } },
      503,
    ),
  );
  fetchMock.mockImplementationOnce(async () => jsonResponse({ id: "saved" }));
  const user = userEvent.setup();
  render(<ReviewPage />);
  await screen.findByText("放轻松");

  await user.click(screen.getByRole("button", { name: "模糊" }));

  expect(await screen.findByRole("alert")).toHaveTextContent("保存失败，请重试。");
  expect(screen.queryByText("take it easy")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "模糊" })).toBeEnabled();
  expectStat("已完成", 0);

  await user.click(screen.getByRole("button", { name: "模糊" }));
  expect(await screen.findByText("take it easy")).toBeInTheDocument();
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  expect(fetchMock).toHaveBeenCalledTimes(3);
});

test("keeps a failed remembered confirmation revealed and does not advance", async () => {
  const { fetchMock } = installFetch([cards[0], cards[1]]);
  fetchMock.mockImplementationOnce(async () => jsonResponse([cards[0], cards[1]]));
  fetchMock.mockImplementationOnce(async () =>
    jsonResponse(
      { error: { code: "save_failed", message: "确认失败，请重试。" } },
      503,
    ),
  );
  fetchMock.mockImplementationOnce(async () => jsonResponse({ id: "saved" }));
  const user = userEvent.setup();
  render(<ReviewPage />);
  await screen.findByText("放轻松");
  await user.click(screen.getByRole("button", { name: "已记住" }));

  await user.click(screen.getByRole("button", { name: "下一个" }));

  expect(await screen.findByRole("alert")).toHaveTextContent("确认失败，请重试。");
  expect(screen.getByText("take it easy")).toBeInTheDocument();
  expect(screen.queryByText("be free")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: "下一个" })).toBeEnabled();
  expectStat("已完成", 0);

  await user.click(screen.getByRole("button", { name: "下一个" }));
  expect(await screen.findByText("be free")).toBeInTheDocument();
  expect(fetchMock).toHaveBeenCalledTimes(3);
});

test("shows a load error instead of stale actions", async () => {
  const fetchMock = vi.fn().mockResolvedValue(
    jsonResponse(
      { error: { code: "load_failed", message: "无法加载今日复习。" } },
      503,
    ),
  );
  vi.stubGlobal("fetch", fetchMock);

  render(<ReviewPage />);

  expect(await screen.findByRole("alert")).toHaveTextContent("无法加载今日复习。");
  expect(screen.queryByRole("button", { name: "已记住" })).not.toBeInTheDocument();
});

test("uses a Chinese load fallback for an ordinary transport error", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

  render(<ReviewPage />);

  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("无法加载今日复习。");
  expect(alert).not.toHaveTextContent("Failed to fetch");
});

test("uses a Chinese save fallback when a success response contains invalid JSON", async () => {
  const { fetchMock } = installFetch([cards[0]]);
  fetchMock.mockImplementationOnce(async () => jsonResponse([cards[0]]));
  fetchMock.mockImplementationOnce(async () =>
    new Response("not-json", {
      status: 200,
      headers: { "Content-Type": "application/json" },
    }),
  );
  const user = userEvent.setup();
  render(<ReviewPage />);
  await screen.findByText("放轻松");

  await user.click(screen.getByRole("button", { name: "模糊" }));

  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("保存复习结果失败，请重试。");
  expect(alert).not.toHaveTextContent("JSON");
});

test("shows an empty completed session with zeroed statistics", async () => {
  installFetch([]);

  render(<ReviewPage />);

  expect(await screen.findByText("今日任务已完成。")).toBeInTheDocument();
  expectStat("今日总数", 0);
  expectStat("已完成", 0);
  expectStat("已记住", 0);
  expectStat("模糊", 0);
  expectStat("不记得或记错", 0);
});
