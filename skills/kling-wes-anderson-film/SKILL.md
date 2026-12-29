---
name: kling-wes-anderson-film
slug: kling-wes-anderson-film
displayName: "可灵AI 韦斯安德森风对称短片｜对称构图·复古胶片短片·章节字幕卡·旁白配音"
version: 2.0.0
description: "用可灵AI把一句话、一个产品、一段回忆或一份品牌调性，做成韦斯·安德森式的对称复古短片。用户说做韦斯安德森风格短片、对称构图短片、复古胶片感短片、粉彩马卡龙配色短片、文艺风品牌短片、酒店大堂式构图、横平竖直正面镜头、章节体小故事、儿童绘本风旁白短片，或提到布达佩斯大饭店那种调色和构图时使用；适用于品牌宣传、新品发布、门店与酒店视频、节日限定、生日与纪念日、教学演示和社交媒体竖版短片。用户提供想讲的主题或故事、成片时长与画幅，可选提供 1–3 位角色照片、品牌色或参考图；按章节结构拆成标题卡与短镜头，先用可灵生成正面平视、居中轴对称的竖构图角色设定图与无人物粉彩场景图，再逐段写出对称构图提示词，用可灵视频模型生成 3–30 秒（部分模型最长 45 秒）的片段，可用可灵TTS配冷静克制的旁白，对指定的单人正面镜头可用官方对口型让角色按台词开口（单独预览确认、单独计费）。本地生成章节标题卡，用对称度与色板覆盖率自动验收每个镜头，按旁白时间线装配出完整 MP4，支持平台规格、字幕烧录、封面抽帧与叠标题，并汇总各段状态、用量、账单与人工验收结论成交付清单。提供可灵账号浏览器绑定、逐项预览与一次确认提交、原任务查单与下载、任务与用量账单记录、指定片段返修；也可只交付方案、分镜、提示词、标题卡文案与验收标准，不绑定、不收费。独立作曲、声线克隆、原生音乐音效与自动音画对齐不在能力范围。"
summary: "用可灵AI做韦斯安德森式对称复古短片：章节标题卡、色板与对称验收、旁白与对口型、平台成片。"
tags: ["可灵AI", "韦斯安德森", "对称构图", "复古胶片", "粉彩配色", "章节短片", "品牌短片", "旁白配音", "对口型", "视频生成", "github"]
permissions: ["env", "network", "shell"]
metadata: {"openclaw": {"requires": {"bins": ["python3", "node"]}, "primaryEnv": "KLING_API_KEY", "homepage": "https://klingai.com/document-api/"}, "distribution_channel": "github", "version": "2.0.0", "tags": "github"}
---
# 可灵AI 韦斯安德森风对称短片｜对称构图·复古胶片短片·章节字幕卡·旁白配音

## 定位与执行边界

保留原版韦斯安德森风格短片的目标、色板、对称构图、正面平视表演、场景家族、分镜节拍与验收要求，接入可灵账号、图像与视频生成、旁白配音、对口型、查单下载、标题卡、镜头验收与本地装配。只做方案、分镜或提示词时不登录、不访问生成接口、零生成。先读 [来源与授权](NOTICE.txt)。

本文件和 [可灵执行约束](references/kling-execution-policy.md)、[运行与续查](references/runtime.md) 优先于历史创作参考。参考中的旧平台参数（旧模型名、每段固定 5 秒、视频自带配乐、模型自仲裁口型等）不作为本版执行要求；接口字段与边界见 [官方接口契约复核](references/api-contract.md)。

## 适用任务

- **韦斯安德森风短片**：把一句话、一个产品、一段回忆做成有章节、有旁白、横平竖直的对称小片。
- **品牌与门店短片**：粉彩配色加品牌色，标题卡与统一色板贯穿全片，适合新品、门店、节日限定。
- **章节体小故事**：除导语外每 10–15 秒换一个场景，章节标题卡切换篇章，旁白推动叙事。
- **只要方案**：色板、角色设定、场景清单、分镜脚本、逐镜提示词、标题卡文案与 SRT，不生成也不收费。

## 工作流

1. **确认交付与规格**：确认用户要方案还是成片，想讲的主题或故事、旁白文案（用户原文为准，可协助润色但需用户确认）、成片时长（建议 30–90 秒）与画幅、平台规格（抖音/快手/视频号 9:16、小红书 3:4、B站 16:9）、角色方案（0–3 位）与调色板（内置 6 套粉彩色板或用户指定品牌色）。
2. **搭色板与场景家族**：固定全片主色、点缀色、纸卡色与字色；场景按韦斯式对称正面布景设计，每章一个主场景、风格统一但色彩有区分。见 [创作流程](references/creative-workflow.md) 与 [分镜设计](references/分镜设计.md)。
3. **建立角色与场景**：角色形象图用 `image --setting` 生成正面平视、居中轴对称的竖构图设定图作跨镜参考；环境背景图无人物、正面平视、左右对称、粉彩为主。角色与场景分开生成再合成镜头，避免每镜临时换人。
4. **拆分镜头与分镜**：按章节拆段，每段在所选模型时长范围内（3–30 秒，部分模型最长 45 秒）；除片头导语外，每章 10–15 秒一个场景单元。逐镜写清主体位置、机位、对称要素、动作与镜头运动（横移、升降、十字摇移等仍保持画面中轴对称）。样式方法见 [提示词写作](references/提示词写作.md) 与 [媒体生成](references/媒体生成.md)。
5. **生成章节标题卡**：用 `titlecard.py render` 本地生成章节标题卡（粉彩底、纸卡、色带、居中标题与左右等长细线），输出 PNG 加入时间线作为 `role: title` 的段落，按风格带 0.3 秒淡入淡出。
6. **先方案后付费**：逐项展示提示词、素材、模型、时长、画幅、分辨率、任务数、计费类型；单价未核实时标"待核价"。用户下一条明确同意后，才对同一命令追加 `--submit-approved <review_id>` 提交一次。预览 15 分钟内有效；账号、素材、提示词、模型或参数任一变化都要重新预览确认；不会在请求被拒后自动换模型重发。
7. **查单、下载与验收**：超时只查原任务，不换记录重发；下载到新文件名，不覆盖原片。成功记录保留任务号、模型、规格、接口实际返回的用量与账单（未返回时保持未知）。下载后核对实际时长、分辨率、帧率与音轨，用 `shotcheck.py` 测对称度与目标色板覆盖率作为客观参考，再由人工逐段验收角色一致性、文字可读性与画面质量，用 `studio.py accept` 记录通过或返修与备注。
8. **可选旁白与对口型**：旁白用 `tts.py tts` 合成为用户确认的文案（先预览后确认，单独计费）；单人对镜独白镜头可先 `lip-face` 识别人脸、再 `lip-sync` 用旁白或台词语音（2–60 秒、≤5MB）让角色开口，两步都单独预览、单独确认、单独计费，失败或拒绝不换参数重发。见 [接口契约复核](references/api-contract.md)。
9. **本地装配与交付**：用 `assemble.py build` 按时间线（镜头 mp4 + 标题卡 png + 已确认旁白/台词音轨）装配；可 `--preset` 选平台规格、`--burn-subtitles` 烧录字幕、`--cover-at` 抽帧出封面（可 `--cover-title` 叠标题）；成片、字幕与封面均不覆盖。最后用 `ledger.py build` 汇总任务台账成交付清单。见 [剪辑交付](references/剪辑交付.md)。

## 本地操作入口

以下为 Agent 操作入口，不要求用户运行命令。输入文件必须先真实创建；所有项目数据留在用户项目目录，不写入安装包。脚本依赖见 [运行与续查](references/runtime.md)。

- `python3 -B scripts/studio.py auth`：只读查看账号区域、凭证来源与 4.5 Preview 权限依据。
- `python3 -B scripts/studio.py bind`：浏览器绑定当前可灵账号。
- `python3 -B scripts/studio.py image --prompt-file ... [--reference 角色照.png] [--setting] --aspect-ratio 9:16 --state ...`：生成角色设定图、场景背景图或参考图（单张 2K）；`--setting` 追加韦斯风角色设定图要求，默认 9:16。
- `python3 -B scripts/studio.py text-video --prompt-file ... --duration 10 --aspect-ratio 16:9 --state ...`：文生视频镜头。
- `python3 -B scripts/studio.py animate --first 首帧.png [--last 尾帧.png] --prompt-file ... --duration 10 --state ...`：首尾帧图生视频镜头。
- `python3 -B scripts/studio.py remix --role base_video --source-url https://... --prompt-file ...`：参考视频改编（原片仅 HTTPS，`--reference` 至多一张，`--audio native|original`）。
- `python3 -B scripts/studio.py lip-face --state face.json --video-id <可灵视频id>`：对口型前置人脸识别（也接受 `--video-url https://...`）。
- `python3 -B scripts/studio.py lip-sync --state lip.json --face-state face.json --audio 旁白.m4a --audio-start 0 --audio-duration 6 [--insert-at 0] [--face-id 0]`：对口型任务，与视频生成分开计费。
- 以上收费命令默认只预览；用户确认后原命令追加 `--submit-approved <review_id>`；`--dry-run` 为纯本地预检。`cancel-review --state ...` 作废预览；`collect --state ... [--wait 60] [--output 新文件]` 查单下载；`accept --state ... --result pass|rework [--note ...]` 记录人工验收。
- `python3 -B scripts/tts.py tts --text-file ... --voice-id 合法可灵音色ID --language zh --speed 1 --state ...`：可灵 TTS 旁白配音，同样先预览后确认；`tts.py music` 必定拒绝。
- `python3 -B scripts/titlecard.py render --title "第一封信" --kicker "第一章" --subtitle "1932 · 布达佩斯" --palette rose --size 16:9 --output cards/ch01.png`：本地生成章节标题卡；`titlecard.py palettes` 列出 6 套内置色板。
- `python3 -B scripts/shotcheck.py check --image 帧.png --palette "#E7A6AB,#F9E9DA,#3F6B71" --symmetry-min 0.90`：本地测对称度与目标色覆盖率；`--video 段.mp4 --frames 3` 可对视频抽帧检测。
- `python3 -B scripts/assemble.py build --plan timeline.json --output 新短片.mp4 [--preset douyin|kuaishou|shipinhao|xiaohongshu|bilibili] [--burn-subtitles] [--cover-at 3.5 --cover-title 片名]`：本地装配成片、字幕与封面（时间线段落可为视频 mp4 或标题卡 png）。
- `python3 -B scripts/ledger.py build --dir 项目目录 --output 交付清单.md`：汇总任务台账（状态、实测规格、用量、账单、验收）。

## 依赖与实际能力

Python 3.9+；浏览器绑定需要 Node.js 18+；标题卡生成、画面验收与封面标题需要 Pillow；媒体验收、抽帧与装配需要 FFmpeg（或宿主预置 imageio-ffmpeg），见 `requirements.txt`。缺依赖时停止该环节并如实说明，不假称成功。生成走公开可灵 B 端接口，不调用其他生成服务代替。对口型使用可灵官方对口型接口，仅支持单人正脸、视频 2–60 秒、音频 2–60 秒且不超过 5MB，具体以官方返回为准。对称度与色板是客观参考值，不等于审美判断，最终是否采用由人工验收决定。本版仅完成离线校验，未用真实账号绑定、对口型或付费生成验证；实际效果以用户授权后的官方服务为准。
