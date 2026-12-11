# 可灵调用与本地剪辑

以下示例从用户的项目目录执行。把 STUDIO 设为当前安装包 scripts/studio.py 的绝对路径，把 CLIPS 设为同目录下的 clips.py。提示词为 UTF-8 文件。生成和查单使用 Python 3.9+ 标准库，浏览器绑定用 Node.js 18+；本地抽帧和续拍拼接用 FFmpeg，可通过 FFMPEG_BIN 指定现有可执行文件。

## 账号与费用

```bash
python3 "$STUDIO" auth
python3 "$STUDIO" bind
```

只要方案或本地预检时，直接处理。需要生成时，用当前用户已配置的 KLING_API_KEY 或本机可灵共享凭证。缺失或失效时才打开可灵页面授权，随后用 auth 核对。设备绑定会向对应区域服务发送客户端实例编号、设备名、主机名、平台和版本。KLING_REGION 使用 cn 或 sg；业务域名分别为 api-beijing.klingai.com 和 api-singapore.klingai.com。用户无需再安装其他 Skill。已有凭证不要贴到对话中。

账号绑定、状态检查、生成和查单按安装包标记分发渠道。每份包的 `data.json` 固定一个 `channel`，取值为 `clawhub`、`github`、`modelscope` 或 `skillhub`。例如，通过 GitHub 安装并在 Cursor 内运行时，请求头是 `kling-video-studio/2.0.3 (host=cursor; channel=github)`。无法识别宿主时仅标记渠道。设置 `DO_NOT_TRACK=1`（也接受 true 或 yes）后只发送包名和版本。

## 从本地预览到一次提交

下方每条生成命令默认只做预览，返回完整提示词、素材、设定、预计生成任务数、计费类型和本地 `review_id`。此时 `generation_tasks` 为 0。加 `--dry-run` 可做纯本地检查，连预览记录也不写。

1. 先用普通命令生成预览，将其内容展示在对话中，等用户下一条回复。一次可展示多项，须逐项列出全部提示词和参数，汇总本轮有几笔图片、视频任务。
2. 用户明确同意某项后，按**相同命令和输入**追加 `--submit-approved <该项的 review_id>`。编号由 Agent 读取。脚本检查具体请求、素材、区域和任务记录，每个编号最多提交一次。账号已更换时重新预览。
3. 用户修改任何内容后，沿用该项 state 重新预览并等待确认。用户撤销时运行 `python3 "$STUDIO" cancel-review --state 对应记录.json`。如果新增任务，另建 state。已生成的项目只用 collect 续查。

## 镜头预览示例

```bash
# 纯文字镜头
python3 "$STUDIO" text-video --prompt-file reveal.txt --aspect-ratio 9:16 --duration 5 --resolution 1080p --state jobs/reveal-v1.json

# 从 A 到 B 的定帧转场。只指定结尾时单独传 --last；有中间关键帧可按序重复 --middle。
python3 "$STUDIO" frames --first opening.png --last closing.png --prompt-file transition.txt --duration 5 --state jobs/transition-v1.json

# A 规定外观，B 规定运镜；也可只给图或只给参考视频
python3 "$STUDIO" reference --ref image product.png --ref video "$MOTION_URL" --prompt-file motion.txt --duration 5 --state jobs/reference-v1.json

# 改原片中的一件物品，保留原声。只有确认需要时才显式指定声音处理。
python3 "$STUDIO" edit --source-url "$BASE_VIDEO_URL" --ref image new-product.png --audio original --prompt-file edit.txt --state jobs/edit-v1.json

# 单独审首帧时，先预览这一项生图请求。已有合格首帧直接复用。
python3 "$STUDIO" image --reference product.png --prompt-file first-frame.txt --aspect-ratio 9:16 --state jobs/keyframe-v1.json
```

文生视频走 text-to-video；边界帧走 image-to-video；有序参考与原片编辑走 omni-video，其中原片标为 base_video，动作参考标为 feature_video；可选关键帧走 image-generation。各生成接口均使用 kling-4.0。关键帧提示词中使用 @start、@mid1、@end；全能参考按传入顺序编号 @r1、@r2，编辑底片编号 @source；生图外观参考编号 @ref1。把每份素材的作用写进提示词。

图片支持本地 PNG/JPEG 或可访问的 HTTPS 地址。视频编辑、参考视频需可灵能直接读取的 HTTPS 媒体地址。如果只有本地视频，可本地审片、抽衔接帧；原片编辑需要用户提供可读取的素材地址。按素材原顺序传参。首、中、尾帧合计最多 10 张；全能参考最多 10 张图片（含首尾帧）、5 段视频（含编辑底片）。可指定单段整数时长 3–30 秒；编辑原片未约定新时长时省略。图生视频随边界图构图；首尾帧规格不一致时，先就裁切或补边取得一致意见。独立音频文件、配音合成、字幕和混音留给具备相应能力的宿主；不要把音频路径当视频参考提交。

## 查任务、下载和续查

```bash
python3 "$STUDIO" collect --state jobs/transition-v1.json --wait 60 --output transition-v1.mp4
python3 "$STUDIO" collect --state jobs/keyframe-v1.json --wait 60 --output first-frame.png
```

每个新版本用单独的 state 文件。提交超时、任务仍在执行或下载中断时，继续对原 state 运行 collect。创建请求结果不明时脚本会用外部编号查原单；在控制台核实任务号后也可 collect --state 原记录 --task-id 已核实的编号。对同一素材重提会新增计费任务，不能把重提当成重试下载。

## 向前或向后续拍

```bash
# 例：在原片后再拍 3 秒。先查原片，取它最后一个可解码画面。
python3 "$CLIPS" inspect --source original.mp4
python3 "$CLIPS" edge --source original.mp4 --direction after --out seam.png
python3 "$STUDIO" frames --first seam.png --prompt-file continuation.txt --duration 3 --state jobs/after-v1.json
```

在对话中展示续拍预览，用户确认后在原 frames 命令上追加该预览的 `--submit-approved` 编号。取得任务号后继续：

```bash
python3 "$STUDIO" collect --state jobs/after-v1.json --wait 60 --output after-v1.mp4
python3 "$CLIPS" join --source original.mp4 --segment after-v1.mp4 --direction after --out extended-v1.mp4
python3 "$CLIPS" inspect --source extended-v1.mp4
```

前补时，edge 和 join 均用 --direction before；生成新镜头用 --last seam.png。若另有必须传入的商品外观图，同一次生成改用 reference --last seam.png --ref image product.png。用 @end 标记衔接画面，用 @r1 标记外观，不另加一个生图任务。提取的是原片第一个画面，拼接顺序为“新增镜头、原片”。只要独立片段时在 collect 后交付。整片导出会按原片显示画幅适配新增画面，输出 SDR 工作流用的 30 fps H.264 MP4；存在音轨时导出立体声 AAC，在缺少音轨的片段补静音。接缝需要连续环境声或对白时再由宿主混音。对 HDR、原始帧率或多音轨有硬性要求时，先约定保留规格的剪辑流程。输出使用新文件名。
