# 游线制作说明｜内嵌执行器的项目入口

示例从安装包目录运行，`PROJECT` 代指包外、未存在的新目录，`PLAN` 代指该目录当前最新的 `tour-v1.json` 或后续版本。用绝对路径并作为独立参数传递，自然语言不得拼成 shell 命令。未取得授权只执行离线步骤。参数遵循[执行策略](kling-execution-policy.md)与[运行手册](runtime.md)。

## 1. 不联网出路线

```bash
python3 workflows/tour.py new PROJECT --theme moon --look night
python3 workflows/tour.py show PLAN
```

- 默认 classic / 16:9 / 5镜 / 每镜5秒 / 1080p / 独立文生图。主题 moon 月门、falls 云瀑、pine 巨松、jade 镜池、hall 柱廊、garden 花庭、bridge 悬岛、peak 孤峰；如果用户要另一版，先排除上一条已用路线。look=dawn 晨金、night 银蓝、dusk 暮金。`--brief` 只附加精炼、无冲突的共通美术要求，不会自动解析小说或重写每站。
- 灵活例：另一个新项目 `new PROJECT --mode flex --theme moon --look night --count 3 --order FHM --seconds 5 --ratio 9:16 --empty --source text`。即崖廊云瀑→露台孤峰→月门巨月。只有一个镜头就 `--count 1`。文字直出不增加图片；要先做首帧就用 `--source generate`。`--resolution 480p` 属独立样片，不自动升级。`--seconds` 仅3–45整秒。手动分配不同秒数时在首个预览前将场景词和运动词一并改准，逐镜相加。
- `--order` 使用 P 松、M 月、F 斜廊云瀑、D 横墙云瀑、H 露台孤峰、J 天阶、W 镜池、C 柱廊、G 花庭、X 悬岛；F/D 主景相同不能同用。`--count` 须匹配。五镜均须保留一种主景一类构图，经典版须含露台。默认示例可见[路线样例](../examples/路线样例.md)。
- 路线是草稿，首次执行前须将用户实际地标、人数、光线和机位同步到 `shots` 的 title/space/frame/wonder/activity/move/link 和英文 still/motion。`show` 输出初始总量，不代表剩余付费量。来源 generate 每镜一图一视频；text 每镜一视频；existing 每镜用合格首帧一视频。先扣除原单已制作、仅供查看、未获批准的项。不可把全部计划一次授权。计划一旦预览不得直接覆盖。

## 2. 采用现图、试拍与返修

- `adopt PLAN S01 --file FILE --rights --note NOTE --motion MOTION`（前缀为 `python3 workflows/tour.py`，下同）。仅灵活模式；使用已经明确有权且已通过目视检查的本地 PNG/JPEG，NOTE 写所见主体和保持项，MOTION 写与实图匹配的完整运动词。先把原卡片改到与实图一致再采用；不同景别或场地要先重排方案。画幅跟随首帧，拒绝明显比例不符；记录原图摘要。没有授权不得填写 `--rights`。本步骤不上传、不生图，返回新计划路径。
- 多镜计划先试拍其中一镜（例如 S03），通过后直接保留该镜，不用再拍同一镜。经典试拍先通过整组首帧；若只要一镜并且希望不做另四张，明确改为灵活模式。独立单镜以后新增多镜不自动迁移任务；经批准可用已验收片段另排本地剪辑，保留其原项目和任务证据。
- `revise PLAN S03 video --prompt FULL_MOTION`：替换完整运动提示词，视频版本 vv 加一，图片 iv 不变。`revise PLAN S03 image --prompt FULL_STILL`：改画面使 iv、vv 一起升级；旧视频不能当新结果。text 路线修改场景词不新增图片任务。已采用图片用 adopt 换图。更改后使用返回的新版项目，不复写旧计划和原单。若有未决订单先查原记录，未用预览须明确作废。经典模式换版本后需重新确认五图（可沿用未改变的合格图），接点与时间线也重验。新任务单独展示和授权。

## 3. 一次只处理当前一项

1. `item PLAN S01 image` 只做离线检查；`item PLAN S01 image --preview` 才建立本地确认单；有报价时在所有对应命令中传同一 `--quote-file FILE`。返回 state 是本项唯一原单路径。视频用 `video` 替换 `image`。先展示完整预览，不要把凭据和签名链接发出去。需绑定时另获明确同意，再重新预览。
2. 只有下一条明确接受该项素材、提示词、参数、费用及任务数后，在相同命令中**用** `--submit-approved REVIEW_ID` **替换** `--preview`，一次。预览有效15分钟。返回结果不确定只查原单。已存在 state 不得改目录再发。严禁把计划生成、预览和提交写成一键循环。
3. 获准后 `python3 scripts/studio.py collect --state STATE --output NEW_FILE`。使用实际文件后缀；下载或解码异常先排查。目视通过后 `python3 scripts/studio.py accept --state STATE --result pass --reviewer NAME --note NOTE`；未过改为 rework，记录镜号、时间与问题。不得虚构审核者或观察。
4. 经典五张都通过且用户已确认整组，才执行 `frames PLAN --by NAME --note NOTE`。记录构图、主景、雅事、固定元素和五张采用关系。经典的 `item PLAN S01 video` 会检查这份结论、五张原图、原单、生成请求和当前哈希。灵活先图后片只查本镜。只有合格的当前首帧可进入视频请求。视频同样逐镜预览、批准、下载、人工验片。
5. 本游线项目直接比对提交的请求体、原任务与媒体，不需要通用 bridge 文件；其他独立项目不能冒充本游线。对本地修改的证明有边界：原始 JSON 不是官方签名，服务端真伪须另获授权查原单。

## 4. 收片，不是再次生成

- 实际逐镜看过、核对全部接点后，`joins PLAN --by NAME --note NOTE`，NOTE 写每一处衔接、风向和停留结论；单镜记录首尾。`timeline PLAN` 复核输入，输出按原序的静音直切时间线。时间线不是成片。只读的旧确认若因重下载失效，应保留原记录，人工核对后执行 `recheck PLAN` 仅递增项目版本，不改图、视频版本和原单，在新版本重做确认，禁止伪造通过或为了刷新而重新收费。已有通过的镜头无需重拍。
- 本地成片前再次执行 `timeline PLAN`，核对所有媒体未变后使用 `python3 scripts/assemble.py build --plan TIMELINE --output NEW_MP4 --cover-at 1`，无需封面则省掉最后参数。输出技术规格不等于原模型原生分辨率。源片时长不足、混用清晰度、异常画幅均先停。工具可能等比补边，人工检查黑边；不拉伸。需原声、外部音轨、字幕或另改切点时先展示新方案，经同意另建时间线并重审，不修改已核对的默认版。实际播放后才交付。
- 所有 stages 的状态按原任务展示：无生成／待确认／处理中／待查／失败／文件到位待验／采用。`scripts/ledger.py --dir PROJECT/jobs --output NEW_MD` 生成私有索引，发给用户前剔除敏感路径。未拿到真实用量就说未知，不写零费用。
