from english_learning.domain.models import TranslationRecord


def render_translation(record: TranslationRecord) -> str:
    lines = ["# 中英对照", ""]
    for pair in record.pairs:
        chinese = f"{pair.speaker}：{pair.chinese}" if pair.speaker else pair.chinese
        lines.extend((chinese, pair.english, ""))
    lines.extend(("## 重点表达", ""))
    for item in record.vocabulary:
        lines.append(f"- **{item.english}**：{item.chinese} — {item.example}")
    lines.extend(
        (
            "",
            "## 写入统计",
            "",
            f"发现 {record.stats.found}，新增 {record.stats.added}，跳过重复 {record.stats.skipped}。",
            "",
        )
    )
    return "\n".join(lines)
