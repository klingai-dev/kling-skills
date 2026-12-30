# 从《白鹭捞月》到自己的镜头

以下为助手操作说明。用户只需说想法，由助手填写项目。示例是虚构分镜，不是生成记录。不要改包内样例或原始素材，输出写用户项目新文件。命令从包根运行，示例 `project` 为已建的项目目录，实际用绝对路径。

## 1｜零提交演练

```bash
python3 workflows/storyboard.py check examples/moon.json
python3 workflows/storyboard.py compare examples/moon.json --shot S02 --out project/four.md
python3 workflows/storyboard.py export examples/moon.json --shot S02 --out project/pilot
python3 scripts/shot.py --project examples/moon.json --handoff project/pilot/execution-handoff.json --shot-id S02 --state project/S02-v1.json --dry-run
```

应得到总长15秒、S02一条6秒的预览，0生成。`compare`只出文字。`export` 新建目录：`shots.csv` 为可编辑全片表（含是否本次候选）、`lookbook.md` 为色板与资产、`review.md` 为未验收清单；只有候选镜生成提示词 TXT 和 `execution-handoff.json` 内的条目。省略 `--shot` 导出全片方案，但仍不提交。用户改 CSV 后，由助手核对差异更新新版本项目 JSON、再导出，不以旧 TXT 或 CSV 直接下单。

## 2｜字段与路线

参考 [moon.json](../examples/moon.json) 建立 `project/story-v1.json`。项目与镜号、图号用英文字母开头的字母数字、连字符和下划线，最长64位；正整数版本。`style` 只选水墨、剪纸、工笔重彩、木偶之一；palette、assets、scenes 是全片约定。`cast` 列出角色及道具 ID，空镜可为空数组，scene 必指真实场景条目。项目 ratio 支持16:9、9:16、4:3、3:4、1:1、21:9。每镜3–45整数秒，镜长之和等于 total_s；更长按自然停顿分镜，先让用户确认切法。单次以 director 制作。

- `start` 接上镜 `end`，有意跳切或换景加 `cut_reason`。只做文本精确比对，不替代人工语义判断。`action` 写唯一主要事件，`focus` 写具体约束。`takes` 为画法名到具体演法的可选字典，比较时可各写一条，实拍只用选定一条，未填使用默认提示。`vo` 独立留给旁白，不注入视频。换画法需统一审查原色板、材质和动作并保存新项目版本。
- `text_video`：纯文本，不能混图。`first_last_frame`：增加 `"frame_inputs":{"first_id":"frames/a.png","last_id":"frames/b.png"}`，值为项目文件旁的相对路径或绝对路径，尾帧可省。以首帧构图为准，不传画幅，人工核对与目标比例和尾帧一致。`multi_reference`：增加 `"references":[{"id":"egret","role":"角色与足环","local_path":"egret.png"},{"id":"pond","role":"岸线位置","local_path":"pond.png"}]`，图号需在本镜 cast 或 scene 中，逐一独立职责，同号跨镜同路径。交接自动按序添加 @id；核对 `text_only_anchors`，未给图不得称已绑定。不要将多格板直接送入首帧。项目交接仅收授权的本地图片，预览时检查字节；文件名本身不是授权。
- 只给主创建议时不用账号操作。付费执行前读[运行说明](../references/runtime.md)，完整展示本次候选和计费信息。对选定的一镜，上述 `shot.py` 去掉 `--dry-run` 创建本地预览，可带有效 `--quote-file`；等下一条明确确认，仅为同一命令加 `--submit-approved` 和本次 review_id。不得将导出、采用画风或绑定理解为付款授权。不得把交接JSON直接当请求。保留原始快照；预览和提交都会重新导出对照。查原单只用 `studio.py collect`，不重复调用生成。

## 3｜改单项，不改整片

```bash
python3 workflows/storyboard.py revise project/story-v1.json --shot S02 --field focus --value '水纹只在喙尖下散开，鸟颈边缘不洇' --out project/story-v2.json
python3 workflows/storyboard.py export project/story-v2.json --shot S02 --out project/pilot-v2
```

新版本须同目录新文件。只允许一次改 `action`、`focus`、`camera` 或 `vo` 一项；改动作会移除该镜依赖旧动作的 `takes`，先核对新表演再出片。列出邻镜但不自动改动。改 vo 不重拍画面。换图、改时长或改接点则由助手显式建立新项目版本并更新受影响镜版及总秒数，检查后重新预览。导出表不附账号凭据、真实回执或授权。
