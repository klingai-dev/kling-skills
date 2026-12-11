---
name: kling-editable-storyboard
description: "将短剧漫剧剧本、商品广告脚本或大纲拆成图文故事板。可以选择用 HTML 网页或者 Excel 表格审稿，定稿交付可编辑 Excel。支持按镜改写、增删调序、挑选关键分镜出 PNG、确认后映射为可灵视频片段。用于脚本转故事板、分镜预演、导演改镜和制作交接。"
metadata:
  version: 2.0.0
  display_name: "可灵可编辑故事板"
  distribution_channel: "github"
---

# 可编辑故事板

按用户选定的方式交付审稿材料。最终交付 `storyboard.xlsx`，含图文故事板和确认后的“视频生成清单”，另附已有关键帧的独立 PNG。

## 从剧本到确认

1. 读完整剧本，限定本轮制作的场、集或广告。保留剧情、关键动作、原台词、商品事实与用户给定的时长和画幅。只有大纲时，用其原句作为出处，新增对白标为拟写。按观众获得新信息、看到反应或空间发生变化来切镜。
2. 按[字段约定](references/shot-table.md)和[五镜项目](examples/storyboard.json)在独立项目目录建立 JSON。每镜写明镜号、原句、叙事目的、画面与表演、景别与机位、运镜、对白与声音、预计时长。总时长与原文覆盖逐段核对。首次交付前，按下方「选择审稿方式」处理，再交付完整镜头表或 HTML 编辑页。
3. 参考[短剧与广告拆镜示例](references/shot-design.md)选择 1–4 镜，用 keyframe_reason 写明原因。用户点名优先；按其要求可补其余镜。优先复用已确认的图。检查真实画面后，在用户选定的审稿载体中按镜号展示。文字评审阶段展示全量镜头及文字字段。说明将生成哪些镜头并沿用用户已给的生成授权。
4. 导演改镜时先定位稳定镜号，再将导演意图翻译成画面、机位、表演或声音的明确变化。先收回已修改的 Excel 或网页导出的 JSON，再更新当前审稿文件。改画面只更新相关帧；仅改音效沿用原帧。检查与相邻镜头的视线、方向、动作及道具，有冲突就在该镜 continuity_note 写明涉及的镜号和原因。对已复用但构图过时的首帧，清除旧路径再补图。直接改 JSON 时，有旧任务的受影响镜头要递增 image_take 或 video_take，旧回执仍可续查。
5. 按[可灵交接规则](references/kling-handoff.md)填写相邻镜头的 clip_id。导演明确确认当前故事板后执行 approve、重新导出工作簿。第二张表包含片段编号、组成镜号、片内起止时刻、合计秒数、引用素材和逐段视频提示词。后来改动应再确认。只在用户要求生成视频时提交指定片段。

## 选择审稿方式

在拆镜完成、首轮审稿文件交付前执行一次。先读取用户在本项目中明确指定的方式，例如“先给我 Excel 看”或“我想在网页里改”。有明确选择时，直接按该选择出稿。仅提到“最终交 Excel”描述的是定稿格式，还需确定审稿方式。

用户尚未指定时，运行 `review`。若返回 `awaiting_review_format`，在对话中展示下面两个选项，等待回答后再生成首轮审稿文件。宿主支持选项按钮时显示按钮，普通对话接受名称或序号。

> 镜头已拆好。你想用哪种方式审稿？
> 1. **Excel 表格**，逐行改镜头、台词和时长。
> 2. **HTML 网页**，在浏览器里看图、改镜头。

按用户的回答运行 `review --format excel` 或 `review --format html`。若用户明确委托 Agent 选择，可选 Excel 并说明。项目在同目录的 `<项目名>.review.json` 记住选择，后续出图、改镜后直接运行 `review` 更新相应审稿文件。切换方式前先收回最新修改。选择审稿方式只决定首稿如何查看；定稿以用户对镜头内容的确认为准。

- **Excel 审稿**：提供工作簿。收到修改版后用 `apply-sheet` 导入，再更新审稿文件。
- **HTML 审稿**：提供本地编辑页。有本地图片时连同引用的相对路径素材一起交付。网页编辑后请用户点击“导出项目 JSON”，将导出文件交回 Agent 更新项目。继续用 HTML 审稿，待用户确认当前内容后导出最终 Excel。

## 本地命令

以下命令从 Skill 根目录运行，将示例路径替换为本次项目路径。Excel 功能需要 Python 3.9+、openpyxl 和 Pillow。宿主缺少时先在项目虚拟环境运行 `python3 -m pip install -r scripts/requirements.txt`。
  
```bash
python3 scripts/kling.py plan --project job/storyboard.json
python3 scripts/kling.py review --project job/storyboard.json
# 用户选 Excel 时
python3 scripts/kling.py review --project job/storyboard.json --format excel
# 用户选 HTML 时
python3 scripts/kling.py review --project job/storyboard.json --format html
# 收到用户改过的 Excel 时
python3 scripts/kling.py apply-sheet --project job/storyboard.json --sheet job/director-edit.xlsx
```

两种方式均支持逐镜编辑、增删和调序。刷新审稿文件会替换上一次导出的同名文件，先收回导演的修改。

```bash
python3 scripts/kling.py image --project job/storyboard.json --item S04 --dry-run
python3 scripts/kling.py image --project job/storyboard.json --item S04
python3 scripts/kling.py collect --project job/storyboard.json --item S04 --kind image --wait 60
python3 scripts/kling.py review --project job/storyboard.json
# 当前故事板经用户确认后
python3 scripts/kling.py approve --project job/storyboard.json
python3 scripts/kling.py workbook --project job/storyboard.json
# 仅当用户要生成 C02，且本段首帧已核对
python3 scripts/kling.py video --project job/storyboard.json --item C02 --dry-run
python3 scripts/kling.py video --project job/storyboard.json --item C02
python3 scripts/kling.py collect --project job/storyboard.json --item C02 --kind video --wait 60
```

交付时核对工作簿中的镜头数量、时长、关键帧与镜号，以及确认后的片段覆盖。提供本版导出结果中列出的 PNG。跨设备续做应连同项目 JSON、使用的 inputs/、media/、jobs/ 一并移动。

## 账号与任务

生图和生视频使用当前用户的可灵 B 端账号。先说明本次要生成的编号、规格和预计任务数，沿用用户已明确授权的范围。只有实际提交需要有效凭证。运行 `python3 scripts/kling.py --auth-status` 检查当前区域，按顺序读取进程的 `KLING_API_KEY`、共享文件 `~/.config/kling/.credentials` 中的 `[default] api_key`。已通过三视图或特效 Skill 绑定的同一账号可以复用。默认区域为 `cn`，新加坡用 `KLING_REGION=sg`；支持对应官方 `KLING_API_BASE`。设置了 `KLING_STORAGE_ROOT` 时，在同一用户的各 Skill 间使用相同目录。多租户服务按用户隔离。

- `accepted` 可执行已获授权的生成。
- `missing` 或 `rejected` 时，用户同意后运行 `python3 scripts/kling.py --bind`。在浏览器完成官方设备授权，保留等待进程，成功后再次检查。环境变量优先，失效的环境密钥需先更新或清除。拒绝、取消或超时就停下该分支。
- `unknown` 时检查区域或网络，再查同一凭证。不会自动发起绑定或付费重试。

本地运行需要 Python 3.9+。首次浏览器绑定额外需要 Node.js 18+。API 密钥只保存在宿主进程或当前用户的私有凭证文件。项目 JSON、HTML、任务回执和聊天都不存放密钥。

每个项目使用独立目录。项目内的素材路径相对项目 JSON 所在目录，也支持可灵可访问的 HTTPS 素材。生成一项前可加 `--dry-run` 检查请求、素材类型与参数。相同编号、媒体类型和版本复用同一提交记录。获得任务号后继续 `collect`，按任务原区域查询。提交回执不明时先核对控制台并回填原任务号。查询和下载失败时续查原任务，已终止失败或验收确需重生成时，在用户同意对应费用后使用新版本。

本发行包以 github 标记下载渠道。调用可灵接口时，可识别的运行宿主单独记录；设置 DO_NOT_TRACK=1 可关闭这两项标记。
