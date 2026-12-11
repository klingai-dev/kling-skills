# 运行与续查

生成和查询需要 Python 3.9+ 标准库。首次浏览器绑定需要 Node.js 18+。在用户项目目录执行，以安装包里 scripts/studio.py 的绝对路径调用脚本。下面用 STUDIO 指代这个路径。提示词放 UTF-8 文本文件，输入和输出留在本次项目目录。

## 账号

```bash
python3 "$STUDIO" auth
python3 "$STUDIO" bind
```

auth 返回凭证来源、区域和服务端检查结果。已有有效凭证可直接跨图像和视频复用。缺失或失效且用户要生成时才执行 bind，用户在可灵官方页面授权，继续用 auth 核对。unknown 表示当前探测不能判断，先查网络与区域。也支持宿主注入 KLING_API_KEY；共享凭证位置为 ~/.config/kling/.credentials 或 KLING_STORAGE_ROOT。只在本地配置密钥，勿向用户索要聊天明文。区域 KLING_REGION 为 cn 或 sg，须与账号一致。策划和 dry-run 均不需要登录。

中国区业务请求发往 api-beijing.klingai.com，国际区发往 api-singapore.klingai.com。首次设备绑定会向对应区域的可灵授权服务发送客户端实例编号、设备名、主机名、平台和版本，用于识别本次授权。账号绑定、账号状态检查、生成和查单请求的 User-Agent 携带包名、版本和安装包的分发渠道。例如，从 GitHub 安装后在 Cursor 运行，对应 `kling-creative-studio/2.0.3 (host=cursor; channel=github)`。可选渠道为 `clawhub`、`github`、`modelscope` 和 `skillhub`；每份发行包的根目录 data.json 固定其中一个。宿主未知时仅标记渠道。设置 `DO_NOT_TRACK=1`（也接受 true 或 yes）可仅发送包名和版本。预览仍在本地完成。

## 从本地预览到一次提交

下方每条生成命令默认只做预览，返回完整提示词、素材、设定、预计生成任务数、计费类型和本地 `review_id`。此时 `generation_tasks` 为 0。加 `--dry-run` 可做纯本地检查，连预览记录也不写。

1. 先用普通命令生成预览，将其内容展示在对话中，等用户下一条回复。一次可展示多项，须逐项列出全部提示词和参数，汇总本轮有几笔图片、视频任务。
2. 用户明确同意某项后，按**相同命令和输入**追加 `--submit-approved <该项的 review_id>`。编号由 Agent 读取。脚本检查具体请求、素材、区域和任务记录，每个编号最多提交一次。账号已更换时重新预览。
3. 用户修改任何内容后，沿用该项 state 重新预览并等待确认。用户撤销时运行 `python3 "$STUDIO" cancel-review --state 对应记录.json`。如果新增任务，另建 state。已生成的项目只用 collect 续查。

## 预览示例

以下是分开的示例。使用前把提示词、路径和远程素材替换为项目中的真实输入。提示词内引用图像时按传入顺序写 @ref1、@ref2，并说明每张图要保留什么；视频首尾帧是 @start、@end，原片是 @source。

```bash
# 文生图；有实拍时增加 --reference cup.png。默认一张 2K。
python3 "$STUDIO" image --prompt-file cover.txt --aspect-ratio 3:4 --state jobs/cover-A.json

# 纯文字视频预览
python3 "$STUDIO" text-video --prompt-file shot.txt --duration 5 --aspect-ratio 9:16 --state jobs/shot-1.json

# 图生视频沿用首帧画幅，需要时加 --last 尾帧路径
python3 "$STUDIO" animate --first chosen-cover.png --prompt-file motion.txt --duration 5 --state jobs/animation-B.json

# 保留原片、替换主体；只借运镜或动作时把 base_video 改为 feature_video
python3 "$STUDIO" remix --role base_video --source-url "$SOURCE_VIDEO_URL" --reference cup.png --prompt-file edit.txt --state jobs/edit-v1.json
```

图片输入可用本地 PNG/JPEG 或授权可读的 HTTPS 链接。remix 的原片须为可灵能访问的 HTTPS 视频，网页分享链接需要先确认能直接读取媒体。用户只给本地片时，不自行上传到第三方。若用户有严格画幅要求，先解决 animate 首帧画幅。

## 查单、取文件和恢复

```bash
python3 "$STUDIO" collect --state jobs/cover-A.json --wait 60 --output cover-A.png
python3 "$STUDIO" collect --state jobs/animation-B.json --wait 60 --output animation-B.mp4
```

先保存任务记录，再提交一次。submitted、processing、not_yet_visible 或 submission_unknown 表示还需查原单。中断后用同一 state 继续 collect；如服务端无法回显外部编号，人工核对控制台中的任务号后才使用 collect --state 原记录 --task-id 已核实任务号。下载失败时继续原任务下载。输出使用新的项目文件名；确认下载完成后读取实际格式、分辨率和时长，必要时改为匹配实际格式的文件名。只要链接时可省略 --output。未收到的成品和账单金额不得推断。

跨图像和视频的工作保留“交付项 → 使用的源文件 → state → 实际文件”的对应关系。多镜成片核对每个片段的时长、画幅、帧率和音轨，再用宿主剪辑能力按已确认分镜装配；只重做用户指定的镜头。
