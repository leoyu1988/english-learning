import { useState } from "react";

import { CorrectionPage } from "./features/correction/CorrectionPage";
import { ReviewPage } from "./features/review/ReviewPage";
import { TranslationPage } from "./features/translation/TranslationPage";

type Page = "translation" | "review" | "correction" | "wordbook";

const labels: Record<Page, string> = {
  translation: "中文翻译",
  review: "今日复习",
  correction: "英文纠错",
  wordbook: "单词本",
};

const headings: Record<Page, string> = {
  translation: "中文对话翻译",
  review: "今日复习",
  correction: "英文对话纠错",
  wordbook: "单词本",
};

export function App() {
  const [page, setPage] = useState<Page>("translation");

  return (
    <div className="app-shell">
      <header className="app-header">
        <h1>英语学习助手</h1>
        <p>把日常对话变成可复习的英语学习内容。</p>
      </header>
      <nav aria-label="主要功能" className="primary-navigation">
        {(Object.keys(labels) as Page[]).map((key) => (
          <button
            aria-current={page === key ? "page" : undefined}
            className={page === key ? "is-active" : undefined}
            key={key}
            onClick={() => setPage(key)}
            type="button"
          >
            {labels[key]}
          </button>
        ))}
      </nav>
      <main className="page-content">
        {page === "translation" ? <TranslationPage /> : null}
        {page === "correction" ? <CorrectionPage /> : null}
        {page === "review" ? <ReviewPage /> : null}
        {page === "wordbook" ? (
          <>
            <h2>{headings[page]}</h2>
            <p>这个功能正在准备中。</p>
          </>
        ) : null}
      </main>
    </div>
  );
}
