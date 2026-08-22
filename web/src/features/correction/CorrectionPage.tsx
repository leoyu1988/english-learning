import { useState, type FormEvent } from "react";

import { apiRequest } from "../../api/client";
import type { CorrectionRecord } from "../../api/types";

export function CorrectionPage() {
  const [dialogue, setDialogue] = useState("");
  const [result, setResult] = useState<CorrectionRecord | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!dialogue.trim() || loading) {
      return;
    }

    setLoading(true);
    setError("");

    try {
      setResult(
        await apiRequest<CorrectionRecord>("/api/corrections", {
          method: "POST",
          body: JSON.stringify({ dialogue }),
        }),
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "分析失败，请重试。");
    } finally {
      setLoading(false);
    }
  }

  return (
    <section aria-labelledby="correction-heading">
      <h2 id="correction-heading">英文对话纠错</h2>
      <form aria-busy={loading} className="correction-form" onSubmit={submit}>
        <label htmlFor="english-dialogue">英文对话</label>
        <textarea
          id="english-dialogue"
          lang="en"
          onChange={(event) => setDialogue(event.target.value)}
          placeholder="For example: I very like this idea."
          rows={9}
          value={dialogue}
        />
        <button disabled={!dialogue.trim() || loading} type="submit">
          {loading ? "正在分析…" : "分析并保存"}
        </button>
      </form>

      {error && (
        <p className="correction-error" role="alert">
          {error}
        </p>
      )}

      {result && (
        <div className="result-panel">
          <h3>地道版本</h3>
          <p className="corrected-dialogue" lang="en">
            {result.corrected_dialogue}
          </p>

          <h3>问题说明</h3>
          {result.issues.length === 0 ? (
            <p>原文表达自然，没有发现需要修改的问题。</p>
          ) : (
            <div className="issue-list">
              {result.issues.map((issue, index) => (
                <article className="issue-card" key={`${issue.original}-${index}`}>
                  <span className="issue-type">{issue.type}</span>
                  <p>
                    原文：<span lang="en">{issue.original}</span>
                  </p>
                  <p>
                    建议：<span lang="en">{issue.suggestion}</span>
                  </p>
                  <p>
                    说明：<span>{issue.explanation}</span>
                  </p>
                </article>
              ))}
            </div>
          )}

          <h3>重点表达</h3>
          <ul className="vocabulary-list">
            {result.vocabulary.map((item) => (
              <li key={item.english}>
                <strong>{item.english}</strong>：{item.chinese}
              </li>
            ))}
          </ul>
          <p>找到 {result.stats.found} 个词条</p>
          <p>
            新增 {result.stats.added} 个，跳过 {result.stats.skipped} 个重复词条
          </p>
          <p>
            本地报告：<code>{result.report_markdown_path}</code>
          </p>
        </div>
      )}
    </section>
  );
}
