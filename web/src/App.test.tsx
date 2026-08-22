import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { App } from "./App";

test("shows the four product areas and switches the active page", async () => {
  const user = userEvent.setup();

  render(<App />);

  expect(
    screen.getByRole("heading", { name: "中文对话翻译" }),
  ).toBeInTheDocument();

  await user.click(screen.getByRole("button", { name: "今日复习" }));

  expect(screen.getByRole("heading", { name: "今日复习" })).toBeInTheDocument();

  await user.click(screen.getByRole("button", { name: "英文纠错" }));

  expect(screen.getByLabelText("英文对话")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "英文纠错" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "单词本" })).toBeInTheDocument();

  await user.click(screen.getByRole("button", { name: "单词本" }));

  expect(screen.getByRole("heading", { name: "单词本" })).toBeInTheDocument();
  expect(screen.getByLabelText("搜索单词本")).toBeInTheDocument();
});
