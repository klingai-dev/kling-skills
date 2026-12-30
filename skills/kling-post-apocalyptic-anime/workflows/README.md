# 离线分镜台｜Python 3.9+ 标准库

从技能包根目录运行。用 [原文](../examples/novel.md) 对照 [首集](../examples/demo.json) 理解改编，再复制项目编辑；脚本负责**检查和编排已写好的分镜**，不自动读小说、识图、创作下一集或联网。输出目录/文件须新建，不在包内存正式项目。下例目录名可换成本地绝对路径。

```sh
python3 workflows/storyboard.py validate examples/demo.json
python3 workflows/storyboard.py export examples/demo.json --out NEW_DIR
python3 workflows/storyboard.py export examples/demo.json --shot S04 --out CUP_TEST
python3 workflows/storyboard.py next NEW_DIR/next.json --out draft-E02.json
python3 workflows/storyboard.py export examples/episode2.json --previous NEW_DIR/next.json --out E02
python3 workflows/storyboard.py revise examples/demo.json --shot S03 --patch examples/revise-S03.json --out FIX_S03
```

- `validate` 或 `export` 先校整集。`export` 只为 `pilot` 或显式 `--shot` 的**一镜**出交接。不需要试拍就只校稿；不要循环排整集。示例首镜 `S01` 是 8 秒纯文生、16:9、1080p、director。第二集默认 `S02`。
- `project.json` 是可再编辑项目，参考图路径转为本机绝对路径，不复制媒体；`storyboard.md` 是全分镜和待勾验收栏；`lines.json` 是全片绝对毫秒台词单。`S01.txt` 等于唯一 `tasks[0].prompt`；`execution-handoff.json` 是规划表而非请求体，项目版本、镜号、镜版、路线、时长和素材必须与本次导出的 `project.json` 一起核。更改提示词应回到镜头字段，不能只改 txt。共享前核查本地路径和素材权限。
- `next.json` 是计划续集卡：世界、角色与声线、最后动作、损伤、持物、待收与已收线索、下集要回应的 `lead`。`next` 据此写**不可直接执行的空草案**；补新项目 ID、标题、钩子、镜头、目标秒数、下一个 `lead`，再交校验。`episode>1` 的校验、导出和返修都须 `--previous` 指向实际选用前集卡。版本变化须重新确认卡与上集尾帧，不能拿旧卡冒充最新。脚本检查所给文件间的一致性，不能证明它们已获认可或是磁盘最新版本。
- `revise` 的补丁仅允许目标镜业务字段；按顶层字段整体替换（改一句也给完整 `lines`，改演员给完整 `cast`）。只升项目版与该镜版；改时长同时重算总长。`impact.json` 提示切点、后续共用角色/道具/线索、需重排的字幕音轨；仅提示复核，不自动改下游或生成。若更动状态造成下游断裂，校验报首个冲突镜，不出交接；另存项目副本，显式同步相关 `in`、下集 `opening`、项目及受影响镜版再校。不同方案不要在同一基础版上复用版本号，对选定的上次输出 `project.json` 接力改版。

## 最小编辑约定

|栏|填写规则|
|---|---|
|项目|`series/episode/title/project_id/version` 标识剧、集和版；`director` 三选一，`duration_s` 为全部镜长之和，`world` 仅放全局画面事实；`characters` 按角色名登记 `anchor/voice`。`hook.image` 描写前三秒可见冲突，`hook.at_s` 取 1–3 整秒，末镜 `tail_s` 留 3–5 整秒无台词。|
|镜头|`id` 为 S 加 2–5 位数字，按数组顺序剪辑。`version` 从 1 起，`duration_s` 3–45 整秒。`kind` 为探索/空镜/追逃/冲击/战斗/情感/转折；超建议节拍提示复核。`source` 对应段落或创意编号，`beat/place/camera/action/space/cut/sound` 依次填变化、地点、机位、动作、环境反应、转场、后期声音。文字单行，不写 @ 标记。|
|表演和台词|`cast` 的键必须是登记角色，各填 `cause/face/body/tone`；空镜 `{}`。`lines` 按时间排，空则 `[]`；`speaker` 是本镜角色或“旁白”，`start_ms/end_ms` 用镜内整数毫秒、结束不超镜长。`text` 原话，`idea` 信息点。挡住重叠、跨轨不足 500 毫秒、跨轨重复原文或同 `idea`、旁白超过每秒 3 个文字字符（中文项目保守估算，不计标点；不替代试听或语义审读）。|
|状态|`opening` 含 `damage/props/open/paid`；受损按角色累加字符串数组，物件按名称登记持有人、哪只手、水位等，线索以唯一 ID 记问题/答案。每镜 `in` 必须与上个状态的 `damage/props` 完全相等，离画也保留。`visible` 只列此镜可见道具。`change` 无则 `{}`，否则 `evidence` 说明画面证据，加 `damage`（角色→新增一条损伤）、`props`（可见物→新状态）、`open`（新编号→问题）或 `paid`（已有待收编号→答案）。包扎加新条，不倒删。状态文字矛盾、左右手合理性要人工核。|
|承接|`echo` 可列本镜仍待解的编号。末镜必须新埋或照应 `lead`；次集 `previous` 记上集 `project_id/version`，首镜照应或回收上个钩子。世界、已有角色和状态延续，允许增新角色和道具；线索不得凭空增删。此模板面向可接下一集的连载，不用于零悬念终章。|

## 定稿图接法（按实际文件编辑，不提供虚构参考）

`route` 只选一种。纯文生 `text_video` 不带图。多参考 `multi_reference` 用 `references` 数组，例如下行结构，每图提供唯一编号、路径、职责。相对路径按项目 JSON 所在目录解释。系统按数组顺序生成逐行 `@id 职责`；别在其他字段手敲占位符。首尾 `first_last_frame` 使用 `frame_inputs.first_id` 和可选 `last_id`，值为本地图片路径，执行时不另传画幅。换路线时清空旧字段（`references: []` / `frame_inputs: {}`）。

```json
{"route":"multi_reference","references":[{"id":"qu","local_path":"assets/qu.png","role":"锁定曲砾左耳陶扣与褐衣，不取三视排版"},{"id":"pump","local_path":"assets/pump.jpg","role":"只取左下斜梯的空间与左上侧光"}]}
```

离线分镜仅检查存在、扩展名、大小、非链接文件、数量和角色声明，不解码、读图或证明版权。正式预览须用执行层重查，机位不符别强套。首镜纯文生离线对照（只预览，不是授权）：

```sh
python3 scripts/studio.py text-video --prompt-file NEW_DIR/S01.txt --duration 8 --resolution 1080p --prompt-mode director --aspect-ratio 16:9 --state NEW_DIR/S01-state.json --dry-run
```

## 反例和回归

```sh
python3 workflows/storyboard.py revise examples/demo.json --shot S02 --patch examples/bad-S02.json --out SHOULD_NOT_EXIST
python3 -B workflows/test_storyboard.py
```

第一条**应失败**：旁白结束和对白开始只隔 200 毫秒。第二条以临时目录离线检查交接、无覆盖、跨集、四维、线索、损伤与持物、台词、路线及改版，不生成媒体。不确定的创作判断见 [导演手册](../references/director.md)。
