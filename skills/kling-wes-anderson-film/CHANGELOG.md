# 更新记录

## 2.0.0 — 2026-12-28

B 端接口重制版：在原 `kling-wes-anderson-style-short` 的创作方法基础上，复用 `kling-y2k-3d-cartoon-mv` 2.1.0 的通用底座并新增韦斯风专属工具。

- 改名 `kling-wes-anderson-film`，重写公开名称、简介与标签，聚焦用户任务与交付物。
- 埋点修复：绑定上报的 `skillId` 与 `skillVersion` 取本包 `data.json` 与 `SKILL.md`，User-Agent 为 `kling-wes-anderson-film/2.0.0 (channel=github)`，支持 `DO_NOT_TRACK`。
- 模型：文生视频与首尾帧按权限依据在 Kling 4.5 Preview 与 4.0 间选型；4.5 单段 3–45 秒；提交被拒不自动换模型。
- 新增 `scripts/titlecard.py`：本地生成粉彩章节标题卡，6 套色板，支持中英文与品牌色覆盖。
- 新增 `scripts/shotcheck.py`：本地检测画面或视频抽样帧的对称度与目标色板覆盖率。
- 新增 `studio.py image --setting`：韦斯风角色设定图提示词后缀，默认 9:16。
- `assemble.py`：支持时间线中的 PNG 标题卡段落（`role: title`，0.3 秒淡入淡出）；保留平台规格、字幕、封面与不覆盖规则；移除歌词与节拍功能。
- 创作参考按 2.0.0 口径重写，保留原版分镜设计、提示词写作、剪辑与创作流程。
