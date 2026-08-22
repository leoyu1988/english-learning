# 英语学习本地 Web 系统

这是一个仅在个人电脑上运行的单用户英语学习工具，包含中文对话翻译、英文纠错、今日复习和只读单词本。FastAPI 同时提供本机 API 和构建后的 React 页面。

## 首次安装

以下命令都在项目根目录运行。需要 Python 3.11 或更高版本、Node.js 20.19.0 及以上的 20.x 版本（或 Node.js 22.12.0 及以上版本），以及 npm。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
npm --prefix web install
npm --prefix web run build
```

前端只需在首次安装或前端代码更新后重新构建。若尚未构建，启动命令会显示准确的构建命令并退出，不会启动一个缺少页面的服务。

## 配置模型

创建 `data/config.json`：

```json
{
  "model_base_url": "https://provider.example/v1",
  "model_name": "provider-model"
}
```

在启动应用的同一个终端中，通过静默交互提示读取 API Key：

```bash
printf "LLM_API_KEY: "
IFS= read -r -s LLM_API_KEY
printf "\n"
export LLM_API_KEY
```

输入的密钥不会在终端回显，命令历史也只会记录上面的提示命令，不会记录密钥值。也可以使用可信密码管理器的环境变量注入功能启动应用。推荐只通过 `LLM_API_KEY` 环境变量提供密钥，不要把密钥直接写在命令中，也不要写入 README、截图或版本库。`GET /api/health` 只返回模型是否已配置，不会返回完整密钥。`data/`、`.env` 和 `.env.*` 均被 Git 忽略；即使如此，也不应把真实密钥放入项目文件。

可选配置项 `model_timeout_seconds` 可以写入 `data/config.json`，用于调整模型请求超时秒数。应用调用 OpenAI 兼容的 Chat Completions 接口；请确认服务地址通常以 `/v1` 结尾。

## 日常启动

```bash
.venv/bin/python run.py
```

这一条命令会检查 `web/dist/index.html`，在 `127.0.0.1:8000` 启动服务，等待健康检查成功，然后打开默认浏览器。服务只监听本机回环地址，不会绑定到局域网或公网地址。

在无图形界面的环境或自动化检查中，可使用：

```bash
.venv/bin/python run.py --no-browser
```

如需停止服务，在启动它的终端按 `Ctrl-C`。

## 本地数据位置

所有业务数据默认位于项目根目录的 `data/`：

- `data/config.json`：模型地址、模型名和非敏感设置。
- `data/wordbook.json`：单词本、复习阶段和下次复习时间。
- `data/translations/<记录 ID>.json` 与同名 `.md`：每次中文翻译的结构化记录和可读报告。
- `data/corrections/<记录 ID>.json` 与同名 `.md`：每次英文纠错的结构化记录和可读报告。
- `data/backups/wordbook-<时间>.json`：写入前的有效单词本备份，自动保留最近 10 份。

每次成功的翻译或纠错都会同时生成同名 JSON/Markdown 报告，并以同一个逻辑事务更新单词本；失败时不会留下半份新报告或部分更新。关闭并重新启动应用后，单词、报告和复习进度仍从这些本地文件读取。

报告、单词本和复习状态不会上传到其他存储服务。用户提交的对话文本会离开电脑并发送给 `model_base_url` 指定的模型提供商，以完成翻译或纠错；应按照该提供商的隐私政策选择输入内容。

## 备份与恢复

应用启动时会校验 `data/wordbook.json`。如果文件损坏，应用会按时间从新到旧查找 `data/backups/`，并用最近一份通过格式校验的备份恢复单词本。损坏前最后一次尚未进入备份的数据可能需要重新录入。

如果没有任何有效备份，应用会停止启动并显示“单词本已损坏，且没有可用备份”，从而避免在未知状态上继续写入。此时请先复制整个 `data/` 目录作为现场备份，再检查 `data/wordbook.json` 和 `data/backups/`；不要直接覆盖仍可能用于恢复的文件。可将确认有效的备份复制为 `data/wordbook.json` 后重新启动。

`data/` 已从 Git 中排除，因此 Git 不能替代业务数据备份。需要迁移或额外保护数据时，请在应用停止后完整复制 `data/` 目录。
