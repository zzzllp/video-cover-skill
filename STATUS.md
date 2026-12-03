# 封面 Skill（video-cover）｜项目状态

## 1. 项目定位
- 跨 Agent 通用的**两阶段多平台视频封面工作流 Skill**（适配 Codex、DSH、Claude Code、Antigravity）。
- 先出 1~3 版 `16:9` 完整母版并卡点等用户拍板，确认后再基于母版并发做各平台真·元素重排，输出全套精确尺寸图与公众号双联头图。

## 2. 核心文件与脚本
- `SKILL.md`：定义回合 1 母版卡点、回合 2 并发重排、看图自检与单槽位重抽流程。
- `references/layout-specs.md`：定义交付矩阵（`16x9`、`4x3`、`3x4`、`wechat_3618x1080`）、安全区规范、Prompt 模板与 7 条验收清单。
- `scripts/pack_covers.py`：纯 Python + Pillow 确定性收尾脚本，完成比例防呆、像素对齐、在 `X=2538` 硬拼 `3618×1080` 公众号图、生成 `qa_sheet.png` 质检看板，支持单槽位热更新。
- `agents/openai.yaml`：Codex 客户端元数据配置。

## 3. 当前状态
- 工作流规范、安全区定义与打包质检脚本已完整可用（当前位于 `D:\Work\软件工具\封面skill`，Git 分支 `main`，已同步公开库 `https://github.com/zzzllp/video-cover-skill`），不依赖无头浏览器即可跨平台运行。
- 后续按实际使用反馈微调各平台排版配方或补充示例模板即可。
