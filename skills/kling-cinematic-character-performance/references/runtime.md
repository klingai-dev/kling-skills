# 运行与续查

生成和查询需要 Python 3.9+，本地图片需 Pillow。首次浏览器绑定需要 Node.js 18+。在用户项目目录执行，以安装包里 scripts/studio.py 的绝对路径调用脚本。下面用 STUDIO 指代这个路径。提示词放 UTF-8 文本文件，输入和输出留在本次项目目录。

## 账号

```bash
python3 "$STUDIO" auth
python3 "$STUDIO" bind
```

auth 返回凭证来源、区域和服务端检查结果。已有有效凭证可直接跨图像和视频复用。缺失或失效且用户要生成时才执行 bind，用户在可灵官方页面授权，继续用 auth 核对。unknown 表示当前探测不能判断，先查网络与区域。也支持宿主注入 KLING_API_KEY；共享凭证位置为 ~/.config/kling/.credentials 或 KLING_STORAGE_ROOT。只在本地配置密钥，勿向用户索要聊天明文。区域 KLING_REGION 为 cn 或 sg，须与账号一致。策划和 dry-run 均不需要登录。

中国区业务请求发往 api-beijing.klingai.com，国际区发往 api-singapore.klingai.com。首次设备绑定会向对应区域的可灵授权服务发送客户端实例编号、设备名、主机名、平台和版本，用于识别本次授权。账号绑定、账号状态检查、生成和查单请求的 User-Agent 携带包名、版本和安装包的分发渠道。例如，从 GitHub 安装后在 Cursor 运行，对应 `kling-cinematic-character-performance/2.0.0 (host=cursor; channel=github)`。可选渠道为 `clawhub`、`github`、`modelscope` 和 `skillhub`；每份发行包的根目录 data.json 固定其中一个。宿主未知时仅标记渠道。设置 `DO_NOT_TRACK=1`（也接受 true 或 yes）可仅发送包名和版本。预览仍在本地完成。

## 核对账号和当次费用

仅在明确制作时运行 `python3 "$STUDIO" costs`，同账号 GET /account/costs 查询最近一天窗口的资源包摘要（不超过每秒一次）。结合适用模型、online、生效和失效时间、剩余量和单位核对，不跨不同包简单相加。余量可能延迟 12 小时，查询不等于报价、可用权限或实时可花余额。空列表、统计不全或不明确时核实同账号控制台。auth 只验凭据。核实本镜模型、模式、额度与区域后才标 `--access verified`，它是人工核实声明，不是自动查权；unknown 只预览，denied 阻断。precision 还要核实专门权限。不将密钥、签名地址或隐私写入报价。

[官方积分价](https://klingai.com/document-api/pricing/base/video) 2026-12-29 参考：4.5 的 480p 每秒 0.4 积分、直出与转正 1080p 每秒 1.5 积分。5 秒样片约 2 积分；若再转正另约 7.5，合计约 9.5；直接高清约 7.5。两笔不抵扣。预览内刊例仅作参考，生成前核对最新费率与账户实际折扣，确认单用 `--estimate` 填实际核实的金额/积分、单位和来源。无预算上限且明确接受实际账单时可标注未核实的精确金额，不承诺余量。计费按 usage.output_duration，不用播放器时长代替；保留 billing 各条并区分实际金额、积分及刊例价。图片、配音和旧版改编另计。

## 预览与一次批准

下例由助手在用户项目内执行。STUDIO 指向本包 scripts/studio.py；标志按实际核实结果填写。图片本地完整解码需 Pillow，必要时可用 `uv run --with pillow python` 替代 python3；远程仅校验 HTTPS 格式，需人工确认可读、内容稳定和合规，优先使用本地冻结文件。每张静态 PNG/JPEG ≤30MB，宽高均 ≥300，比例 2:5 至 5:2，本地还有 5000 万像素安全上限。普通预览会生成一次性 review_id；`--dry-run` 不生成编号，零提交。普通预览默认未知权限，真实 4.5 制作前按上一节加入已核实的 `--access verified` 和 `--estimate`，重新展示预览，确认后按同一命令附加 `--submit-approved REVIEW_ID`。视频及图片预览 15 分钟有效，账号、权限声明、参数、报价、素材或正文变化均重做预览。未提交可 `cancel-review --state jobs/draft.json`。

```bash
# 以下是互斥的预览示例，非批量执行。首帧可另传 --last end.png，比例随首帧，不传 aspect-ratio。
python3 "$STUDIO" image --prompt-file design.txt --aspect-ratio 16:9 --state jobs/pic.json
python3 "$STUDIO" animate --first opening.png --duration 5 --model 4.5 --resolution 480p --prompt-file motion.txt --state jobs/draft.json
python3 "$STUDIO" reference-video --reference person.png --reference room.png --duration 8 --aspect-ratio 9:16 --resolution 480p --prompt-file refs.txt --state jobs/ref-sample.json
python3 "$STUDIO" text-video --duration 12 --aspect-ratio 16:9 --resolution 1080p --prompt-file scene.txt --state jobs/direct.json
```

显式写已确认的秒数和档位；脚本缺省为 5 秒、1080p，不代表已批准。4.5 文生和多参考支持 21:9、16:9、4:3、1:1、3:4、9:16、adaptive；边界帧禁混参考和画幅。4.5 单首帧及首尾帧可按自然语言写作，显式标签仅用 @start 和实际存在的 @end；参考图按 @ref1、@ref2 的首次出现顺序传，必须逐一说明用途；图片入口最多 10 张。旧版明确选择 `--model 4.0` 只接受文生或首帧/首尾帧、3–30 秒、1080p，不使用 prompt-mode 或 adaptive，帧标签必填。原片编辑 `remix --source-url HTTPS直链 --role base_video`，借动作选 feature_video，写 @source，最多一张外观图 @ref1，补全提示词文件、秒数与记录；无权改为 4.5 参考图替代原片，不能自动代传本地片。普通视频制作不默认使用旧版。

## 480p 收片、审看、选定与转正

```bash
python3 "$STUDIO" collect --state jobs/draft.json --wait 60 --output sample.mp4
# 只有用户看完并选定原样片才预览，DRAFT_ID 由助手从这次查单输出读取。
python3 "$STUDIO" draft-to-video --draft-state jobs/draft.json --watched-id "$DRAFT_ID" --state jobs/final.json
# 新预览、新授权、一次提交后才可查询正片。
python3 "$STUDIO" collect --state jobs/final.json --wait 60 --output final.mp4
```

- 按 `GET /tasks` 的 `outputs[].id` 取样片产物编号，不用 task_id。交付时展示原样片、时长、ID、带时区的截止时间与审看要点。有效期通常为成功后 14 天，以返回的 expires_at 毫秒时间戳为准；文件保留期约 30 天，不代表可转正。缺失、异常、未成功、过期、账号变更、未选定或不唯一时停止，不能自行推算期限或重生。
- 原样片转正只发送 draft_id、settings.resolution=1080p 和独立外部编号；不可追加提示词、参考、时长等。新预览逐项展示原任务和产物编号、原秒数、沿用画幅、单独计费、正片新记录。正式提交前再次查询原单。每一原记录只允许登记一笔转正；已登记则查 final_state。异常只核对原单和控制台，不能以新文件名绕开。用户修改内容时另起创作版本，绝不自动改为直出。
- 样片和正片均实际打开验收。原样片转正不继承本地裁切或混音，正片仍独立检查。保留媒体与记录对应，禁止虚构文件、用量或检查结果。下载输出选择新文件名，不覆盖旧版。


先保存记录，结果未知只用原 state 续查，缺 ID 时先按外部编号恢复；只有人工核实控制台后才可 collect --state 原单 --task-id 已核实编号。

## 可灵TTS配音补充入口

配音通过 scripts/tts.py，与studio.py共享同一可灵账号和区域，沿用预览编号→用户确认→一次提交的流程。仅合成文字配音，不克隆声音、不对口型、不作曲。不能用TTS替代原技能要求的原声、用户原曲或不允许独立配音的声音。

```bash
# 以下从用户项目目录执行；TTS指向本技能 scripts/tts.py
python3 "$TTS" tts --text-file copy.txt --voice-id 合法可灵音色ID --language zh --speed 1 --state jobs/voice-01.json
# 用户确认这次预览后，原命令追加 --submit-approved 返回的review_id
python3 "$TTS" collect --state jobs/voice-01.json --output media/voice-01.mp3
python3 "$TTS" cancel-review --state jobs/voice-01.json
# 音乐入口必定拒绝，不产生网络请求
python3 "$TTS" music
```

zh/en音色须与用户实际可用的官方TTS音色对应；其他语种等待用户供音或仅交方案。原响应中的task_result.audios保存至任务记录，collect只下载原记录，响应不明则在原区域核对，不对TTS猜测异步查询端点、不自动重提。

逐角色/逐段TTS允许在用户同意后由宿主本地拼接，先核对实际音长、台词完整性、角色区别和接缝。字幕/混音/精确时序不是本包生成接口，必须检查实际本地工具。4.5 原生对白与环境声通过视频正文提出，非独立音轨接口。独立音乐、声音克隆和精准对口型没有调用命令。
