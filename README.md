# Video Cover Skill (`video-cover`)

一套跨 Agent 通用的**两阶段多平台视频封面工作流 Skill**，适用于 **Codex、DSH、Claude Code、Antigravity** 等具备内置生图/改图能力的 AI 客户端。

## 核心特点

- **所见即所得，先定母版再扩尺寸**：回合 1 先产出 1~3 版带完整图文光影的 `16:9` 封面初稿，设置确认硬卡点，避免盲跑全套返工。
- **真·元素重新排版，拒绝硬裁边**：回合 2 基于确认母版（及可选的高清人像/产品原图双锚定），单轮并发重构 `4:3`、`3:4`、`2.35:1`、`1:1` 构图与标题换行。
- **零浏览器依赖的确定性收尾**：内置纯 Python + Pillow 脚本 `scripts/pack_covers.py`，无需无头 Chrome、不受客户端沙箱子进程限制，跨 Windows / macOS / Linux 运行。
- **公众号双联头图一键硬拼 + 视觉自检闭环**：自动精确对齐分辨率、在 `X = 2538` 拼合 `3618×1080` 公众号组合图，并输出带安全区虚线、竖版 15% 底部 UI 警示带与 1:1 手机缩略图的 `qa_sheet.png` 供 Agent 看图验收与单槽位热重试。

## 固定交付矩阵（4 件套）

| 文件名 | 比例 | 精确像素 | 用途 |
|---|---|---|---|
| `16x9.png` | 16:9 | `1920 × 1080` | B站 / YouTube 横版主图 |
| `4x3.png` | 4:3 | `1440 × 1080` | B站 / 视频号 / 抖音横版 |
| `3x4.png` | 3:4 | `1080 × 1440` | 小红书 / 抖音 / 视频号竖版 |
| `wechat_3618x1080.png` | 组合画布 | `3618 × 1080` | 公众号单张双联头图（左 `2538×1080` + 右 `1080×1080`，拼接缝 `X = 2538`） |
| `qa_sheet.png` | 质检看板 | 宽 `1800px` | 安全区叠加 + 手机信息流真实小图预览 |

## 安装方式

### 1. Codex / DSH / Claude Code / Antigravity 通用安装

将本仓库克隆或链接到对应客户端的全局 `skills/video-cover` 目录即可：

- **Codex**：`~/.codex/skills/video-cover`（或直接使用 Codex `$skill-installer` 从本仓库地址一键安装）
- **DSH**：`~/.dsh/skills/video-cover`
- **Antigravity**：`~/.gemini/config/skills/video-cover`
- **Claude Code**：`~/.claude/skills/video-cover`

### 2. Python 依赖

仅需 Python 3.9+ 与 Pillow：

```bash
pip install pillow
```

## 脚本独立用法

```bash
# 全量打包 + 拼公众号双联图 + 生成 qa_sheet.png
python scripts/pack_covers.py \
  --out-dir ./output \
  --r16x9 ./raw_16x9.png \
  --r4x3 ./raw_4x3.png \
  --r3x4 ./raw_3x4.png \
  --r235x100 ./raw_235x100.png \
  --r1x1 ./raw_1x1.png

# 质检发现单张不合格时，仅热更新单个槽位（自动重拼 wechat_3618x1080.png 与 qa_sheet.png）
python scripts/pack_covers.py \
  --out-dir ./output \
  --r1x1 ./raw_1x1_v2.png
```

## 目录结构

```text
.
├── SKILL.md                  # 两回合核心工作流与并发重排指令
├── agents/
│   └── openai.yaml           # Codex 客户端元数据
├── references/
│   └── layout-specs.md       # 交付矩阵、各画幅安全区、重排 Prompt 模板与验收清单
├── scripts/
│   └── pack_covers.py        # 纯 Pillow 像素对齐、公众号双拼与质检看板生成器
├── LICENSE
└── README.md
```

## License

MIT License
