# 六个视觉入口：逐镜选择，失败不换模型

在项目目录把 `STUDIO` 指向包内 `scripts/studio.py` 的绝对路径。下例均为**单笔预览**，按需选一条，不要整段执行。主镜图片先确认世界与空间，其他图先确认主镜和分镜。五个视频入口都要有已确认的分镜和本镜已验收关键帧；文生只作方向审核，**不会上传关键帧**。图生 `--first` 必须与本镜批准的本地文件哈希一致。显式时长须与该镜一致。

```bash
# Image 4.0；可重复 --reference，最多 10 张；固定 single / n=1 / 2k
python3 "$STUDIO" image --project 项目.json --shot-id S01 --prompt-file 主镜.txt --aspect-ratio 16:9 --state jobs/S01-image.json

# 4.5 Preview：纯文字或首帧（可省略 --last）
python3 "$STUDIO" text45 --project 项目.json --shot-id S01 --prompt-file 概念片.txt --aspect-ratio 16:9 --resolution 480p --duration 5 --state jobs/S01-text45.json
python3 "$STUDIO" animate45 --project 项目.json --shot-id S01 --prompt-file 运镜.txt --first S01.png --last 尾帧.png --resolution 1080p --duration 5 --state jobs/S01-animate45.json

# 4.0：文生、多关键帧动画、改编；最后一条仅在获准读取视频直链后运行
python3 "$STUDIO" text-video --project 项目.json --shot-id S01 --prompt-file 概念片.txt --duration 5 --state jobs/S01-text40.json
python3 "$STUDIO" animate --project 项目.json --shot-id S01 --prompt-file 运镜.txt --first S01.png --middle 中间.png --last 尾帧.png --duration 5 --state jobs/S01-animate40.json
python3 "$STUDIO" remix --project 项目.json --shot-id S01 --prompt-file 改编.txt --role feature_video --source-url "$SOURCE_VIDEO_URL" --remote-preflight-approved --reference 外观.png --audio native --duration 5 --state jobs/S01-remix.json
```

- **4.5 Preview**：仅 `--prompt-mode director`，480p 或默认 1080p，3–45 整数秒，默认显式发 5 秒。`text45` 的 `prompt` 独立，默认 16:9，可选 21:9、4:3、1:1、3:4、9:16、adaptive；`animate45` 的 `contents` 为提示词、首帧、可选尾帧，画幅随首帧。不接中间帧、纯尾帧、多参考、HDR、precision 或静音参数。提示词按 ASCII 数 / 52000 + 其他字符数 / 22000 ≤ 1 校验。
- **原 4.0 视频**：3–30 整数秒，720p、1080p 或 4k，`--dynamic-range sdr|hdr`（720p 不配 HDR）；`animate` 可重复 `--middle`，总计最多 10 帧。`remix` 为一段 `feature_video`（参考运动）或 `base_video`（编辑原片）加至多一图，`--audio native|original`；省略时长时按接口规则。引用只用实际存在的 `@start`、`@mid1`、`@end`、`@source`、`@ref1` 等。

## 授权、续查与实测范围

`--dry-run` 不发生成请求、不留预览编号；`--remote-preflight-approved` 仍会读取远程素材，须先有读取许可。图片为 PNG/JPEG，≤30 MB，宽高均 ≥300 像素，宽高比 0.4–2.5。远端内容哈希变化须重新预览；服务端取图时仍可能变化。

预览展示完整提示词、素材、模型路径、规格和一笔任务，**可能扣费，金额未知**。用户下一条明确同意后，原命令追加 `--submit-approved <review_id>` 一次。编号首次签发后 15 分钟失效，重看不续期；项目、镜头、素材、参数、区域、凭据变化（含首次绑定）均须重新预览。缺凭据且用户要生成时才用 `bind`，只读账号检查用 `auth`；均非离线命令。

```bash
# 撤销尚未提交的预览，或在提交后查询原单；二选一
python3 "$STUDIO" cancel-review --state jobs/S01-animate45.json
python3 "$STUDIO" collect --state jobs/S01-animate45.json --wait 60 --output S01-v1.mp4
```

提交前原子记录路由和实际请求（含 `options.external_task_id`）。单据可能含签名 URL 和图片数据，请私存。已有单据、超时或受理不明只用原 `state` 续查，不改路径重提；人工核实后才可向 `collect` 加 `--task-id`。旧单不要求新字段。账单按原数组保留，现金与积分不相加；无账单不报零。`outputs.duration` 是媒体时长，`usage.output_duration` 是计费时长。下载后仍需技术检查和人工验收。

接口依据：[4.5 文生](https://klingai.com/document-api/api/video/4-5-preview/text-to-video)、[4.5 图生](https://klingai.com/document-api/api/video/4-5-preview/image-to-video)、[任务查询](https://klingai.com/document-api/api/video/4-5-preview/image-to-video/query-image-to-video-single)、[Image 4.0](https://klingai.com/document-api/api/image/4-0/image-generation) 的 2026-12-29 本地复核记录；4.0 视频沿用原包契约。包根运行 `python3 -B scripts/test_routes.py`，模拟凭据、媒体探测、服务和下载，执行真实本地关卡及单据逻辑；不证明账号权限、实际扣费、远程可达性、成片质量或音轨。
