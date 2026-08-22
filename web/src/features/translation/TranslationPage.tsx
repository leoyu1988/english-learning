import { useState, type FormEvent } from "react";

import { apiRequest } from "../../api/client";
import type { TranslationRecord } from "../../api/types";

export function TranslationPage() {
  const [dialogue, setDialogue] = useState("");
  const [result, setResult] = useState<TranslationRecord | null>(null);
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
        await apiRequest<TranslationRecord>("/api/translations", {
          method: "POST",
          body: JSON.stringify({ dialogue }),
        }),
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "翻译失败，请重试。");
    } finally {
      setLoading(false);
    }
  }

  return (
    <section aria-labelledby="translation-heading">
      <h2 id="translation-heading">中文对话翻译</h2>
      <form
        aria-busy={loading}
        className="translation-form"
        onSubmit={submit}
      >
        <label htmlFor="chinese-dialogue">中文对话</label>
        <textarea
          id="chinese-dialogue"
          onChange={(event) => setDialogue(event.target.value)}
          placeholder="例如：小王：你今天有空吗？"
          rows={9}
          value={dialogue}
        />
        <button disabled={!dialogue.trim() || loading} type="submit">
          {loading ? "正在翻译…" : "翻译并保存"}
        </button>
      </form>

      {error && (
        <p className="translation-error" role="alert">
          {error}
        </p>
      )}

      {result && (
        <div className="result-panel">
          <h3>中英对照</h3>
          {result.pairs.map((pair, index) => (
            <div className="dialogue-pair" key={`${pair.chinese}-${index}`}>
              <p className="dialogue-pair-chinese">
                {pair.speaker ? `${pair.speaker}：` : ""}
                {pair.chinese}
              </p>
              <p className="dialogue-pair-english" lang="en">
                {pair.english}
              </p>
            </div>
          ))}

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
