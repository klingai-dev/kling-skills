# 从巨物和环境两张独立图片到多图视频

以《阴影共同体》为例。命令从技能根目录运行。为每个项目分配独立工作目录，文件不要写入发布包。下文以 work 为例。只看分镜时做完第一节即结束。

## 1. 把分镜、模型正文和审阅资料分开

```bash
python3 workflows/storyboard.py init --direction peng_city_shadow --output work/design.json
python3 workflows/storyboard.py validate work/design.json
python3 workflows/storyboard.py export work/design.json --output work/plan
```

- 先看 storyboard.md 和 reference-images.md，再看 prompts.md。图片未就绪时 @K_REF、@C_REF 仅表示计划中的职责，不能冒充已上传。交接文件的 reference_gate 会显示缺图或待审。
- 写给模型的只有可见的主体、地标、动作、运镜和光影。世界观来源、科学局限、构图比例、质检项、声音及计费单独保存。时间和分辨率由程序传参。
- 双图项目用同一套巨物与环境；只有用户明确指定其他路线时才另建项目。不能因缺图、权限或价格改文生。用户已有合格素材时只补缺图。自定义项目从 user_colossus 建立，完整替换占位巨物、尺寸、结构、城市、人物、来源、摄影、每镜显式状态及分镜正文，再校验。K_REF.visual_brief 可指定构图，C_REF.visual_brief 写可重复辨认的空间地标。不要将鲲鹏设定带入新题材。
- 经确认的飞行方向、结构与地标在各镜继承。局部镜头只露出腹甲或翼缘，不为展示全貌破坏人物构图。所有新增设定应与用户核对。

## 2. 先制作缺少的图片

仅明确制作时，逐项展示下面两条命令的完整预览。单纯检查给命令末尾加 `--dry-run`，不会生成授权单。正式预览读取本地凭据状态，不发起生成。报价文件可用时对每项加入 `--quote-file` 并在提交时保持一致。

```bash
python3 scripts/dual.py run work/design.json --item K_REF --state work/K_REF.json
python3 scripts/dual.py run work/design.json --item C_REF --state work/C_REF.json
```

分别是 Image 4.0 单张、2K、16:9。展示两份完整正文、参考输入、任务数、规格、费用单位和金额。金额未知须明确说明，待用户明确接受。只对下一条消息中明确批准的项目，在原命令后追加 `--submit-approved REVIEW_ID`，每个编号只用一次。用户暂停、拒绝或取消就停止，未提交预览可用 `python3 scripts/studio.py cancel-review --state work/K_REF.json` 取消。过期重做预览。网络中断只查原单，不换 state 重试。

成功提交后分别查原单。以下命令须对应真实 state。未完成时仍用该命令续查，已下载不覆盖。

```bash
python3 scripts/studio.py collect --state work/K_REF.json --output work/giant.png --wait 60
python3 scripts/studio.py collect --state work/C_REF.json --output work/city.png --wait 60
```

## 3. 展示两图并审阅

|图片|应检查|不通过时|
|---|---|---|
|K_REF|一只主体，翼尖与尾部完整，头朝右，左右各六组引擎可分辨，蓝灰装甲、暖金检修线，背景无城市|记录具体缺陷，保留环境图，修改构图或提示词后单独预览本图|
|C_REF|一座空间连贯的城市，银色双塔、红斜撑连廊、三角广场位置清楚，左上日照，地面车辆可辨，天空无巨物、无预画阴影|保留巨物图，只修城市地标或光向|
|组合|材质、透视、光向能共存，均无文字、多视图拼贴或水印干扰|说明冲突，待人选择需要调整的一侧|

须展示文件并取得实际审图结果。每张生成图由真实审阅人确认后分别记录，REVIEWER、RESULT、NOTE 替换为本次真实值，RESULT 取 pass 或 rework。技术解码不等于审图，禁止代填。只有两张都通过后才能锁定。

```bash
python3 scripts/studio.py accept --state work/K_REF.json --reviewer REVIEWER --result RESULT --note NOTE
python3 scripts/studio.py accept --state work/C_REF.json --reviewer REVIEWER --result RESULT --note NOTE
python3 scripts/dual.py lock work/design.json --giant-state work/K_REF.json --city-state work/C_REF.json --output work/locked.json
python3 workflows/storyboard.py export work/locked.json --output work/ready
```

自有授权图片放在项目目录内，按图任选其一替换上述 lock 来源，例如 `--giant-owned work/giant.jpg --reviewer REVIEWER --giant-note NOTE`，另一图可用 `--city-owned work/city.png --city-note NOTE`。两张自有图共用审阅人。此入口只用于明确获准、已实际审阅的自有素材，禁止绕过生成图的回执和审图。只接受真实可解码的本地 PNG/JPEG。相同内容、颠倒生成记录、审图后被替换的文件均须停下。自有图的画面与职责是否匹配须由人判断。

## 4. 逐镜多图视频

```bash
python3 scripts/dual.py run work/locked.json --item S01 --state work/S01.json --dry-run
```

去掉 --dry-run 得到该镜正式预览。程序从同一项目拼出模型正文，顺序为 prompt、refer_image K_REF、refer_image C_REF。重新解码并比对两图内容，再进入原有授权流程。每镜分别展示完整预览，取得对应授权后才提交。不要拼接图板、混入首尾帧、用低层命令规避审图或将图片授权延用到视频。

《阴影共同体》时长为 9、6、12、13、10 秒，共 50 秒。S04 以停步触发中景切全景，模型切点需实际核对。可一次建议先审 S01，已通过的试拍可直接作为正片镜头。每镜用自己的 state 查单、下载、检查和绑定，未确认不自动扩片。已存在或状态未知的任务先查原单。

**相邻镜头核对**

- S01 → S02　影线触及平台后，衣领先暗，人物眼中最后一线天空消失。
- S02 → S03　抬眼方向切到桥栏反光，鲲鹏仍由左向右，地标左右关系不翻转。
- S03 → S04　红斜撑落入暗部，影线到达同一座广场，人物各自身份可辨。
- S04 → S05　沿共同视线升起，塔楼重见直射光，双翼没有增减或变形。

首帧起逐帧排查闪图和拼板。对照两张参考和上镜最后可用帧检查结构、地标、光线和尺度，核对声音。图片不能保证人物身份或几何精度。局部错误仅返修该镜，沿用原双图。若必须换图，保留原图与旧项目，另存新文件，从原设计稿重新锁定并列出全部受影响镜头，重新审查是否可复用，不批量重跑。见[运行说明](runtime.md)和[剪辑交付](剪辑交付.md)。
