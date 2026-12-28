# 从用户输入写一份方案

将照片放在本次项目目录内或使用本地绝对路径。所有例子都可以改写，示例中的人物特征只适用于示例。无需在聊天里展示 JSON。先遵循用户的动作、关系和站位，再补足留白、视线和细节。

[人物图和画风图分开填写](roles.md)。以下人数与数量只看人物图。

## 一张单人照

“魔卡少女樱那种轻轻的感觉，眼镜别摘，做头像。”保持照片里原本的年龄和着装，用背景线条表达轻快。

```json
{
  "mode":"solo", "style":"sakura", "subject_images":["photos/me.jpg"],
  "people":["齐耳短发，圆框眼镜，右颊小酒窝"],
  "scene":"头像近景。晚春的窗边，弧形花枝在眼镜外缘停下，给镜片留出清晰的透光区。",
  "keep":"眼镜与发型，尽量保持原照片裁切", "aspect_ratio":"1:1"
}
```

## 一张双人合照

“我们是姐妹，保留前后站位和衣服，像《东京巴比伦》的扉页。”一张合照只使用一个参考编号，不能把 B 配到不存在的第二张图。

```json
{
  "mode":"group", "style":"babylon", "subject_images":["sisters.png"],
  "source_positions":["前排偏右","后排偏左"],
  "people":["短卷发，细银耳圈，白色翻领","直发扎低马尾，黑色立领"],
  "scene":"姐妹时装合影。将原背景化成一整块朱红色，肩线交错处留一道纸白。保持前后层次。",
  "keep":"两人原来的身高差、站姿和衣领形状", "aspect_ratio":"4:3"
}
```

## 两张独照

“把我和搭档放到同一间旧店里，一手交钱一手交货，黑白怪谈。”第一张图为 A，第二张为 B。要求交换位置时只改 positions，保持人物与原图绑定。

```json
{
  "mode":"pair", "style":"holic", "subject_images":["a.jpg","b.jpg"],
  "people":["眉尾有痣的短发青年，细框眼镜","长卷发青年，左耳银色耳钉"],
  "positions":["柜台右侧","柜台左侧"],
  "scene":"旧当铺内，人物 A 把一枚硬币推到柜台中央，人物 B 递出一只停了的怀表。两人都盯着表针，手指与道具各自分开。",
  "finish":"ink", "aspect_ratio":"4:3", "avoid":"额外的店员和分屏"
}
```

## 纯文字

单人参见 [站台邮差](example.json)。双人可写两条 people 和一条 scene。只给一句场景也能成图，如 {"mode":"text","style":"clover","people":[],"scene":"清晨空无一人的旧车站，白雾间露出被遗忘的机械信号臂，轨道延伸到画外。"}。无人物场景不要自行加人。

```json
{
  "mode":"text", "style":"clover", "finish":"ink", "layout":"page",
  "people":["深色短发的成年修表师，白色手套","戴飞行帽的成年信使，背着帆布包"],
  "scene":"上方窄格是修表师松开齿轮的指尖。中间远景是两人在废弃机库重逢，谁也没有走近。下方窄格是信使攥紧背包带的手。"
}
```

## 字段和默认值

| 字段 | 约定 |
|---|---|
| mode / style | mode 为 text、solo、group、pair 之一。style 可写[八种代号或作品名](art-direction.md)，也可填 custom 并提供画风图。无画风样本时 compare 不要求填 style，默认比较全部，--styles 可指定范围。 |
| style_images / style_ids | 用户提供的画风文件或[内置示例编号](samples.md)。总数至多四张。style_notes 写画法观察。 |
| subject_images | 本地路径数组，分别需要 0、1、1、2 个元素。PNG、JPG、JPEG，每张上限 30 MB，宽高都至少 300 像素，比例 2:5 到 5:2。只接受本地文件，以便确认时核对原始内容。 |
| people | 可选，按 A、B 顺序写一或两条辨识点，人数与模式匹配。文字模式可以仅用 scene，显式写空数组则生成无人场景，人物创作建议补齐 people 来应用单人或双人的构图。 |
| source_positions / positions | 前者仅指合照中原本的 A、B，后者指定重新构图后两人的目标位置。都是两条不同的位置描述。默认画面左、右。 |
| pose | keep 保留原姿势与衣着，限 solo、group 且默认使用。stage 支持改造场景和动作，pair、text 使用此值。 |
| scene / keep / avoid | 各为一段话。写清情境、不可改变的特征、特定排除项。文字模式至少给 scene 或 people。脚本自动插入参考编号。不要写链接、密钥、参考占位符或与方案相反的数量要求。 |
| finish / layout | color 或 ink。single 单幅，page 在一张图内分格，需 stage。默认 color 和 single，均无字。 |
| aspect_ratio / resolution | 单人默认 3:4，指定两人默认 4:3，另有 1:1、2:3、3:2、9:16、16:9、21:9、auto。清晰度 2k、4k、8k，默认 2k。 |

## 连续修改

- “换成 X，人和衣服不动”沿用输入顺序、人物特征与剧情，换 style，清除上一套画风图和旧画法备注。检查 scene 里是否残留前一风格的配色，与用户明确的保留项分开处理。
- “第二张的人放左边”沿用 pair 的 subject_images 和 people 顺序，positions 改为 ["画面右侧","画面左侧"]。若是 group 改站位，同时改 pose 为 stage，保持 source_positions 不动。
- “另一位怎么长得像我”先检查两条人物描述是否足够独立，并分别强调发际、脸型和眼镜归属。回到原始两张图，避免把错脸成图当作新身份依据。每次返修先预览。
- “只想看 CLAMP 的五套词，别扣钱”只运行 compare --styles clamp。选中一套不代表同意发图。若用户撤销待付费任务，作废对应确认并停止。
