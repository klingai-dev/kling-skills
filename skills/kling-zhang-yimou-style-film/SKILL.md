---
name: kling-zhang-yimou-style-film
slug: kling-zhang-yimou-style-film
displayName: 可灵AI国风电影短片｜张艺谋电影美学·武侠·历史史诗·国潮大片
version: 2.1.0
description: >-
  用可灵AI把一句故事、一段小说或一张人物参考图，做成张艺谋电影美学风格的国风短片。用户说做国风短片、武侠短片、古装短片、国风电影感视频、国潮品牌大片，或想用英雄红 / 影墨黑 / 竹林绿 / 大漠黄这类配色、张艺谋电影美学、东方美学、极致主色调、仪式感长镜头、升格慢动作、对称构图、狂风暴雨飞雪风沙时使用，也适合历史史诗短片、武侠短片、非遗与文旅宣传片、东方品牌大片，或想解决 AI 画面廉价、角色跨镜换脸、光影没有质感的问题。用户提供一句话灵感、一段小说或剧本、人物或场景参考图，选主色调、节奏（慢 / 中 / 快，默认慢）与总时长（默认 30 秒），可只做方案。流程：锁定全局参数 → 剧本或小说拆成镜头节拍 → 设计角色与场景关键元素，生成 16:9 身份板与正 / 侧 / 背三视图 → 写分镜与逐镜中英提示词（含生理细节微表情、光影与色彩统治力）→ 按分镜生成 3–45 秒视频镜头，主角镜头引用身份板或关键帧保持跨镜一致 → 可选用可灵TTS做旁白 / 台词配音，需要人物开口时走官方对口型 → 本地按时间线直切装配，支持黑场淡入淡出、电影横屏 / 银幕宽屏 / 竖屏规格输出、抽帧出封面并叠标题、台词字幕 → 汇总验收台账。交付身份板、分镜与逐镜提示词、成片、封面、交付清单与用量账单；每次付费生成单独确认，只要方案时不绑定、不收费。独立作曲与声效生成、声线克隆、原生对白不在能力范围，需依托用户授权音轨或文字配音。
summary: 用可灵AI把故事或小说做成国风电影短片：身份板、三视图、逐镜提示词、镜头生成、对口型、封面与交付清单。
tags: [可灵AI, 张艺谋电影美学, 国风短片, 武侠短片, 古装短片, 历史史诗, 国潮大片, 国风电影感, 东方美学, AI短片, 视频生成, 图生视频]
permissions: [env, network, shell]
metadata:
  openclaw:
    requires:
      bins: [python3, node]
    primaryEnv: KLING_API_KEY
    homepage: https://klingai.com/document-api/
---
# 可灵AI国风电影短片｜张艺谋电影美学·武侠·历史史诗·国潮大片

## 定位与执行边界

保留原版「大风国色」的目标：以张艺谋电影的极致色彩美学与视觉仪式感，用关键元素身份板锁住人物与场景，逐镜写出构图、大自然媒介、光影和生理细节微表情；新增可灵账号绑定、生成、查单、下载、验收台账与本地成片装配。只做方案、分镜或提示词时不登录、不访问生成接口、零生成。先读 [来源与授权](NOTICE.txt)。

本文件和 [可灵执行约束](references/kling-execution-policy.md)、[运行与续查](references/runtime.md) 优先于历史创作参考；参考里提到的旧平台参数、旧模型名与未接入能力不作为本版执行要求，一律以本文件、执行约束和 [官方接口契约复核](references/api-contract.md) 为准。

## 适用任务

- **国风 / 武侠 / 历史史诗短片**：一句话灵感、一段小说或剧本 → 镜头节拍 → 角色与场景身份板 → 分镜 → 镜头生成 → 本地成片。
- **国潮品牌大片**：产品或品牌人物进入张艺谋式色彩与仪式感画面，保持产品与人物事实不变。
- **一致性修复**：已有角色照片或场景图时，先建身份板或三视图再逐镜引用，减少跨镜换脸与色彩漂移。
- **只要方案**：全局参数 spec、关键元素清单、身份板与三视图提示词、分镜列表、逐镜提示词、字幕时间轴与剪辑计划，不生成也不收费。

## 工作流

1. **锁定全局参数**：确认核心创意（一句话灵感、小说或剧本选段）、主色调（英雄红 / 影墨黑 / 竹林绿 / 大漠黄）、节奏（慢 / 中 / 快，默认慢）、运镜倾向（仪式化静止 / 升格慢动作 / 混合，默认混合）、总时长（默认 30 秒）与是否有参考图；展示 spec 摘要，等用户确认。
2. **剧本 / 小说拆镜头**：用户给的是小说或剧本时，先拆成 3–8 个可拍镜头节拍并对应回原文句子，不添新角色、新结局或新台词；建立角色、场景、道具、载具关键元素，写分镜列表（场景引用、故事节拍、景别构图、镜头运动、大自然媒介、光影、微表情）与连戏分组；镜头时长按节奏规划，落在 3–45 秒。见 [创作流程](references/creative-workflow.md) 与 [提示词写作](references/提示词写作.md)。
3. **生成并确认身份板**：角色身份板 16:9 纯白背景、不对称留白；场景身份板 16:9 主色调呼应纯色背景；跨镜服饰和身形容易漂移时先加 `--turnaround` 出正 / 侧 / 背三视图设定图；用户上传参考图时作为图像参考传入。所有被镜头引用的关键元素都有确认过的身份板后，才进入镜头生成。
4. **先方案后付费**：逐项展示提示词、参考图、模型、时长、画幅、分辨率、任务数、计费类型；单价未核实时标"待核价"。用户下一条明确同意后，才对同一命令追加 `--submit-approved <review_id>` 提交一次。预览 15 分钟内有效；账号、素材、提示词、模型或参数任一变化都要重新预览确认；请求被拒后不会自动换模型重发。
5. **逐镜生成**：主角镜头必须引用身份板——用身份板或其确认过的关键帧作首帧做首尾帧图生视频，或用参考视频改编传一张外观参考；不做无参考的主角纯文生视频。空镜、环境镜可用文生视频。见 [媒体生成](references/媒体生成.md)。
6. **查单、下载与验收**：超时只查原任务，不换记录重发；下载到新文件名，不覆盖原片。记录任务号、模型、规格与接口实际返回的用量和账单（未返回时保持未知）。逐镜人工验收人物一致性、主色调统治力、大自然媒介可见度和光影质感，并用 `studio.py accept` 把通过或返修与备注写回该镜记录；不合格只记问题、等用户决定。
7. **可选配音与对口型（单独计费）**：本风格默认无旁白。用户要旁白或角色台词时用可灵 TTS 合成；要让某个已生成的单人正脸镜头按台词开口，先 `lip-face` 识别人脸，再 `lip-sync` 同步该段已授权音频，两步各自预览、各自确认、单独计费，不自动重试。见 [运行与续查](references/runtime.md)。
8. **返修与成片**：只重做用户指定的镜头，新建 state 与文件名再预览确认，保留旧版本；用 `scripts/assemble.py` 按时间线直切拼接，可加片头黑场淡入、片尾淡出（画面与音轨同步），`--preset` 选电影横屏 1920×1080@24 / 银幕宽屏 2160×1080@24 / 竖屏 1080×1920 等规格，叠加用户授权的环境音 / 配乐或确认过的 TTS，需要时用 `--lrc` 导入带时间码台词生成字幕或 `--burn-subtitles` 烧录，`--cover-at` 抽帧出封面、`--cover-title` 叠标题；最后用 `scripts/ledger.py build` 汇总各镜状态、模型、实测规格、用量、账单与验收结论成交付清单。见 [剪辑交付](references/剪辑交付.md)。

## 本地操作入口

以下为 Agent 操作入口，不要求用户运行命令。输入文件必须先真实创建；所有项目数据留在用户项目目录，不写入安装包。脚本依赖见 [运行与续查](references/runtime.md)。

- `python3 -B scripts/studio.py auth`：只读查看账号区域、凭证来源与 4.5 Preview 权限依据。
- `python3 -B scripts/studio.py bind`：浏览器绑定当前可灵账号。
- `python3 -B scripts/studio.py image --prompt-file ... --aspect-ratio 16:9 --state ...`：生成角色或场景身份板（单张 2K，可加 `--reference` 传人物、服装或场景参考图，`--turnaround` 追加正 / 侧 / 背三视图设定）。
- `python3 -B scripts/studio.py animate --first 首帧.png [--last 尾帧.png] --prompt-file ... --duration 10 --state ...`：首尾帧图生视频，主角镜头首选；画幅跟随 16:9 首帧。
- `python3 -B scripts/studio.py text-video --prompt-file ... --duration 8 --aspect-ratio 16:9 --state ...`：文生视频，用于空镜与环境镜。
- `python3 -B scripts/studio.py remix --role feature_video --source-url https://... --reference 身份板.png --prompt-file ...`：参考视频改编（原片仅 HTTPS，`--reference` 至多一张，`--audio native|original`）。
- `python3 -B scripts/studio.py lip-face --state face.json --video-id <可灵视频id>`、`lip-sync --state lip.json --face-state face.json --audio 台词.m4a --audio-start 0 --audio-duration 6`：官方对口型两步，各自预览确认、单独计费。
- 以上生成命令默认只预览；用户确认后原命令追加 `--submit-approved <review_id>`；`--dry-run` 为纯本地预检。`cancel-review --state ...` 作废预览；`collect --state ... [--wait 60] [--output 新文件]` 查单下载；`accept --state ... --result pass|rework [--note ...]` 记录人工验收。
- `python3 -B scripts/tts.py tts --text-file ... --voice-id 合法可灵音色ID --language zh --speed 1 --state ...`：可灵 TTS 旁白 / 台词配音，同样先预览后确认；`tts.py music` 必定拒绝。
- `python3 -B scripts/lyrics.py --lrc 台词.lrc [--total 30]`：解析用户自备的带时间码字幕文件（纯本地）。
- `python3 -B scripts/assemble.py build --plan timeline.json --output 新成片.mp4 [--preset cinema|widescreen|vertical|douyin|kuaishou|shipinhao|xiaohongshu|bilibili] [--lrc 台词.lrc] [--burn-subtitles] [--cover-at 3.5 --cover-title 片名]`：本地直切拼接、黑场淡入淡出、叠加用户授权音轨、字幕、输出规格与封面。
- `python3 -B scripts/ledger.py build --dir 项目目录 --output 交付清单.md`：汇总镜头验收与交付台账。

## 依赖与实际能力

Python 3.9+；浏览器绑定需要 Node.js 18+；本地图片完整解码与封面标题需要 Pillow；媒体验收、封面抽帧与装配需要 FFmpeg（或宿主预置 imageio-ffmpeg），见 `requirements.txt`。缺依赖时停止该环节并如实说明，不假称成功。生成走公开可灵 B 端接口，不调用其他生成服务代替。对口型使用可灵官方接口，仅支持单人正脸、视频 720p / 1080p 且 2–60 秒、音频 2–60 秒且不超过 5MB，以官方返回为准。本版仅完成离线校验，未用真实账号绑定、对口型或付费生成验证；实际效果以用户授权后的官方服务为准，不保证与原平台模型效果等同。
