# literature-review-generator-skill

[英文指南](./README.en.md) | [项目首页](./README.md)

这个仓库正在迁移为 **skill-first、由 Codex 驱动** 的文献分析与综述写作工作台。当前 canonical 入口是仓库内技能：

- `.codex/skills/literature-review-orchestrator/SKILL.md`

旧的面向人的 CLI / GUI 路径在迁移期只保留为兼容层。

## 你可以做什么

- 扫描一个 PDF 文件夹，批量分析论文
- 使用 Zotero 报告 + 文献库路径来处理文献
- 生成论文摘要、综述提纲和完整综述
- 重试失败的论文或失败的综述章节
- 只重跑某一章或某一节
- 使用 CLI 兼容路径，或使用 canonical 的仓库内 skill 路径
- 先排队多个任务，之后再统一运行

## 开始之前

1. 安装依赖：

```bash
pip install -r requirements.txt
```

2. 先执行一次初始化：

```bash
python main.py --setup
```

3. 如果你走 legacy 兼容流程，请在 `config.ini` 中填好所需路径。canonical 的 AI-operated 路径应使用仓库内 skills + `runtime/**`。

## 快速开始

如果你已经有 PDF 文件夹，最简单的方式是：

```bash
python main.py --pdf-folder "D:\你的PDF文件夹路径" --analyze-only
```

然后继续执行：

```bash
python main.py --pdf-folder "D:\你的PDF文件夹路径" --generate-outline
python main.py --pdf-folder "D:\你的PDF文件夹路径" --generate-review
```

也可以一次跑完全部流程：

```bash
python main.py --pdf-folder "D:\你的PDF文件夹路径" --run-all
```

如果你想让输出文件带上自己的项目名，可以加 `--project-name`：

```bash
python main.py --pdf-folder "D:\你的PDF文件夹路径" --project-name "我的综述项目" --run-all
```

## PDF 文件夹模式

当你的论文 PDF 都放在同一个文件夹里时，用这个模式最方便。

常用命令：

```bash
python main.py --pdf-folder "D:\你的PDF文件夹路径" --analyze-only
python main.py --pdf-folder "D:\你的PDF文件夹路径" --generate-outline
python main.py --pdf-folder "D:\你的PDF文件夹路径" --generate-review
python main.py --pdf-folder "D:\你的PDF文件夹路径" --run-all
```

如果只想重做某一章：

```bash
python main.py --pdf-folder "D:\你的PDF文件夹路径" --generate-section <章节号>
```

这里要填提纲里的「实际章节号」。

如果第一阶段里有论文失败了：

```bash
python main.py --pdf-folder "D:\你的PDF文件夹路径" --retry-failed
```

## Zotero 模式

如果你在 legacy 兼容流程中使用 Zotero，请先在 `config.ini` 里设置：

- `Paths.zotero_report`
- `Paths.library_path`

你也可以在启动任务时直接在命令行里传入：

```bash
python main.py --project-name "我的综述项目" --zotero-report "D:\你的zotero_report.txt" --library-path "D:\你的Zotero文库路径" --analyze-only
```

然后继续跑同样的主流程：

```bash
python main.py --project-name "我的综述项目" --analyze-only
python main.py --project-name "我的综述项目" --generate-outline
python main.py --project-name "我的综述项目" --generate-review
```

## Canonical AI-operated 入口

请使用仓库内 orchestrator skill，而不是已移除的 GUI 包装层：

- `.codex/skills/literature-review-orchestrator/SKILL.md`
- `runtime/**`

## 队列任务

当你想先准备多个任务，之后统一执行时，队列模式很有用。

常用命令：

```bash
python main.py --queue-add --pdf-folder "D:\你的PDF文件夹路径" --project-name "我的综述项目" --analyze-only
python main.py --queue-run
python main.py --queue-list
python main.py --queue-cancel <job_id>
python main.py --queue-retry <job_id>
python main.py --queue-clear
```

如果你想指定某个队列文件：

```bash
python main.py --queue-file "custom_queue_file.json" --queue-list
```

如果你想一次加载多个队列文件：

```bash
python main.py --queue-run --queue-files "queue1.json" "queue2.json"
```

## 可选功能

这些功能有用，但不是最基础的必需项：

- `--prime-with-folder` + `--concept`：用概念文件夹做预热
- `--free-mode-profile`：加载 free mode 的 profile JSON
- `--free-mode-idea`：直接输入 free mode 想法文本
- `--merge`：合并多个 `summaries.json`
- `--validate-review`：在需要时额外检查已生成的综述
- `--outline-adopt`：在需要时使用手动采纳的提纲
- `--cleanup`：清理旧工作区文件，只保留最新任务文件
- `--retry-review-failed`：只重试失败或缺失的综述章节

## 输出文件

当前结果通常写到活动任务工作区：

```text
output/<project_name>__<job_id>/
```

常见文件：

- `artifacts/*_summaries.json`
- `artifacts/*_literature_review_outline.md`
- `reports/*_analyzed_papers.xlsx`
- `reports/*_literature_review.docx`
- `reports/*_failed_papers_report.txt`
- `checkpoints/*_review_checkpoint.json`
- `logs/`

如果你看到 `output/<project_name>/`，它通常只是兼容路径或指针，先优先看活动任务工作区。

## 排障提示

- 不知道从哪里开始时，先跑 `--analyze-only`。
- 想走 canonical 的 AI-operated 路径？使用 `.codex/skills/literature-review-orchestrator/SKILL.md`。
- 只想重做综述的一部分？用 `--generate-section <section_number>`。
- 只想重试失败项？用 `--retry-failed` 或 `--retry-review-failed`。
- 想给这次运行起个名字？加 `--project-name`。
- 用 Zotero 时，先确认报告路径和文献库路径已经填好。

如果你需要技术详细或开发说明，请查看单独的内部文档，不要把这些内容放到 README 里。
