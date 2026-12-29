# 动作分拍与试拍｜从一句话到可替换的一镜

## 可直接交给创作者的示例

**原始要求**：雨后戏台，两名成年演员比试谁先碰响白飘带上的铃。15秒，写实武侠，不加特效。青衣先到，朱衣追平，最后打成平手。

| 镜号 | 成片意图 | 画面与回应 | 运镜 | 验收 |
|---|---|---|---|---|
| S01 | 0–5秒 | 青衣自红柱边入画，朱衣从白灯下追来，圆印上水纹一前一后 | 同侧横移，收至中全景 | 左青右朱，铃未动，领先可见 |
| S02 | 5–10秒 | 朱衣追平，二人同时点到飘带，铃响，两人惊讶 | 正面轻推后停住 | 不互相遮住，飘带只一根，先动后响 |
| S03 | 10–15秒 | 两人随铃回摆抬眼，相视抱拳 | 从悬铃移焦，再拉回全景 | 表情读出平局，左右不翻转 |

最值得试拍 **S02**，因为两个人、飘带和反应要同时可见。试拍可直接采用已验收的同规格片段，不默认再生成。若先出480p草稿再要1080p，另算一次新请求，不保证重现草稿。若要求一次生成15秒，把三段节奏写进一个15秒片段，不承诺能只重做其中5秒。若要逐镜修改，先明确三条各5秒，试拍通过后最多另做余下两条原计划片段；补图或返修另计。

**中段可复制提示词**：雨后戏台，右侧白灯映亮水纹圆印，左侧红柱可见。短发青衣白鞋的成年演员在左，高髻朱衣黑鞋的成年演员在右，中央悬铃系一根白飘带。写实武侠表演，台口同侧。0–2秒，青衣衣袖扬起，右侧朱衣随即追平，两人同步转身，镜头从正面轻推，始终分清两人轮廓。2–5秒，两人同时点到飘带，带尾忽地一摆，两人同时收势，在铃声中惊讶对望。双人中景里留出飘带，衣摆比动作晚一瞬回落。无视觉特效，无对白、无配乐、无字幕。

升级示例与已有视频的诊断分支见[专项动作卡](direction.md)。

## 计划与单镜执行

使用独立项目目录、固定 project_id 和 runtime 路径。制作前先复制合适的示例到项目中，改为用户真实要求；不要编辑随包样本。`nine.beats` 按镜内秒数从0开始连续覆盖 duration，每项写 start、end、move、response、result、camera；不可空缺或重叠。校验结构不判断文字和画面内容。文字提示词与节拍表分别可改，提交前逐项核对；改节奏时同步更新完整 nine 和 prompt。CSV 仅供评审。使用新项目或变更素材不能绕开原单查重。

```bash
python3 workflows/cinema.py validate --plan project/plan.json
python3 workflows/cinema.py prepare --plan project/plan.json --runtime project/runtime.json --out project/board-v1
python3 workflows/take.py --plan project/plan.json --runtime project/runtime.json --shot S02 --dry-run
```

`prepare` 不付费。展示 `beats.csv`、镜头提示词及 `blocked_reasons`；未就绪素材或未通过依赖时不拍。`take.py` 重新校验当前镜号、条件、真实素材和规格。`--dry-run` 仅离线；去掉此项是正式预览，不自动绑定。可附 `--quote-file`。账号、区域、模型、费用问题按[执行规则](kling-execution-policy.md)处理。仅在已确认允许本地保存完整请求时才在预览和提交都带 `--archive-request`，生成 `.request.json` 私有副本，含提示词和输入图片或 URL，不含请求头，绝不打包、上报或在对话展示。与用户约定保留期限。关闭时需另有真实原请求证据才能挂接；缺证据可交原片，不标为完成项目验收。

下一条明确批准这项请求及费用后，只对同一条正式预览命令附加 `--submit-approved` 及对应的 review_id。不自动循环。保留 `original_state_path`；位于 runtime 同级的 `takes/项目ID/镜号-r版本.json`。只用该 state 按[运行说明](runtime.md)查询并下载。单镜入口在本地保存 shot_context（项目、版本、镜号、规格和计划指纹、留存选择），这些不作为自定义 API 字段发送。原请求副本不证明服务端收到；有受理不明记录不再提交。

## 查片与返修

```bash
python3 workflows/frames.py --media project/S02.mp4 --out project/S02-samples --start 1 --step 0.25 --count 12
```

只处理已授权本地片段，输出 `grid.png`、缩略帧和 `index.json`。从左到右逐行读；时间是采样目标，不替代逐帧看片。抽帧无声音、不自动判合格。可复盘外部视频，但不能伪装为本项目任务。多图参考还要回看原片开头有无短暂参考板。

按[证据与QC](cinema-schema.md)填写人工记录。使用留存副本时，将实际请求内容作为 evidence.actual_body，kind=actual_request_capture，核实原账号和下载来源。署名验收检查13项和相邻接点；首镜删除 junction_before。每次返修仅更新指定版本，旧结果在历史里，重做后重查接点。不能让前一版的通过记录套到新片。只有实际可用的原片通过后才能装配。

```bash
python3 workflows/cinema.py qc --plan project/plan.json --runtime project/runtime.json --shot S02 --review project/S02-qc.json
python3 workflows/cinema.py revise --plan project/plan.json --runtime project/runtime.json --shot S02 --patch project/S02-patch.json --reason '只调景别，保留两人和悬铃'
python3 workflows/cinema.py prepare --plan project/plan.json --runtime project/runtime.json --shot S02 --out project/S02-v2
python3 workflows/cinema.py assemble --plan project/plan.json --runtime project/runtime.json --out project/cut-v2 --audio-policy keep --width 1920 --height 1080
```

每条命令在对应条件满足时单独执行，不是批处理。最后一行仅示意已核准保留原声的横版；纵版单独指定宽高，只有用户明确要静音才选 mute。剪辑工具缺失或验收未完就交原片和待办，不把拼接当一镜到底。若只批准改稿，交付新版分镜后停止。
