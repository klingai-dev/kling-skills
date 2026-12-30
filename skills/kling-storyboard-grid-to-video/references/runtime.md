# B 端运行说明 · kling-storyboard-grid-to-video/2.1.0

## 1. 依赖和程序

Python3.9+；明确绑定时才需要Node.js18+；真实素材完整解码/拼接需预置FFmpeg，或可选requirements.txt里的imageio-ffmpeg。Pillow可选；未安装时PNG/JPEG走格式/尺寸/安全像素预检+FFmpeg完整解码。缺依赖暂停，不自动联网安装。需 FFmpeg 支持 libx264，烧录字幕还需 libass，opening.py 有音轨时还需 aac；sheet.py 的 fit 需 Pillow，check 不需要。**只声称FFmpeg完整解码，不声称ffprobe验收**。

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
| sheet.py | 整板当首帧的本地核对与补黑边（check/fit），不联网、不扣费。 |
| opening.py | 下载片段片头逐帧抽取、用户确认切点后按帧重编码裁剪与复验；不自动判断切点。 |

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
  "subtitles": [{"start": 0, "end": 3, "text": "月亮在水里碎了"}]
}
```

必填width/height（240–3840偶数像素）、segments（1–100段）、audio_mode；fps默认24，可24/25/30/50/60。段按顺序从0秒无间隙/重叠首尾相接；duration≥0.2秒；源片实际可用时长须足够，不慢放/补帧。只接受本地MP4/MOV/M4V非链接视频。

- silent：最终无音轨；clip：每段须有真实原音轨，不自动补静音；external：须`"audio":{"file":"legal_audio.wav","start":0}`，可用音频时长与成片相差≤0.25秒。silent/clip不接受外部audio，不自动混音/拉伸/对齐。
- 字幕为start/end/text数组，按时序、不重叠、≥0.2秒且在成片内。默认sidecar SRT；--burn-subtitles需libass，缺失暂停，不默默忽略。可同时--srt保留副本。
- --cover-at从最终成片抽真实PNG帧，不生成封面标题或标题卡。未接入转场/J-L cut/ducking/自动混音；未实现JSON字段直接拒绝。
- MP4/SRT/PNG均新建不覆盖；输入只允许file/pipe协议，不能借本地媒体清单访问网络。整片实测尺寸、fps、时长、音轨与方案一致才交付。多文件输出非跨文件事务，遇竞态可能已留下部分新文件；不删除或伪称整套完成，应检查已生成文件。
- 1920×1080/24fps是本地剪辑输出规格，不代表生成模型原始fps或原生更高清晰度。返回visual_qc/audio_qc=not_run。

### sheet.py（仅多宫格包）

- `check --plan FILE --id ID [--board PNG]`：只对 route=first_frame 的单元，核对整板比例与成片画幅一致（误差 ≤0.01）、宽高 300–4096、单格短边 ≥256；输出尺寸、issues、passed、visual_qc=not_run、generation_tasks=0。默认取该项 board，路径相对计划文件。
- `fit --input PNG --ratio RATIO --out NEW_PNG_OR_JPG`：需 Pillow；只在最外圈补黑边并居中，不裁剪、不拉伸、不加文字或标记；输出不得覆盖已有文件；画布超过 4096 像素或 839 万像素时等比缩小，不放大原图；透明区域铺黑。ratio 限 21:9/16:9/4:3/1:1/3:4/9:16。

### opening.py（三包通用）

- `inspect --input LOCAL_MP4 --out NEW_DIR [--frames 1–60，默认12]`：按原始顺序抽开头帧为 PNG，记录每帧 n/pts_time/sha256，写 frames.json；只读本地 MP4/MOV/M4V；不判断切点。
- `trim --input LOCAL_MP4 --inspect DIR --clean-frame N --confirmed-by TEXT --out NEW_MP4`：须用户确认切点并提供说明；N=0 拒绝（直接交原片）；抽帧范围须覆盖 0..N 每一帧；按帧 trim=start_frame=N、setpts 归零，libx264 重编码（非流拷贝），有音轨时 atrim 同步；复验通过才落盘，不通过不产出剪辑版；写 `<out>.opening.json` 与 `<out>.verify/`；输出不得覆盖已有文件。
- `verify --input ORIGINAL --trimmed NEW_MP4 --inspect DIR --clean-frame N --out NEW_DIR`：普通抽帧与 -ignore_editlist 1 两种方式各抽前 5 帧，与确认的干净帧比对（64×36 缩略平均像素差 ≤8.0/255）、无黑帧、时长容差、音轨同步（±0.25s）；不通过退出码 2。
- 三个命令只处理本地文件，不联网、不调用模型、generation_tasks=0；结论只代表像素近似与容器参数，visual_qc=not_run，不替代人工播放。

### 任务索引

`ledger.py --dir STATE_DIR --output NEW_MARKDOWN`：本地任务索引，列真实状态、文件、SHA256、usage和账单是否返回；不是注册/支付统计。

## 3. 执行命令示意（不是已付费回执）

```bash
python3 scripts/studio.py text-video --prompt-file project/S01.txt --state project/S01-state.json --dry-run
python3 scripts/studio.py image --prompt-file project/frame.txt --state project/frame-state.json --dry-run
python3 scripts/studio.py animate --prompt-file project/S02.txt --first project/first.png --state project/S02-state.json --dry-run
# ref.txt示例：每行分别为 @traveler 主体外观：… 与 @pond 场景层次：…
python3 scripts/studio.py reference-video --prompt-file project/ref.txt --reference project/traveler.png --reference-id traveler --reference-role 主体外观 --reference project/pond.png --reference-id pond --reference-role 场景层次 --state project/S03-state.json --dry-run
# 同一命令去掉--dry-run只产生本地review；完整展示后等下一条用户明确确认
python3 scripts/studio.py text-video --prompt-file project/S01.txt --state project/S01-state.json
# 宿主取得本次明确费用授权后才加--submit-approved 实际review_id
python3 scripts/studio.py collect --state project/S01-state.json --output project/S01-take01.mp4
python3 scripts/assemble.py build --plan project/timeline.json --output project/final-v1.mp4 --cover-at 1
python3 scripts/opening.py inspect --input project/G01-take01.mp4 --out project/G01-take01-opening
# 人工逐帧确认第一张干净帧后：
python3 scripts/opening.py trim --input project/G01-take01.mp4 --inspect project/G01-take01-opening --clean-frame 7 --confirmed-by "用户确认：第7帧起为干净全屏" --out project/G01-take01-clean.mp4
```

## 4. 预览、绑定与费用

--dry-run零网络、零账号查询、无credential snapshot、无设备身份/事件/review文件；普通预览只读本地凭据与区域，不联网、不绑定。预览须完整展示route/model/API base、prompt/hash、材料来源/职责/哈希种类/检查状态、settings/options、任务数、费用类型/未知金额或报价、账号指纹、有效期、precision声明和声音限制。

review有效期900秒，包身份/实际UA/DO_NOT_TRACK跟踪偏好、state路径、请求、素材、参数、区域、账号及来源、报价或白名单变化均失效。未绑定预览在绑定后必须重做。下一条用户明确批准本次完整请求及费用后才使用review_id；CLI字符串不是对话授权证据，宿主负责确认记录。先state原子落盘再一次POST；unknown原单恢复，不删state重发。

quote-file为当前route/model/region/resolution/视频prompt_mode匹配的有效JSON：currency=CNY/USD、unit=image/output_second、unit_price有限非负、source可追溯、quoted_at/expires_at为有效Unix秒。中文输出分别写人民币/美元、每张图片/每秒输出视频的单价和请求数量下的估算金额。没有有效报价则金额未知，不能说免费。TTS独立费用未知，实际计费单位未本轮核查。最终billing各现金/积分账户原样保留，不用估算或文件时长制造账单。

