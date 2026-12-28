# 把一张图做成一段动画

先读[分图和自带画风](roles.md)。图生视频分为固定首帧和重新构图两种。原样动优先保留人物和原有媒介。保持同一人物与画法但改场景，用 reference 和 source。仅借画法的新角色由 people、scene 指定。目标风格由用户图提供时用 custom。

## 判断素材角色

优先保留用户认可的成稿和人物关系。单人、双人的动作都要写清起点、路径与停下的理由。先辨认镜头里确实能看见什么。近景不强加画外手部，静态接触不让两个头随意分开。选定画风后读 [八种画风及原画动作参考](motion.json)，按原图重写不合场景的动作。不要让用户填 JSON。

| 请求 | 方案 | 检查 |
|---|---|---|
| 让刚才选中的双人图动，别改画 | frame，具体图片作首帧 | 锁定当事人选中的原图，保留构图、肤色、笔触，动眼神、呼吸或身体重心 |
| 让两张不同姿势的同一角色连起来 | frame，一张首帧和 last_frame | 开头、收尾同画幅，视角变化有合理动作过渡 |
| 看着照片画人，视频起始就是动漫 | reference，一个人或一张双人合照 | 图片引导外观，开场构图和还原度不保证逐像素一致 |
| 这两张独照的两人一起入镜 | reference，两张照片为 A、B | 不做首尾帧，不先合成静图，按顺序描述每人 |
| 先给我看看转绘 | 原有 image 或只比稿 | 不触发视频，不将生图确认用于视频 |
| 只有故事，直接做动画 | text-video，text | 不用额外生图，写明角色、空间和结尾 |

只给图片且目标含糊，先判断用户要画图还是动画。已明确要动画但确实看不出图的用途时，只问“这张图用来定开头、保留人物，还是只借画风？”用户明确后不要反复问。单次镜头过长或包含多个场景时先写出拆镜表并核算每项和总价。多镜逐个审批，不能自动续做。

## 动画方案字段

方案为 UTF-8 JSON，图片路径相对方案文件。可复制[双人湖边成稿示例](shot-frame.json)到项目，替换图片和描述。示例不附照片。使用[文字动画示例](shot-text.json)可直接离线试跑。

- mode 必填。frame 填 first_frame，可另写 last_frame。reference 可在 subject_images 放一张单人照或合照，或两张不同独照。可另加用户的 style_images 或用 style_ids 指定[内置原创样本](samples.md)。没有人物图但有画风图也可用 reference。text 不填图片。人物参考和边界帧互斥。每张输入图为本地 PNG 或 JPEG，最大 30 MB，短边至少 300 像素，比例在 2:5 至 5:2 之间。
- people 必填一或两个外观描述。positions 可填相同数量的站位，双人默认左 A 右 B。reference 单张合照可填 source_positions 指明原图站位。scene 描述景别、关系及场景，非首帧模式必填。keep 和 avoid 分别说明保留与排除项。
- style 可选 sakura、x、holic、babylon、clover、sailormoon、nana、inuyasha 或对应作品名。frame 还可省略或填 keep，始终以原图为视觉依据。reference 可用 custom 或 source。text 选一部作品。声音写在 sound 里，只是创作意图。需要绝对静音时先说明成片要验音轨或另行静音，不能承诺文本能关闭音轨。
- beats 是按时间排列的三条动作，脚本按时长标出起、中、收三段。短镜可用内置节奏，长于 10 秒请把每段动作按时长展开。明确指定动作时不要掺入不相干的默认动作。camera 说明固定、跟随或推拉及结束位置。
- duration 默认为 5 秒整数。resolution 默认 1080p。frame 跟随首帧，不写 aspect_ratio。reference 或 text 可以设置 16:9、9:16、1:1、4:3、3:4、21:9，默认 16:9。只支持一条连续镜头。不要擅自更改用户指定比例。

两张独照直接生成双人动漫示例，换成一张合照时保留两个人物描述和原图站位，将 subject_images 改为单项。

```json
{"mode":"reference","subject_images":["a.jpg","b.jpg"],"people":["栗棕短发，圆眼镜，白衬衫","深色长卷发，银色发卡，深蓝外套"],"style":"babylon","positions":["左侧","右侧"],"scene":"鲜黄色背景前，两人背靠背，时装半身近景。","beats":["A 侧目看向镜头，B 维持站姿","B 稍抬下巴，A 放松肩膀，衣领随重心轻动","两人视线落定，停在封面般清晰的剪影上"],"duration":5,"aspect_ratio":"9:16"}
```

## 先比较动画节奏

[双人动画示例](shot-trio.json)可在本地直接比较。这条命令不调用生成接口，不需要账号，不产生视频文件。

```bash
python3 "$S/studio.py" compare-motion --brief "$S/../references/shot-trio.json" --styles 美少女战士 NANA 犬夜叉
```

方案的 mode 决定是首帧、人物参考还是文字。比较时 --styles 替换方案中的 style，按输入顺序去重。只在 frame 中允许 --styles keep nana，这样可比较原有节奏和新节奏。已给 beats 则各款保留相同三段动作，不用默认动作覆盖。若想比较默认节奏且没有用户指定动作，另存一份不带 beats 的比较稿。人物、镜头和声音要求始终沿用。明确需要视频时把选中的一个代号写回独立方案，按下文核价确认。

## 可灵 B 端选型与执行

先读[区域、凭据与单项授权](runtime.md)。使用同一个 studio.py 脚本，保持同一工作目录和账号。视频授权与生图授权分开，付费确认、超时处理、原单查找、取消操作均沿用该流程。正式预览会读取账号状态；只写方案时只运行 --dry-run，不发请求、不触发绑定。

- model 可填 auto、4.5、4.0。auto 在国内区有相应动作近期授权证据时优先 4.5 Preview，否则先给出 4.0 方案和原因。离线 auto 不查凭据，所示模型只供预检。正式预览才决定选型。权限证据来自同凭据同类操作近 15 分钟回执或可信宿主 KLING_45_ACCESS 的对应区域、凭据摘要、时间和操作标记，不能自行伪造。明确指定 4.5 且权限未知时说明风险，不试扣、不换模型。区域不支持或明确拒绝则停止。
- 4.5 Preview 走 /image-to-video/kling-4.5-preview 或 /text-to-video/kling-4.5-preview，3 至 45 秒。首尾帧按顺序，参考图逐个写入 refer_image，并用对应 @id 说明用途。480p 为可选样片，单独计费，本包只交付样片，不自动转正片。
- 4.0 的 frame 用 /image-to-video/kling-4.0，reference 用 /omni-video/kling-4.0，text 用 /text-to-video/kling-4.0。本包 4.0 只出 1080p，3 至 30 秒。接口路径、计量、授权变化时先复核再预览。文档见 [4.5 图生视频](https://kling.ai/document-api/api/video/4-5-preview/image-to-video) 与 [4.0 视频](https://kling.ai/document-api/api/usage-guide/kling-4-0)。

先无报价运行一次以核对实际模型。取得当前账号、区域和输入类型对应报价后，填入 PRICE_MODEL（4.5 或 4.0）、TOTAL（本条总积分）、SOURCE（日期、规格、费率来源）。不可沿用图片积分或历史金额。text-video 用同样的参数。以下命令是独立步骤。

```bash
python3 "$S/studio.py" animate --brief shot.json --state jobs/shot.json
python3 "$S/studio.py" animate --brief shot.json --state jobs/shot.json --price-model "$PRICE_MODEL" --estimated-credits "$TOTAL" --price-source "$SOURCE"
```

给用户看完整提示词、素材分工、模型、区域、时长、清晰度、画幅、预计消耗和上传范围。仅在用户明确同意本预览费用后，在同一正式预览命令末尾加 --submit-approved "$REVIEW_ID"，只提交一次。有效期 15 分钟。更换模型、账号、素材、价格、动作或时长后重新预览。先查单和账单，再处理拒绝、超时或余额问题。[资源包与恢复](purchase.md)必须使用相应媒体和已核价模型。

```bash
python3 "$S/studio.py" collect --state jobs/shot.json --wait 60 --output results/shot.mp4
```

返回视频后看开场、动作峰值、结束前后，再连续播放。参考图模式检查开头有无短暂拼格，首帧模式检查瞬间变脸，双人检查配饰交换、遮挡穿插与同步眨眼。核对画幅、分辨率、实际时长、声音和账单。发现瑕疵先说明原始结果，保留原片，剪掉开头或重新制作需按用户选择处理。不能观看时标注未视觉验收。
