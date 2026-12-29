# 运行与续查：2.0.0

## 环境与账号

Python3.9+；图片解码需Pillow；视频探测／完整解码需PyAV或ffprobe；本地装配需FFmpeg，可用imageio-ffmpeg的本地发行二进制。安装依赖前由宿主按权限和用户环境处理，不自动改系统设置。首次浏览器绑定Node.js18+。无生成账号也能策划、本地关卡与离线测试。

示例依赖运行：`uv run --with pillow --with av --with imageio-ffmpeg python 脚本路径 …`；没有uv时使用用户已配置的Python环境，不跳过预检。下文STUDIO／WORKFLOW／ASSEMBLE／TTS指本包相应脚本的绝对路径，在用户项目目录执行。

`python3 "$STUDIO" auth`只读核查；`bind`仅用户要生成且缺有效凭证时在可灵官方页授权。宿主可注入KLING_API_KEY；不聊天收明文。区域KLING_REGION=cn／sg与KLING_API_BASE一致，不自动切区。北京／新加坡配置沿用既有包，后者真实账号权限和可用性仍须运行核对。

User-Agent携带包名2.0.0、宿主与data.json渠道；DO_NOT_TRACK=1只发送包名版本。绑定的设备信息用途沿用授权说明，不打包凭证与运行素材。

## 制作记录先行

优先使用 [世界设计指南](world.md) 的 world.py draft 创建有题材的草案。下列 init 是手填空表入口，不与 draft 在同一路径重复运行。

```bash
python3 "$WORKFLOW" init --project 制作记录.json
# 填入真实简报与空间事实，向用户展示并取得确认
python3 "$WORKFLOW" approve --project 制作记录.json --stage space --confirmed-by 用户本次确认记录
```

模板默认空值和pending，必须填写实际项目。[制作记录与验收](制作记录与验收.md)解释所有字段和后续关卡。不得为通关填假pass。空间确认后可做主镜；主镜QC和pilot确认后确认storyboard，才扩展其余关键帧；视频须有该镜已验收关键帧。

## 每笔生成：本地预览→下一条确认→一次POST

```bash
# 主镜单张2k；真实项目和镜头先通过空间关卡
python3 "$STUDIO" image --project 制作记录.json --shot-id S01 --prompt-file 主镜.txt --aspect-ratio 16:9 --state jobs/S01-image-v1.json
# 用户明确批准这笔生成后原命令追加 --submit-approved 该项review_id

# 首选已确认主图的4.5动画；其余示例为明确选择4.0的独立选项，不能依次提交
python3 "$STUDIO" animate45 --project 制作记录.json --shot-id S01 --first assets/S01-v1.png --prompt-file 运镜.txt --duration 5 --resolution 1080p --state jobs/S01-v45-v1.json

# 4.0 已确认关键帧动画；可重复加--middle，最后--last
python3 "$STUDIO" animate --project 制作记录.json --shot-id S01 --first assets/S01-v1.png --prompt-file 运镜.txt --duration 5 --resolution 1080p --dynamic-range sdr --state jobs/S01-video-v1.json

# 纯文生接口不会传关键帧；该帧仅作本题材方向审核
python3 "$STUDIO" text-video --project 制作记录.json --shot-id S01 --prompt-file 视频.txt --duration 5 --aspect-ratio 16:9 --resolution 1080p --state jobs/S01-text-video-v1.json

# 用户已允许读取远端直链后才加预检许可；仅一段source＋最多一ref1
python3 "$STUDIO" remix --project 制作记录.json --shot-id S01 --role feature_video --source-url "$SOURCE_VIDEO_URL" --reference assets/S01-v1.png --remote-preflight-approved --audio native --aspect-ratio adaptive --resolution 1080p --prompt-file 改编.txt --state jobs/S01-remix-v1.json
```

未加批准编号时零POST。`--dry-run`不写预览记录；但显式远程预检仍会读素材GET，须已获授权。图像@ref1等、首尾@start／@end、中间@mid1等、原片@source，引用须真实存在。远程预检要求公共HTTPS媒体，不擅自上传本地视频至第三方；URL对象检查后仍可能变化，必要时重新核对。

画幅、素材、规格、提示词、制作记录或账号变更均重新预览；撤销用cancel-review。默认单图，四候选须列四任务总量并逐项预览、分别获批。图片默认1:1，世界主镜示例明确16:9；用户指定比例必须真实传入，不靠裁切迁就。

## 查原单、取回与登记

```bash
python3 "$STUDIO" collect --state jobs/S01-video-v1.json --wait 60 --output assets/S01-video-v1.mp4
python3 "$WORKFLOW" register --project 制作记录.json --shot-id S01 --kind video --file assets/S01-video-v1.mp4 --state jobs/S01-video-v1.json
python3 "$WORKFLOW" qc --project 制作记录.json --shot-id S01 --kind video --report qc/S01-video-v1.json
```

submitted／processing／not_yet_visible／submission_unknown继续原state；受理不明先查外部编号，人工核实后可collect --task-id登记。保留同区域和账号，不重新POST取回。成功保存完整服务结果、usage／billing、下载哈希和技术状态，失败保留诊断；成功没媒体不是交付。

已有目标一律拒绝覆盖。单次调用内有限重试和续传，退出后安全重下，不能称跨进程断点续传。技术解码通过仍等待视觉／声音QC；缺解码工具记technical_pending，不虚报已播放。账单未返回未知，实际媒体时长与计费时长分开。

## 连续性、剪辑与返修

```bash
python3 "$WORKFLOW" approve --project 制作记录.json --stage continuity --report qc/连续性.json --confirmed-by 用户确认记录
python3 "$ASSEMBLE" --project 制作记录.json --output 成片-v1.mp4
# 用户确认时间线、声音与本地转码后
python3 "$ASSEMBLE" --project 制作记录.json --output 成片-v1.mp4 --assemble-approved
python3 "$WORKFLOW" revise --project 制作记录.json --shot-id S02 --request qc/S02返修.json
```

只有continuity关卡通过才装配。硬切SDR，规格不符不自动缩放裁切超分；原轨缺失暂停。技术实测通过标最终观看待确认。指定返修保留旧资产与其余镜头，撤销相关确认，修改事实后再确认，新的生成使用新state与新文件。

## 可选TTS与恢复

正文不删改，1–1000字符；速度按官方一位小数四舍五入。使用从官方音色资料核对的本地目录JSON：数组每项id、language、verified_source；不内置未经核实的音色表，不以其他供应商ID代替。

```bash
python3 "$TTS" tts --text-file 旁白.txt --voice-id 官方音色ID --voice-catalog 音色目录.json --language zh --speed 1 --state jobs/voice-v1.json
# 展示原文、最终速度与音色；获准后原命令追加--submit-approved
python3 "$TTS" collect --state jobs/voice-v1.json --output assets/voice-v1.mp3
# 首次未完成时，先在原账号控制台核实同任务，再导入响应，不重新生成
python3 "$TTS" collect --state jobs/voice-v1.json --recovery-receipt 原任务响应.json --receipt-verified --output assets/voice-v1.mp3
```

响应必须同原task_id；无任务号且受理不明继续人工核对，不凭猜号恢复。当前官方索引没有TTS独立查询页，不使用视频/tasks套查TTS。保存状态信息、完整结果与扣减字段；试听和台词完整性仍人工检查。TTS不对口型，旁白混音需额外可用宿主工具并确认。

## 离线验收

`uv run --with pillow --with av --with imageio-ffmpeg python scripts/test_offline.py`：模拟传输／响应、本地夹具及真实本地硬切；不读取生产凭证、不提交付费请求。测试生成的是技术色卡，不是可灵天宫样片，不证明真实账号权限或审美效果。更多命令与限制见[视频路由](routes.md)。
