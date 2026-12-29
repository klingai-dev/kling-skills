# 现实主义短片运行与交付

适用`kling-jia-zhangke-style-short` 2.1.0。Python 3.9+标准库执行预览、状态机与生成；首次浏览器绑定需Node.js 18+。本地图片完整解码用预置Pillow或FFmpeg；验收、裁音、装配与封面抽帧需FFmpeg（或预置imageio-ffmpeg），封面叠字另需Pillow/中文字体。见requirements.txt，运行时不自动安装。**安装包只存执行代码，素材、提示词、任务记录和版本成片放用户项目。**

```bash
# SKILL_DIR为本技能安装目录，PROJECT_DIR为用户已确认的项目目录
STUDIO="$SKILL_DIR/scripts/studio.py"
TTS="$SKILL_DIR/scripts/tts.py"
ASSEMBLE="$SKILL_DIR/scripts/assemble.py"
LEDGER="$SKILL_DIR/scripts/ledger.py"
cd "$PROJECT_DIR"
python3 "$STUDIO" --help
python3 "$TTS" --help
python3 "$ASSEMBLE" build --help
python3 "$LEDGER" build --help
```

## 账户、绑定与来源

写稿/分析不探测账号。仅用户明确要执行生成、绑定或查单时处理账号；已有有效可灵凭据跨图片、视频、TTS复用，缺失/失效才在官方浏览器页面绑定。不在聊天收密钥，不打包凭据。

```bash
python3 "$STUDIO" auth  # 服务端只读凭据检查，不是离线命令；不是4.5权限证明
python3 "$STUDIO" bind  # 只有用户明确同意绑定时运行
```

宿主可注入KLING_API_KEY，或使用`~/.config/kling/.credentials`/KLING_STORAGE_ROOT；区域KLING_REGION=cn|sg须与账号一致。KLING_API_BASE仅允许相应生产域名。默认4.5只北京区，sg暂停，不跨区/自动降级。

绑定skillId实际来自data.json.user_agent_name，缺失取SKILL.md name，脚本最后fallback是`kling-jia-zhangke-style-short`；skillVersion从SKILL.md读取为2.1.0。UA包含真实name/version及固定枚举host/channel。默认不发送绑定体distributionChannel/callingPlatform；KLING_REPORT_SOURCE=1|true|on|yes可启用。DO_NOT_TRACK=1|true|yes优先关闭可选来源与UA尾部，不移除skillId/skillVersion。PKCE、官方授权页校验、无重定向、凭证私密落盘保留。

auth_*仅本地stderr；receipt保存身份、route/model、状态与过滤用量账单，不保存明文密钥，仅凭据哈希。签名素材/结果URL分享前脱敏。没有新增独立远程遥测服务；绑定字段接收、UA归因与埋点入库未验证。

## 具体预览→下一条确认→一次提交

每项生成默认本地预览，完整展示提示词、素材标识、参数、区域、实际路由/模型、任务数、费用类型与review_id；`--dry-run`不联网、不保存确认编号。远程URL预览不做DNS/下载，不等于规格与公网可读性已核实。

1. 先展示每项完整预览，统计本轮图片/视频/TTS/可选口型任务数。
2. 等用户**下一条回复**明确确认这些具体任务；unknown权限风险必须同时展示。已知denied直接停止。
3. 原命令、原输入追加`--submit-approved 实际review_id`，每项一次；15分钟超时、输入/素材内容/模型/区域/账号/凭据来源变化都重新预览。未绑定预览后首次绑定使旧确认失效。
4. state与review均加锁；已有提交记录只查原单。不明提交不能用新state绕过防重；返修必须先核对原单、明确另开版本并重新确认。

```bash
python3 "$STUDIO" image --prompt-file prompts/person01.txt --reference assets/person-approved.png \
  --aspect-ratio 16:9 --state jobs/person01-v1.json
python3 "$STUDIO" image --prompt-file prompts/street01.txt --aspect-ratio 16:9 \
  --state jobs/street01-v1.json
python3 "$STUDIO" text-video --prompt-file prompts/shot01.txt --duration 12 --aspect-ratio 16:9 \
  --state jobs/shot01-v1.json
python3 "$STUDIO" animate --first frames/shot02-start.png --last frames/shot02-end.png \
  --prompt-file prompts/shot02.txt --duration 8 --state jobs/shot02-v1.json
# 用户确认shot01上述具体预览后：原命令与输入不变，替换为真实编号
python3 "$STUDIO" text-video --prompt-file prompts/shot01.txt --duration 12 --aspect-ratio 16:9 \
  --state jobs/shot01-v1.json --submit-approved 实际review_id
python3 "$STUDIO" cancel-review --state jobs/shot02-v1.json
```

这些是独立示例，不代表一次授权包含全部任务。text-video/animate默认4.5、1080p、director、3–45整数秒，默认5秒。首尾帧跟随首帧构图，不能仅尾帧。只有用户明确选择时追加`--model 4.0`：3–30整数秒、默认5秒、文生默认16:9；不支持auto。图像固定4.0单张2k。本Skill人物参考用真实低信息场景，不默认使用通用--setting纯色背景参数，不机械制作三视图。

```bash
# 独立4.0参考视频改编；用户须另行确认素材权利与声音选择
python3 "$STUDIO" remix --role base_video --source-url "$APPROVED_VIDEO_URL" \
  --audio original --reference assets/person-approved.png --prompt-file prompts/remix01.txt \
  --state jobs/remix01-v1.json
```

remix仅1段公网HTTPS原片、至多1参考图，audio=native是匹配自然声、original是保留原声，都不是静音、逐字对白或声线克隆。提示词引用@ref1/@ref2、@start/@end、@source按实际传入顺序；不要将没有传入的素材说成已参考。

## 现实主义声音路线

默认创作路线优先观察环境与人物停顿；声音方案必须先明确：可灵自然声、已获授权原声、单独TTS旁白或用户确认的完整混音。不要把“真实生活感”说成实地记录，也不承诺生成准确方言、广播原文或某人的声线。

```bash
python3 "$TTS" tts --text-file prompts/narration01.txt --voice-id 合法可灵音色ID \
  --language zh --speed 1 --state jobs/voice01-v1.json
python3 "$TTS" collect --state jobs/voice01-v1.json --output audio/voice01-v1.mp3
python3 "$TTS" cancel-review --state jobs/voice01-v1.json
python3 "$TTS" music  # 必定拒绝，不联网
```

TTS为zh/en、1–1000字符、速度0.8–2.0。脚本只能校验音色ID结构，**不能离线确认该ID官方可用**；真实音色须另外核实。正文/音色/参数变更使确认失效，独立15分钟确认、一次POST。响应不明保留原记录，在原账户区域人工核对，不猜异步查单URL。

可选lipsync代码已保留，本主题默认不用。仅用户明确要求时，官方两步单人处理各自预览/确认/计费，不是原生对白或音色克隆，本轮未真实联调：

```bash
python3 "$STUDIO" lip-face --video-id 已核实可灵视频ID --state jobs/face01-v1.json
python3 "$STUDIO" lip-sync --face-state jobs/face01-v1.json --audio audio/voice01-v1.mp3 \
  --audio-start 0 --audio-duration 4 --insert-at 1 --face-id 0 \
  --volume 1 --original-volume 1 --state jobs/lip01-v1.json
```

第一步video-id/video-url二选一，返回face_ready/face_none；只保存编号/覆盖区间，不落盘人脸图。第二步与原账号/区域一致、仅1人，音频裁剪2–60秒、≤5MB、插入与人脸区间重合≥2秒，音量0–2。裁音实际偏差>0.2秒/超限则not_submitted；不调用生成。face记录不查单、不accept。

## 原单续查、下载与人工验收

```bash
python3 "$STUDIO" collect --state jobs/shot01-v1.json --wait 60 --output media/shot01-v1.mp4
python3 "$STUDIO" collect --state jobs/person01-v1.json --output media/person01-v1.png
python3 "$STUDIO" collect --state jobs/shot01-v1.json --task-id 控制台核实的原任务号
python3 "$STUDIO" accept --state jobs/shot01-v1.json --result pass \
  --note "人工核对人物连续性、故事空间、时代表征、长镜头运动与环境声"
python3 "$STUDIO" accept --state jobs/shot02-v1.json --result rework --note "街道时代标识冲突，原单核对后另开版本"
python3 "$LEDGER" build --dir jobs --output final/现实主义短片交付清单-v1.md
```

POST前保存submission_unknown/external_task_id；submitted/processing/not_yet_visible/submission_unknown均续查原state，不重复生成。按external_task_ids续查必须校验外部编号；--task-id也须核实原编号/媒体类型。下载GET公网DNS/每次重定向校验、不带Authorization、≤2GB、原子不覆盖；失败继续原单取文件。视频完整解码记录宽高/fps/时长/音轨/哈希。

usage.output_duration是计费时长，不替代媒体measured。账单仅过滤服务端已返字段，未知不推金额；成功/失败均保存身份/route/model。1101/1102引导[官方套餐入口](https://klingai.com/dev/pricing)，1103暂停核对权限，1301内容安全、1305IP白名单，均不自动换模型/重提。未核实单价。

只有succeeded可accept；pass须实际下载文件存在；备注≤500字，验收历史追加，无自动导演风格/艺术评分。ledger忽略review及lip-face记录，新清单不覆盖。

## 本地装配：明确保声或静音

仅真实本地视频镜头，宽高240–3840偶数、fps=24/25/30/50/60。按at从0连续拼接、不重叠，source_start裁取源镜头，不慢放/补帧。镜头可用时长须实测足够。

```json
{
  "width": 1920, "height": 1080, "fps": 24,
  "audio_mode": "clip",
  "segments": [
    {"clip": "media/shot01-v1.mp4", "at": 0, "source_start": 0, "duration": 12},
    {"clip": "media/shot02-v1.mp4", "at": 12, "duration": 8}
  ],
  "subtitles": [{"start": 2, "end": 4, "text": "用户确认的原文"}],
  "fade_in": 0, "fade_out": 0
}
```

- `clip`保留每段镜头原声并同步裁切；每段必须有音轨，缺声就停止，不补静音，不接外部audio。现实主义保声需用户先确认素材声音可用。
- `silent`丢弃原声、无音轨；无audio时脚本默认此路线，**必须主动说明，不可误称保留环境声**。
- `external`丢弃原声，使用用户认可的完整本地混音/合法音轨；必须提供`audio: {"file": "audio/approved-mix.m4a", "start": 0}`。可用音轨与时间线差≤0.25秒，不拉伸/补静音/自动混合/截短过长音轨。

本Skill默认不加字幕，以上JSON里的subtitles仅作用户明确要求后的字段示例，通常应删除。字幕每条≥0.2秒、≤200字符、在时长内、不重叠，默认新SRT外挂；burn需libass。可抽帧封面，叠字需Pillow/中文字体。fade_in/fade_out各0–5秒且≤总长一半，作用整片画面与选定声音，不是镜间转场；纪实长镜头默认无fade。新MP4/SRT/PNG不得与既有文件或输入冲突，输出还须实测验收。

```bash
python3 "$ASSEMBLE" build --plan timeline.json --output final/realist-short-v1.mp4
python3 "$ASSEMBLE" build --plan timeline.json --output final/realist-short-sub-v1.mp4 --burn-subtitles
python3 "$ASSEMBLE" build --plan timeline.json --output final/realist-short-cover-v1.mp4 \
  --preset film-landscape --cover-at 3.5 --cover-title "换班之前"
```

film-landscape=1920×1080/24fps，film-vertical=1080×1920/24fps。本地导出不代表上传/发布。

**未实现**J/L cut、ducking/sidechain、分轨/自动混音、逐音轨时间线、自动音画对齐、交叉转场、自动台词口型、章节标题卡与风格色板评分；计划包含j_cut/l_cut/ducking/crossfade会拒绝，不静默忽略。复杂声画剪辑需另用真实本地工具、经用户认可后提供完整混音。本轮真实权限/生成/声音/归因入库未测，详见[接口契约](api-contract.md)。
