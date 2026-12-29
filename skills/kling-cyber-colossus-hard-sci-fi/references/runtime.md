# B端执行运行说明 · 2.1.0

当前默认使用[双图制作流程](dual-reference.md)。先交付两图设计稿和分镜，制作时先取得并审核两张图，再逐镜使用同一对图。缺图暂停。《阴影共同体》采用 9 + 6 + 12 + 13 + 10 秒，其他等长方案仅作举例。


身份：`kling-cyber-colossus-hard-sci-fi/2.1.0`；channel：github。视频4.5 flat、图片独立Image4.0、可选独立TTS、真实本地拼接。2.1 双图测试为离线验收，接口依据沿用[原包复核记录](official-api-review.md)，未重新探测线上能力。

## 1. 依赖和程序

Python3.9+；明确绑定时才需要Node.js18+；真实素材完整解码/拼接需预置FFmpeg，或可选requirements.txt里的imageio-ffmpeg。Pillow可选；未安装时PNG/JPEG走格式/尺寸/安全像素预检+FFmpeg完整解码。缺依赖暂停，不自动联网安装。

| 程序 | 真实职责 |
|---|---|
| studio.py / contract.py | 三个独立视频入口与独立图片入口；最新flat payload；素材、字符预算与precision声明。 |
| review.py / pricing.py | 零远程预览、15分钟请求授权、可追溯报价估算；下一条用户确认。 |
| jobs.py / preflight.py | 原子state、一次锁、唯一外部编号、原单恢复、原始终态与usage/billing；实际输出时长另列。 |
| account.py / bind.mjs / shared/*.mjs | 当前身份、共享凭据、官方PKCE、渠道/DNT；auth事件仅本地stderr。 |
| download.py / media.py | 安全GET、有限重试、有验证器续传、防覆盖、2GB上限、完整解码与静音新副本。 |
| tts.py | 可选官方独立朗读、一次确认/POST、同步audios恢复；不接音乐/克隆/口型。 |
| ledger.py | 本地任务索引和人工声明，不自动创作验收。 |
| assemble.py | 本地真实MP4顺序拼接、silent/clip/external、SRT/烧录字幕、PNG抽帧封面。 |
| bridge.py | 显式绑定当前project/shot交接与原成功state，写新sidecar；核验哈希变化。 |

## 2. 真实CLI schema（主业务层据此对接）

所有命令均在Skill目录运行；JSON结果写stdout，诊断写stderr。没有隐式上传或批量生成命令。`--state`每个付费项独立新路径，不能是凭据文件/目录、符号链接、.lock或.review.json。区域由`KLING_REGION=cn/sg`或共享kling.env解析，不接受任意API域名；KLING_API_BASE仅支持官方北京/新加坡地址。

### studio.py

- `auth`：用户明确要求才联网只读查凭据；不会探测4.5/precision权限。
- `bind`：用户单独同意才执行官方浏览器PKCE设备绑定；不是生成授权。
- `image --prompt-file FILE --state FILE [--reference PNG_OR_HTTPS --reference-id ID --reference-role ROLE（每图一组三参数，可重复）] [--aspect-ratio RATIO] [--quote-file JSON] [--dry-run | --submit-approved REVIEW_ID]`：默认1:1，固定single/n1/2k；参考≤10，每图提示词逐行@id职责与CLI一致，无参考时不要求三参数。
- `text-video --prompt-file FILE --state FILE [VIDEO_OPTIONS] [--quote-file JSON] [--dry-run | --submit-approved REVIEW_ID]`。
- `animate --prompt-file FILE --first PNG_OR_HTTPS [--last PNG_OR_HTTPS] --state FILE [VIDEO_OPTIONS_WITHOUT_RATIO] [--quote-file JSON] [--dry-run | --submit-approved REVIEW_ID]`：单首帧合法，不能混refer，不送画幅。
- `reference-video --prompt-file FILE --reference FILE --reference-id ID --reference-role ROLE [重复三参数1–9组] --state FILE [VIDEO_OPTIONS] [--quote-file JSON] [--dry-run | --submit-approved REVIEW_ID]`：提示词逐行以@id开头、写对应职责，按传图顺序。
- `collect --state FILE [--output NEW_FILE] [--task-id ORIGINAL_ID] [--wait NONNEGATIVE_SECONDS]`：默认wait=0，仅查原单；task-id只用于核对/恢复原记录，不接受另一个任务。
- `cancel-review --state FILE`：只取消本地待确认预览，不取消远端任务。
- `accept --state FILE --result pass|rework --reviewer NAME [--note TEXT]`：pass须实际下载文件未变化、原成功终态、技术检查通过且人工备注非空。
- `mute --input LOCAL_VIDEO --output NEW_VIDEO`：严格本地去音轨新副本。

VIDEO_OPTIONS：`--duration INT`默认5、范围3–45；`--resolution 480p|1080p`默认1080p；`--prompt-mode director|precision`默认director；`--precision-whitelist-file JSON`用于precision声明；非animate可`--aspect-ratio`默认16:9，官方枚举见api-contract.md。没有sound、音乐、旧视频model_name/mode、remix或自动兜底参数。

### tts.py

`tts --text-file FILE --voice-id OFFICIAL_ID --state FILE [--language zh|en] [--speed 0.8–2.0] [--dry-run | --submit-approved REVIEW_ID]`；默认zh、speed=1.0，正文1–1000字符。`collect --state FILE [--output NEW_AUDIO]`只取已保存在原同步成功回执中的audios；unknown不虚构查询接口。`cancel-review --state FILE`仅取消本地预览。每个朗读项单独费用预览与确认。

### assemble.py

`build --plan LOCAL_JSON --output NEW_MP4 [--srt NEW_SRT] [--burn-subtitles] [--cover-at SECONDS] [--cover NEW_PNG]`。

真实时间线JSON：

```json
{
  "width": 1920, "height": 1080, "fps": 24,
  "audio_mode": "silent",
  "segments": [
    {"clip": "shot01.mp4", "at": 0, "duration": 5, "source_start": 0},
    {"clip": "shot02.mp4", "at": 5, "duration": 5, "source_start": 0}
  ],
  "subtitles": [{"start": 0, "end": 3, "text": "轨道结构穿过低云"}]
}
```

必填width/height（240–3840偶数像素）、segments（1–100段）、audio_mode；fps默认24，可24/25/30/50/60。段按顺序从0秒无间隙/重叠首尾相接；duration≥0.2秒；源片实际可用时长须足够，不慢放/补帧。只接受本地MP4/MOV/M4V非链接视频。

- silent：最终无音轨；clip：每段须有真实原音轨，不自动补静音；external：须`"audio":{"file":"legal_audio.wav","start":0}`，可用音频时长与成片相差≤0.25秒。silent/clip不接受外部audio，不自动混音/拉伸/对齐。
- 字幕为start/end/text数组，按时序、不重叠、≥0.2秒且在成片内。默认sidecar SRT；--burn-subtitles需libass，缺失暂停，不默默忽略。可同时--srt保留副本。
- --cover-at从最终成片抽真实PNG帧，不生成封面标题或标题卡。未接入转场/J-L cut/ducking/自动混音；未实现JSON字段直接拒绝。
- MP4/SRT/PNG均新建不覆盖；输入只允许file/pipe协议，不能借本地媒体清单访问网络。整片实测尺寸、fps、时长、音轨与方案一致才交付。多文件输出非跨文件事务，遇竞态可能已留下部分新文件；不删除或伪称整套完成，应检查已生成文件。
- 1920×1080/24fps是本地剪辑输出规格，不代表生成模型原始fps或原生更高清晰度。返回visual_qc/audio_qc=not_run。

### bridge.py 与 ledger.py

`bridge.py bind --project PROJECT_JSON --handoff EXECUTION_HANDOFF_JSON --shot-id ID --state ORIGINAL_STATE --output NEW_BINDING_JSON`；`bridge.py verify --binding BINDING_JSON`。

业务层导出的execution-handoff不是API请求。bridge要求当前project_id/project版本/shot版本、规划路线和duration匹配交接；将text_video→text-video、first_last_frame→animate、multi_reference→reference-video，对照实际prompt_sha256/settings、本地参考字节/id/职责、真实原task/external编号、原成功响应与已下载未变文件，再完整解码并写新sidecar。reuse_existing不伪装成远程state。bind与verify都检查code=0完整原响应中唯一id/external_id/succeeded状态对应state.task_id/external_task_id/状态，若有output_id还检查原视频输出对应；拒绝非空占位、错误封装、其他任务或重复候选。**不会提交、改project、改handoff或改state；只是显式关联，不自动赋予业务QC。** 此门禁只保证本地记录一致，backend_authenticity=not_verified；本地JSON仍可被伪造，不能把sidecar当官方认证。实际后台真实性须另外明确授权，用原账号/区域collect查原单，不自动联网。 sidecar绑定project/handoff/state/file完整SHA256，任意变化须重新核对并新建；verify还检查本地参考字节变化。

`ledger.py --dir STATE_DIR --output NEW_MARKDOWN`：本地任务索引，列真实状态、文件、SHA256、usage和账单是否返回；不是注册/支付统计。

## 3. 执行命令示意（不是已付费回执）

```bash
python3 scripts/studio.py text-video --prompt-file project/S01.txt --state project/S01-state.json --dry-run
python3 scripts/studio.py image --prompt-file project/frame.txt --state project/frame-state.json --dry-run
python3 scripts/studio.py animate --prompt-file project/S02.txt --first project/first.png --state project/S02-state.json --dry-run
# ref.txt示例：每行分别为 @giant 巨物外观：… 与 @city 城市尺度：…
python3 scripts/studio.py reference-video --prompt-file project/ref.txt --reference project/giant.png --reference-id giant --reference-role 巨物外观 --reference project/city.png --reference-id city --reference-role 城市尺度 --state project/S03-state.json --dry-run
# 同一命令去掉--dry-run只产生本地review；完整展示后等下一条用户明确确认
python3 scripts/studio.py text-video --prompt-file project/S01.txt --state project/S01-state.json
# 宿主取得本次明确费用授权后才加--submit-approved 实际review_id
python3 scripts/studio.py collect --state project/S01-state.json --output project/S01-take01.mp4
python3 scripts/bridge.py bind --project project/project.json --handoff project/export/execution-handoff.json --shot-id S01 --state project/S01-state.json --output project/S01-binding.json
python3 scripts/bridge.py verify --binding project/S01-binding.json
python3 scripts/assemble.py build --plan project/timeline.json --output project/final-v1.mp4 --cover-at 1
```

## 4. 预览、绑定与费用

--dry-run零网络、零账号查询、无credential snapshot、无设备身份/事件/review文件；普通预览只读本地凭据与区域，不联网、不绑定。预览须完整展示route/model/API base、prompt/hash、材料来源/职责/哈希种类/检查状态、settings/options、任务数、费用类型/未知金额或报价、账号指纹、有效期、precision声明和声音限制。

review有效期900秒，包身份/实际UA/来源开关、state路径、请求、素材、参数、区域、账号及来源、报价或白名单变化均失效。未绑定预览在绑定后必须重做。下一条用户明确批准本次完整请求及费用后才使用review_id；CLI字符串不是对话授权证据，宿主负责确认记录。先state原子落盘再一次POST；unknown原单恢复，不删state重发。

quote-file为当前route/model/region/resolution/视频prompt_mode匹配的有效JSON：currency=CNY/USD、unit=image/output_second、unit_price有限非负、source可追溯、quoted_at/expires_at为有效Unix秒。中文输出分别写人民币/美元、每张图片/每秒输出视频的单价和请求数量下的估算金额。没有有效报价则金额未知，不能说免费。TTS独立费用未知，实际计费单位未本轮核查。最终billing各现金/积分账户原样保留，不用估算或文件时长制造账单。

## 5. 业务状态与人工QC不得自动互通

业务project/shot、handoff、生成state、绑定sidecar、人工QC与时间线分别保存。只导出方案就是未执行；没有state、dry_run/awaiting_confirmation、rejected/unknown/not_yet_visible不能写成功媒体或passed。submitted/processing是原单处理中；succeeded是远端生成终态，不是人工验收。failed保留原失败和用量，不自动重试。cancel-review不是远端取消。

bridge通过后，用户/宿主仍须独立核对当前镜头与实际媒体，把真实path/hash/task_id写入业务计划新版本，并由业务QC表记录尺度参照、结构连续、光向/反射、城市层级、多机位/宏观回归、片头残板和实际听检；改版后的绑定需重建。不把state.qc的简要声明当完整业务QC。静音/拼接后新文件哈希变化，旧镜头QC不能直接沿用。

## 6. 复用来源与交付边界

逐读后复用今日最新POV底座的全部执行程序及四份运行参考，但只保留通用B端机制，不继承POV创作词/机位/专用workflow。account/studio/review/ledger/tts/shared auth已定向适配科幻身份与检查；contract强制每图逐行职责；review绑定UA/DNT；preflight强化异常时长与真实用量保存；device限制官方生产域名及固定端点。新增assemble精简借鉴李安短片底座，不复制其preset/标题/音乐/口型业务；新增bridge为科幻project/shot显式关联。

原1212包与复用底座均只读；LICENSE/NOTICE由主会话保留与登记。发布scripts只有成品程序，无测试、缓存、state、账号、设备ID或真实媒体。完整离线验收数量、日志、素材与哈希见改造根目录《执行核心离线验收.md》；原101项与新增13项实际workflow集成/回执一致性测试单列，不重复累加。新增集成使用真实storyboard.py export的三份50秒project、15次studio CLI dry-run及每路线首镜Mock原单+真实本地FFmpeg桥接，不手造handoff。它区分Mock、真实本地FFmpeg与未联调，不把本地日志当官方后台数据。
