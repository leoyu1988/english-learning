import { useEffect, useRef, useState } from "react";

import { ApiError, apiRequest } from "../../api/client";
import type { ReviewCard, ReviewResult } from "../../api/types";

type CardState =
  | "question"
  | "remembered-reveal"
  | "mistaken-save-error"
  | "failed-reveal";
type Counts = { remembered: number; fuzzy: number; failed: number };
type RevealFocus = "answer" | "next";

const initialCounts: Counts = { remembered: 0, fuzzy: 0, failed: 0 };

function errorMessage(caught: unknown, fallback: string) {
  return caught instanceof ApiError ? caught.message : fallback;
}

function ReviewStats({ counts, total }: { counts: Counts; total: number }) {
  const completed = counts.remembered + counts.fuzzy + counts.failed;

  return (
    <dl aria-label="本次复习统计" className="review-stats">
      <div>
        <dt>今日总数</dt>
        <dd>{total}</dd>
      </div>
      <div>
        <dt>已完成</dt>
        <dd>{completed}</dd>
      </div>
      <div>
        <dt>已记住</dt>
        <dd>{counts.remembered}</dd>
      </div>
      <div>
        <dt>模糊</dt>
        <dd>{counts.fuzzy}</dd>
      </div>
      <div>
        <dt>不记得或记错</dt>
        <dd>{counts.failed}</dd>
      </div>
    </dl>
  );
}

export function ReviewPage() {
  const [cards, setCards] = useState<ReviewCard[]>([]);
  const [index, setIndex] = useState(0);
  const [cardState, setCardState] = useState<CardState>("question");
  const [counts, setCounts] = useState<Counts>(initialCounts);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [revealFocus, setRevealFocus] = useState<RevealFocus>("answer");
  const savingRef = useRef(false);
  const promptRef = useRef<HTMLDivElement>(null);
  const answerRef = useRef<HTMLDivElement>(null);
  const retryRef = useRef<HTMLButtonElement>(null);
  const nextRef = useRef<HTMLButtonElement>(null);
  const completionRef = useRef<HTMLDivElement>(null);
  const card = cards[index];

  useEffect(() => {
    apiRequest<ReviewCard[]>("/api/reviews/due")
      .then(setCards)
      .catch((caught) =>
        setError(errorMessage(caught, "无法加载今日复习。")),
      )
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (loading) return;

    if (!card) {
      if (cards.length > 0 && index >= cards.length) {
        completionRef.current?.focus();
      }
      return;
    }

    if (cardState === "mistaken-save-error") {
      retryRef.current?.focus();
    } else if (cardState === "remembered-reveal") {
      answerRef.current?.focus();
    } else if (cardState === "failed-reveal") {
      (revealFocus === "next" ? nextRef : answerRef).current?.focus();
    } else if (index > 0) {
      promptRef.current?.focus();
    }
  }, [card, cardState, cards.length, index, loading, revealFocus]);

  async function save(result: ReviewResult) {
    if (!card || savingRef.current) return false;

    savingRef.current = true;
    setSaving(true);
    setError("");
    try {
      await apiRequest(`/api/reviews/${card.item_id}/result`, {
        method: "POST",
        body: JSON.stringify({ result, prompt_side: card.prompt_side }),
      });
      return true;
    } catch (caught) {
      setError(errorMessage(caught, "保存复习结果失败，请重试。"));
      return false;
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  }

  async function recordFailure(
    result: "fuzzy" | "forgotten" | "mistaken",
  ) {
    const retryingMistaken = cardState === "mistaken-save-error";
    if (!(await save(result))) {
      if (result === "mistaken") setCardState("mistaken-save-error");
      return;
    }

    setCounts((current) =>
      result === "fuzzy"
        ? { ...current, fuzzy: current.fuzzy + 1 }
        : { ...current, failed: current.failed + 1 },
    );
    setRevealFocus(retryingMistaken ? "next" : "answer");
    setCardState("failed-reveal");
  }

  function advance() {
    setError("");
    setIndex((current) => current + 1);
    setCardState("question");
  }

  async function next() {
    if (cardState === "remembered-reveal") {
      if (!(await save("remembered"))) return;
      setCounts((current) => ({
        ...current,
        remembered: current.remembered + 1,
      }));
    }
    advance();
  }

  if (loading) {
    return (
      <section className="review-page">
        <h2>今日复习</h2>
        <p role="status">正在加载今日复习…</p>
      </section>
    );
  }

  if (!card && error) {
    return (
      <section className="review-page">
        <h2>今日复习</h2>
        <p className="review-error" role="alert">
          {error}
        </p>
      </section>
    );
  }

  if (!card) {
    return (
      <section className="review-page">
        <h2>今日复习</h2>
        <ReviewStats counts={counts} total={cards.length} />
        <div
          className="review-complete"
          ref={completionRef}
          role="status"
          tabIndex={-1}
        >
          <p className="review-complete-title">今日任务已完成。</p>
          <p>今天到期的词条已经全部处理，可以稍后再来。</p>
        </div>
      </section>
    );
  }

  const answerVisible = cardState !== "question";
  const promptLabel = card.prompt_side === "chinese" ? "中文" : "英文";
  const answerLabel = card.prompt_side === "chinese" ? "英文答案" : "中文答案";
  const announcement = answerVisible
    ? `答案：${card.answer}`
    : `第 ${index + 1} 张，${promptLabel}：${card.prompt}`;

  return (
    <section className="review-page">
      <h2>今日复习</h2>
      <ReviewStats counts={counts} total={cards.length} />
      <p className="review-progress">
        第 {index + 1} 张，共 {cards.length} 张
      </p>
      <p
        aria-atomic="true"
        aria-live="polite"
        className="review-announcement"
        role="status"
      >
        {announcement}
      </p>
      <article aria-busy={saving} className="review-card">
        <div
          className="review-card-side review-card-prompt"
          ref={promptRef}
          tabIndex={-1}
        >
          <p className="review-card-label">{promptLabel}</p>
          <p className="review-card-text">{card.prompt}</p>
        </div>
        {answerVisible ? (
          <div
            className="review-card-side review-card-answer"
            ref={answerRef}
            tabIndex={-1}
          >
            <p className="review-card-label">{answerLabel}</p>
            <p className="review-card-text">{card.answer}</p>
          </div>
        ) : null}
      </article>
      {error ? (
        <p className="review-error" role="alert">
          {error}
        </p>
      ) : null}
      <div aria-label="复习操作" className="review-actions" role="group">
        {cardState === "question" ? (
          <>
            <button
              disabled={saving}
              onClick={() => setCardState("remembered-reveal")}
              type="button"
            >
              已记住
            </button>
            <button
              disabled={saving}
              onClick={() => recordFailure("fuzzy")}
              type="button"
            >
              模糊
            </button>
            <button
              disabled={saving}
              onClick={() => recordFailure("forgotten")}
              type="button"
            >
              不记得
            </button>
          </>
        ) : null}
        {cardState === "remembered-reveal" ? (
          <>
            <button
              disabled={saving}
              onClick={() => recordFailure("mistaken")}
              type="button"
            >
              记错了
            </button>
            <button
              disabled={saving}
              onClick={next}
              ref={nextRef}
              type="button"
            >
              下一个
            </button>
          </>
        ) : null}
        {cardState === "mistaken-save-error" ? (
          <button
            disabled={saving}
            onClick={() => recordFailure("mistaken")}
            ref={retryRef}
            type="button"
          >
            重试保存记错了
          </button>
        ) : null}
        {cardState === "failed-reveal" ? (
          <button
            disabled={saving}
            onClick={next}
            ref={nextRef}
            type="button"
          >
            下一个
          </button>
        ) : null}
      </div>
      {saving ? (
        <p aria-live="polite" className="review-saving">
          正在保存复习结果…
        </p>
      ) : null}
    </section>
  );
}
