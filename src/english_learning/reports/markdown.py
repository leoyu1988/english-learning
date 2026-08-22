from english_learning.domain.models import CorrectionRecord, TranslationRecord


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


def render_correction(record: CorrectionRecord) -> str:
    lines = [
        "# 英文对话改进",
        "",
        "## 地道版本",
        "",
        record.corrected_dialogue,
        "",
        "## 问题说明",
        "",
    ]
    if not record.issues:
        lines.extend(("原文表达自然，没有发现需要修改的问题。", ""))
    for issue in record.issues:
        lines.extend(
            (
                f"### {issue.type.value}",
                "",
                f"- 原文：{issue.original}",
                f"- 建议：{issue.suggestion}",
                f"- 说明：{issue.explanation}",
                "",
            )
        )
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
