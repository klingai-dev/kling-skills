# 2.1.0 · 2026-12-28

在 2.0.0 基础上的名称、描述与功能升级；2.0.0 包（`kling-zhang-yimou-film-aesthetics`）与原版 1.0.1 保留不动。

- 英文名（name / slug / 绑定上报 skillId）改为 `kling-zhang-yimou-style-film`；中文展示名改为「可灵AI国风电影短片｜张艺谋电影美学·武侠·历史史诗·国潮大片」（需求词前置）。绑定上报、User-Agent、本地事件与文档示例同步为新名字与新版本号 2.1.0。
- description 改为从用户说法起手（把一句故事、一段小说或一张人物参考图做成国风短片；做国风短片、武侠短片、古装短片、国风电影感视频、国潮品牌大片等触发词），写明交付物（身份板、分镜与逐镜提示词、成片、封面、交付清单与用量账单）与“每次付费生成单独确认”；边界压缩为一句。summary、tags 增加武侠短片、古装短片、国风短片等任务词。
- 新增 `scripts/ledger.py` 与 `studio.py accept`：每镜人工验收结论写回原任务记录并保留历史；`ledger.py build --dir <项目目录> --output <交付清单.md>` 汇总文件、类型、模型、状态、实测规格、用量、账单与验收结论成交付清单。
- 新增 `scripts/presets.py`，`assemble.py --preset` 可选 cinema（1920×1080@24）、widescreen（2160×1080@24）、vertical（1080×1920@30）及抖音 / 快手 / 视频号 / 小红书 / B站规格；新增 `--cover-at` 抽帧出封面 PNG、`--cover-title` 叠标题（Pillow + 中文字体）；时间线可写 `bpm` 或 `beats`，装配时校验每个切点离最近节拍不超过 `beat_tolerance`（默认 ±0.25 秒）。
- 新增 `scripts/lyrics.py` 与 `assemble.py --lrc`：用户自备带时间码的台词 / 字幕文件（.lrc，多时间戳、offset、UTF-8/UTF-16/GB18030）可直接转字幕；本风格默认无字幕，只在用户提供台词或字幕文件时使用。
- 合并保留 2.0.0 的黑场淡入淡出：时间线 `fade {in,out}`（各 0–3 秒、之和不超过总长），画面 fade 与音轨 afade 同步；装配结果含 `fade` 字段。
- `studio.py image --turnaround`：追加角色正 / 侧 / 背三视图设定后缀（纯白背景、横排并排），默认 16:9。
- 新增官方对口型两步：`studio.py lip-face`（POST /v1/videos/identify-face，取会话号与人脸）与 `studio.py lip-sync`（POST /v1/videos/advanced-lip-sync，把指定片段台词音频同步到指定人脸）；仅单人正脸、视频 720p/1080p 且 2–60 秒、音频 2–60 秒且 ≤5MB，插入区间与人脸区间重合至少 2 秒；两步各自预览确认、单独计费，不自动重试；`collect` 可续查、`accept` 可验收。
- 参考更新：`references/api-contract.md` 增加对口型接口与来源；`references/runtime.md` 增加三视图、对口型、验收台账、输出规格 / 封面 / 字幕用法；`references/kling-execution-policy.md` 更新对口型与三视图、台账边界；`references/提示词写作.md` 新增“从一段小说 / 剧本到分镜”步骤；四份创作参考的声音边界表述同步为“口型见执行约束”。
- 公开文档不列举旧平台模型名：SKILL.md、执行约束与四份创作参考的开头统一改为“旧平台参数、旧模型名与未接入能力不作为本版执行要求”，避免被误读为本包在使用旧模型。
- 仅完成离线校验，未使用真实账号绑定、对口型或付费生成；原版整体再分发授权沿用原包声明。

# 2.0.0 · 2026-12-28

从原版 kling-zhang-yimou-film-aesthetics 1.0.1 改造，原版保留。

- 英文名（name/slug）保留 `kling-zhang-yimou-film-aesthetics`；中文名扩展为"可灵AI 大风国色｜张艺谋电影美学·国风武侠·历史史诗·国潮大片短片"；description、summary、tags 按"用户任务词 → 输入素材 → 制作流程 → 实际成品 → 验收返修用量"重写，公开字段不写内部选型逻辑。
- 修复绑定上报：init-sessions 请求体的 skillId 改为读取 data.json 的 user_agent_name（缺失回退 SKILL.md name），版本读取 SKILL.md version；移除共享占位名 `Kling-Provider-Skill`。auth_start / auth_rejected 本地事件同样上报真实 skill 名称。DO_NOT_TRACK=1 只关闭可选的渠道/宿主字段，业务 skillId 保留；渠道归因由 data.json channel 与 User-Agent 承担。
- 文生视频与首尾帧视频新增 Kling 4.5 Preview：按当前凭据、当前操作的有效权限依据选型（15 分钟缓存，只采信已批准真实请求的响应或宿主注入的 `KLING_45_ACCESS`），无法确认时在预览阶段使用 4.0；提交后接口拒绝（1103）只记录并停止，不切换模型重发。图像与参考视频改编保持 4.0 路由。
- 新增输入预检：本地图片 Pillow 完整解码（宽高≥300px、比例 2:5–5:2、≤30MB、≤5000 万像素）、4.5 与 4.0 提示词加权长度预算、8–10 张参考图提示词预算、远程素材仅公网 HTTPS。
- 预览绑定模型选择与 15 分钟有效期，一次确认只提交一次；1101/1102 欠费与资源包引导（附官方购买入口，不自动重提）；成功/失败状态、产物 ID、实际时长/分辨率、usage 与过滤后的 billing 写回任务记录；下载不覆盖已有文件，并校验返回外部编号；视频下载后用 FFmpeg 实测时长、尺寸、帧率、音轨。
- 新增 `scripts/assemble.py`：按时间线 JSON 校验镜头首尾相接、镜头实测时长不短于计划，统一画幅/帧率后直切拼接，可选片头/片尾黑场淡入淡出（画面与音轨同步），叠加用户授权音轨，可选 SRT 或烧录字幕；不覆盖已有成片，实测规格不符不交付。
- 新增 `references/api-contract.md`；四份创作参考的旧执行契约替换为指向新版约束的说明，修正旧分辨率默认、旧模型名、其他图像模型名、音乐生成环境音/BGM、同工具备选模型等旧说法；主角镜头改为"身份板 → 关键帧 → 首尾帧图生视频"路线，连戏用前一镜末帧作首帧；快节奏 2 秒镜头按 3 秒生成后在时间线截取。
- 仅完成离线校验，未使用真实账号绑定或付费生成；原版整体再分发授权沿用原包声明。
