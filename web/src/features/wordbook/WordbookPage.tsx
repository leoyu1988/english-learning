import { useEffect, useState, type FormEvent } from "react";

import { apiRequest } from "../../api/client";
import type { ReviewStatus, VocabularyType, WordbookResponse } from "../../api/types";

const typeLabels: Record<VocabularyType, string> = {
  word: "单词",
  phrase: "短语",
};

const statusLabels: Record<ReviewStatus, string> = {
  learning: "学习中",
  mastered: "已掌握",
};

function formatDate(value: string) {
  return new Date(value).toLocaleString();
}

export function WordbookPage() {
  const [query, setQuery] = useState("");
  const [type, setType] = useState<VocabularyType | "">("");
  const [status, setStatus] = useState<ReviewStatus | "">("");
  const [data, setData] = useState<WordbookResponse | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  async function load() {
    const parameters = new URLSearchParams();
    if (query.trim()) parameters.set("query", query.trim());
    if (type) parameters.set("type", type);
    if (status) parameters.set("status", status);

    setLoading(true);
    setError("");

    try {
      const search = parameters.toString();
      setData(
        await apiRequest<WordbookResponse>(
          `/api/wordbook${search ? `?${search}` : ""}`,
        ),
      );
    } catch {
      setError("无法读取单词本。");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void load();
  }

  return (
    <section aria-labelledby="wordbook-heading" className="wordbook-page">
      <h2 id="wordbook-heading">单词本</h2>
      <form aria-busy={loading} className="wordbook-filters" onSubmit={submit}>
        <label className="wordbook-filter-field" htmlFor="wordbook-query">
          搜索单词本
          <input
            id="wordbook-query"
            onChange={(event) => setQuery(event.target.value)}
            placeholder="英语或中文"
            type="search"
            value={query}
          />
        </label>
        <label className="wordbook-filter-field" htmlFor="wordbook-type">
          类型
          <select
            id="wordbook-type"
            onChange={(event) => setType(event.target.value as VocabularyType | "")}
            value={type}
          >
            <option value="">全部</option>
            <option value="word">单词</option>
            <option value="phrase">短语</option>
          </select>
        </label>
        <label className="wordbook-filter-field" htmlFor="wordbook-status">
          状态
          <select
            id="wordbook-status"
            onChange={(event) => setStatus(event.target.value as ReviewStatus | "")}
            value={status}
          >
            <option value="">全部</option>
            <option value="learning">学习中</option>
            <option value="mastered">已掌握</option>
          </select>
        </label>
        <button type="submit">查询</button>
      </form>

      {loading ? <p role="status">正在加载单词本…</p> : null}
      {error ? (
        <p className="wordbook-error" role="alert">
          {error}
        </p>
      ) : null}
      {!loading && !error && data ? (
        <>
          <p className="wordbook-total">共 {data.total} 个词条</p>
          {data.items.length === 0 ? (
            <p className="wordbook-empty" role="status">
              没有符合条件的词条。
            </p>
          ) : (
            <div className="wordbook-grid">
              {data.items.map((item) => (
                <article className="word-card" key={item.id}>
                  <h3 lang="en">{item.english}</h3>
                  <p className="word-card-chinese">{item.chinese}</p>
                  <p className="word-card-example" lang="en">
                    {item.example}
                  </p>
                  <p className="word-card-metadata">
                    {typeLabels[item.type]} · {statusLabels[item.review.status]} · 阶段 {item.review.stage}
                  </p>
                  <p className="word-card-schedule">
                    下次复习：{formatDate(item.review.next_review_at)}
                  </p>
                </article>
              ))}
            </div>
          )}
        </>
      ) : null}
    </section>
  );
}
