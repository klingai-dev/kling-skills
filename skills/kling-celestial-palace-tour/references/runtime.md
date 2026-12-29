# B 端执行运行说明 · 2.1.0

身份`kling-celestial-palace-tour/2.1.0`，channel=github。三个4.5 Preview视频入口、独立Image 4.0、可选独立TTS、本地装配和可选的通用project/shot关联。字段见[接口契约](api-contract.md)，授权与埋点见[来源说明](tracking.md)。本说明列出执行器能力，不是付费生成或后台归因证明。

## 1. 依赖与19个执行文件

Python3.9+；用户明确绑定才需要Node18+；本地完整解码/装配需预置FFmpeg。Pillow与imageio-ffmpeg为可选，脚本不自动安装。Pillow缺失时PNG/JPEG经格式/尺寸/安全像素预检及FFmpeg完整解码。缺工具暂停。媒体检查使用FFmpeg完整解码，不依赖ffprobe。

| 文件 | 职责 |
|---|---|
| studio.py、contract.py | 独立image/text-video/animate/reference-video，flat字段、参数/素材/预算与precision声明 |
| review.py、pricing.py | 零远程预览、15分钟请求级授权、有效报价估算；下一条用户明确确认 |
| jobs.py、preflight.py | 一次锁、完整实际请求、原始回执/用量/账单持久化与原单恢复 |
| account.py、bind.mjs、shared/auth.mjs、shared/device.mjs | 真实身份、共享凭据、官方PKCE设备授权 |
| shared/source.mjs、shared/events.mjs | UA/channel/DNT、固定安全本地auth事件，无自建event endpoint |
| api_errors.py | 明确拒绝/余额异常的固定指导，不输出远端原错误正文 |
| download.py、media.py | 安全GET/有限重试/验证器续传、防覆盖/2 GiB上限、完整解码与本地静音副本 |
| tts.py | 独立朗读，一次review/POST，完整同步请求和回执落盘，不造TTS查单路由 |
| assemble.py | 本地真实片段顺序拼接、silent/clip/external、SRT/烧录字幕、PNG抽帧封面 |
| bridge.py、ledger.py | 显式新sidecar绑定当前project/shot；本地任务索引/人工声明，不自动业务QC |

## 2. CLI schema

示例在Skill目录调用；实际建议在项目目录用脚本绝对路径执行，项目素材、预览与state保存在包外。Python业务命令输出JSON，诊断走stderr；绑定另有浏览器提示。没有隐式上传或批量生成。每项付费请求独立新state，不能指向.credentials/identity.json/kling.env、授权目录、链接、.lock或.review.json。

仅本机配置凭据：优先KLING_API_KEY，其次读取KLING_STORAGE_ROOT（默认~/.config/kling）下.credentials的default配置。区域由KLING_REGION=cn/sg或共享kling.env解析；KLING_API_BASE仅官方北京/新加坡生产域名，区域必须一致，不接受任意API域名。

### studio.py

- `auth`：仅用户明确要求才联网只读检查凭据，不探测4.5/precision权限。
- `bind`：仅用户单独明确同意才官方PKCE绑定，不代表生成授权。
- `image --prompt-file FILE --state FILE [--reference PNG_OR_HTTPS --reference-id ID --reference-role ROLE（每图一组，可重复）] [--aspect-ratio RATIO] [--quote-file JSON] [--dry-run | --submit-approved REVIEW_ID]`。默认1:1，固定single/n1/2k，≤10参考；提示词按顺序逐行@id职责。无参考不要求id/role。
- `text-video --prompt-file FILE --state FILE [VIDEO_OPTIONS] [--quote-file JSON] [--dry-run | --submit-approved REVIEW_ID]`。
- `animate --prompt-file FILE --first PNG_OR_HTTPS [--last PNG_OR_HTTPS] --state FILE [VIDEO_OPTIONS_WITHOUT_RATIO] [--quote-file JSON] [--dry-run | --submit-approved REVIEW_ID]`。单首帧合法，不混refer、不发画幅。
- `reference-video --prompt-file FILE --reference FILE --reference-id ID --reference-role ROLE [重复1–9组] --state FILE [VIDEO_OPTIONS] [--quote-file JSON] [--dry-run | --submit-approved REVIEW_ID]`。提示词逐行以@id开头、每行只标一个id并写职责，按传图顺序。
- `collect --state FILE [--output NEW_FILE] [--task-id ORIGINAL_ID] [--wait NONNEGATIVE_SECONDS]`。wait默认0，只原GET/tasks查单；task-id不能替换成另一个任务。
- `cancel-review --state FILE`仅取消本地预览，不取消远端任务。
- `accept --state FILE --result pass|rework --reviewer NAME [--note TEXT]`。pass须原成功、实际未变下载文件、技术检查通过、实际人工验收者及非空备注。
- `mute --input LOCAL_VIDEO --output NEW_MP4_OR_MOV_OR_M4V`。严格本地去全部音轨，不覆盖/写授权目录。

VIDEO_OPTIONS：duration整数3–45默认5；resolution=480p/1080p默认1080p；prompt-mode=director/precision默认director；非animate的aspect-ratio默认16:9。precision须 `--precision-whitelist-file FILE` 有效企业白名单声明文件及本次单独确认；声明不代表权限已实测。没有sound、旧model_name/mode、remix、自动fallback。

### tts.py

`tts --text-file FILE --voice-id OFFICIAL_ID --state FILE [--language zh|en] [--speed 0.8–2.0] [--dry-run | --submit-approved REVIEW_ID]`，默认zh/1.0，1–1000字符。`collect --state FILE [--output NEW_AUDIO]`只从原同步成功audios回执取回；unknown控制台核对，不虚构查单路由或重POST。`cancel-review --state FILE`仅本地取消。独立费用未知，实际计费单位未本轮核查，不宣称音乐/克隆/口型。

### assemble.py

`build --plan LOCAL_JSON --output NEW_MP4 [--srt NEW_SRT] [--burn-subtitles] [--cover-at SECONDS] [--cover NEW_PNG]`。

```json
{
  "width":1920,"height":1080,"fps":24,"audio_mode":"silent",
  "segments":[
    {"clip":"shot01.mp4","at":0,"duration":5,"source_start":0},
    {"clip":"shot02.mp4","at":5,"duration":5,"source_start":0}
  ],
  "subtitles":[{"start":0,"end":3,"text":"云阶入月"}]
}
```

width/height为240–3840偶数；fps=24/25/30/50/60默认24；1–100个非链接本地MP4/MOV/M4V，从0秒顺序无缝首尾相接，duration≥0.2秒且源片实际可用时长足够，不拉伸/补拍凑不足时长。按明确输出规格常规缩放/fps采样和编码；clip路线最终CFR再次编码以避免AAC段边界时间戳偏移，不是音频混音/自动对齐。

silent最终无音轨；clip每段须有原音轨，不自动补静音；external须`audio:{file,start}`，可用音频时长与成片差≤0.25秒，不自动拉伸、补静音、混音或对齐。silent/clip拒绝外部audio。

字幕start/end/text数组须有序、不重叠、每条≥0.2秒、在成片内；默认sidecar SRT；burn需要libass，缺失停止；可同时保留--srt。cover-at从最终成片抽真实PNG，不生成标题卡。未知JSON字段拒绝。输入协议只file/pipe；MP4/SRT/PNG均新建不覆盖。技术实测时长、尺寸、fps、音轨符合才交付。多文件不是跨文件事务；竞态可能留部分新文件，须明确已生成与未完成项，不能删除或假称整套完成。

1920×1080/24fps是16:9示例的本地输出规格，不证明模型原始fps/原生4K；非标准方案须确认目标画幅。经典五镜按顺序直切、不叠字，省略subtitles与烧录开关；注意缩放补边会改变画面，装配前核对源片比例，装配后人工排查黑边。visual_qc/audio_qc=not_run。

### bridge.py / ledger.py

`bridge.py bind --project PROJECT_JSON --handoff EXECUTION_HANDOFF_JSON --shot-id ID --state ORIGINAL_STATE --output NEW_BINDING_JSON`；`bridge.py verify --binding BINDING_JSON`。

仅当业务层实际提供匹配格式时使用，不能编造handoff、将图片任务当作视频或以通用绑定代替业务验收。业务handoff不是API请求。bridge核对当前project_id/项目版本/shot版本/路线/duration；text_video→text-video、first_last_frame→animate、multi_reference→reference-video。核对交接prompt哈希、settings、本地参考字节/id/role、原task/external编号、完整code=0原成功video响应、可选output_id及实际未变文件，再完整解码，写新sidecar。reuse_existing不能伪装远端任务。绑定project/handoff/state/file完整SHA256，verify还检查本地参考字节变化。

只保证本地持久化记录一致，backend_authenticity=not_verified；本地JSON可伪造，不能当官方认证。不提交、不改项目/交接/state、不自动给业务QC。正式后台真实性需另外明确授权原账号/区域collect，不能自动联网。

`ledger.py --dir STATE_DIR --output NEW_MARKDOWN`为本地任务索引，列状态、文件、哈希、usage与账单是否返回，不是注册/支付转化统计。

## 3. 纯离线演示与执行分界

经典五镜以首镜为例。以下是分开的离线命令，要求项目内已存在对应UTF-8文本或本地图片，不是顺序自动生成脚本。通用image默认1:1，经典横屏必须显式指定16:9。经典五张全部独立纯文生图、逐张人工验收后才进入图生视频阶段；单条命令无法验证其他四镜，不能绕过业务闸门。只有实际合格的本镜首帧才传给animate。

```bash
python3 scripts/studio.py image --prompt-file project/S01-image.txt --aspect-ratio 16:9 --state project/jobs/S01-image-v1.json --dry-run
python3 scripts/studio.py animate --prompt-file project/S01-motion.txt --first project/S01-passed.png --duration 5 --state project/jobs/S01-video-v1.json --dry-run
```

仅在另立非经典方案并获批时使用纯文字视频或多参考。参考词示例（两行）：`@gate 月门结构：保持圆形门洞`、`@falls 云瀑流向：自左上垂落`。这不是把五张首帧混到一个视频里。

```bash
python3 scripts/studio.py text-video --prompt-file project/extra.txt --state project/jobs/extra.json --dry-run
python3 scripts/studio.py reference-video --prompt-file project/ref.txt --reference project/gate.png --reference-id gate --reference-role 月门结构 --reference project/falls.png --reference-id falls --reference-role 云瀑流向 --state project/jobs/ref.json --dry-run
```

普通预览去掉 `--dry-run`，仅在本地建立review。完整展示请求，等下一条用户明确确认该项素材、提示词、参数、费用与数量，再在同一普通预览命令后追加 `--submit-approved REVIEW_ID`，仅一次。CLI编号不是对话授权证据。未绑定时须另获用户绑定授权，绑定后重新预览。review有效900秒；身份/UA/DNT、state路径、请求和素材、区域、凭据及来源、报价或precision声明变化都会失效。切勿发出未授权的批量命令。TTS使用自己的预览编号，独立付费。

quote-file以route/model/region/resolution及视频prompt_mode匹配；currency=CNY/USD、unit=image/output_second，unit_price为有限非负单价，source可追溯，quoted_at与expires_at为有效Unix秒。中文写明人民币/美元及每张图片/每秒输出视频单价和本次数量估算。无报价金额未知，不假免费。billing为各账户原回执，不混加不同币种或积分。

## 4. 中断、续查与交付

- 图像/视频POST之前写入完整请求和唯一外部编号；原子新建state，已有state阻断重复。`submission_unknown` 无任务号时按原外部编号恢复；已有任务号时只按原ID查。`submitted`、`processing`、`not_yet_visible` 不代表失败或授权重提。`--task-id` 仅用于控制台已核实的候选任务，仍校验外部编号。明确拒绝、余额不足或失败先核对保留的原回执与账单。旧版非本路由state不能改字段冒充新单；请回到原版本或官方控制台核对，不重新提交。
- 例：`python3 scripts/studio.py collect --state project/jobs/S01-image-v1.json --output project/S01-v1.png --wait 60`。这是联网查单与下载，需事先获得用户同意。保持原区域、原账号与凭据来源；下载失败仍只对原state续查。省略输出可能返回有时效的私有媒体URL，勿公开。TTS只从原成功同步回执取音频，不虚构异步端点。
- 本地state含完整请求、素材、原响应和账单，需私有保存；不要把完整state/授权地址/媒体签名链接转贴到聊天或分发包。原始回执、用量、模型报告时长、解码实长、人工检查分别记录，无证据不写通过。重新下载或编辑产生新文件后重新验收；修改state会使既有bridge绑定失效。
- 本地装配示例：`python3 scripts/assemble.py build --plan project/timeline.json --output project/final-v1.mp4 --cover-at 1`。真实片段、字幕和音轨以用户确认的时间线为准。封面是成片抽帧，不是自动生成的新图。
