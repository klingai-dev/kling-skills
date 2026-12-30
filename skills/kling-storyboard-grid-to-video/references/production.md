# 《末班车》｜把需求交给制作环节

## 先用一份小样说清楚

“从钟下跑到门边，然后在车里回望。”四格分配 1.5、2.5、2、2 秒。cut=cuts 允许切换机位；改成 continuous 必须把每一格改为同一路径的连续变化。beats 的 n 从 1 开始，end 是段内累计秒，不是本格时长。source=design 先出一张板，整张画布用项目 ratio；source=existing 先填 board 路径和 order。order=[1,2,4,3] 表示按时间播放原板左上、右上、右下、左下；原板编号与位置冲突先核读序。

### 整板当首帧（默认，route 不写就是 first_frame）

整板只作为首帧提交，走 animate（单首帧），不传画幅、不另传参考图，成片画幅由整板画布决定。因此整板必须满足：比例等于项目 ratio（误差 ≤0.01）；宽高各 300–4096 像素；单格短边至少 256 像素；文件 ≤30 MB；单格比例 = 成片比例 × 行数 / 列数，须在 0.4–2.5 之间，超限就换更接近方形的行列或拆分本段。板上不写数字、字母、角标、时间码、箭头或对白，只保留等大分格的细线；审阅用缩略图可以带标注，但不提交。

比例不符时不要拉伸或裁剪，先只在外圈补黑边并居中：

```sh
python3 scripts/sheet.py fit --input project/board-raw.png --ratio 16:9 --out project/board-16x9.png
python3 scripts/sheet.py check --plan project/plan.json --id G01 --board project/board-16x9.png
```

fit 只补黑边、不裁剪、不拉伸、不加文字或标记，超过 4096 像素或 839 万像素时等比缩小，不放大原图，不覆盖已有文件，需要 Pillow；check 不需要 Pillow，输出尺寸、单格大小、issues 与 passed。两者都是本地操作，不扣费、不上传；fit 结果仍须人工看图确认。

进入视频前，把定稿整板文件名写进该项 board，运行 `python3 scripts/flow.py fingerprint --plan project/plan.json --id G01`，核图后经用户定稿才把返回的 sha256 写入 approved_sha256。此命令本身不代表授权、验收或判断图片语义。换图重新核对。

视频提示词自动生成：开头是固定的 `REFERENCE SHEET` 段（首帧是参考板、静默且不属于成片、下一帧硬切第一镜全屏、计时从切点起算）；接着 Panel Map 按“第R行从左数第C格”说明每一拍的位置与构图参考；再写逐拍 Shot、机位、起止状态与动作，最后是禁止项（不从格中飞出、不平移扫视整板、不出现格线、编号、文字或分屏）。提示词里不出现 @编号、图号或文件名，总长上限 16000 字符，超限时精简正文或拆段。

### 多图参考（备选，route=references）

只有在用户明确需要整板之外再加独立参考图、并接受片头可能闪现参考板时，才在该项写 `"route": "references"`。这时整板作为 @board 参考图走 reference-video，提示词逐行写 @id 职责，按时间顺序用位置描述每一拍取自哪一格；画幅可用项目 ratio 或 sheet_ratio。路线切换须用户确认，不自动改。

无边框等分板可装好 Pillow 后执行 `python3 scripts/grid.py --plan project/plan.json --id G01 --source project/grid.png --order 1,2,4,3 --out project/check-v1`，生成时间顺序单格、mapping.json 和仅审阅用缩略总图；这是本地人工指定读序，不是 OCR，须将核准顺序同步回计划。画框不齐或有标题栏时不可直接等分。

## 不上传的第一步

把 examples/plan.json 复制到本地项目再改，素材路径相对该计划。项目编号 project、包名 skill、风格 look、固定画幅 ratio、总秒数 total、顺序 shots。每项 id 稳定，revision 从 1 递增；seconds 整秒，in/out 明写身份、视线、位置和道具。上下段不连续须注明 transition，明确是切场、省略还是刻意跳时。body 是给视频的正文；refs 各项用唯一英文 id、职责 role 和本地图 path；角色、场景、道具按首次出现排序。规划中可有待补图，发起依赖请求时必须完整解码。不可越过对应业务校验，直接用底层 CLI 规避审阅。

从包根目录运行，示例均不扣费：

```sh
python3 scripts/flow.py export --plan examples/plan.json --out project/table-v1
python3 scripts/flow.py request --plan examples/plan.json --id G01 --stage image --state project/G01-image-v1.json --dry-run
```

第一条只导出 CSV、计划快照和按编号的提示词；第二条只检查这一单元当前阶段。图像阶段只在缺板时用；单独资产照用 runtime 的 image 入口。整板设计提示词要求等大分格、格内无任何数字或文字、只保留细线。

## 一次只试一个单元

执行 `request` 时换为实际项目、镜号、阶段 image 或 video 和新版本 state；视频可加 `--resolution 480p`，默认 1080p。用 `--quote-file` 引用可追溯的报价。草案输出无授权号；移除 `--dry-run` 产生本地正式预览；只有在下一条明确授权后，原命令加 `--submit-approved REVIEW_ID` 一次。单元版本和上下文只写进本地状态，不进入生成正文。只用 `python3 scripts/studio.py collect --state 原记录 --output 新文件` 取回，不用 request 重发。未选样片不自动转为正式方案；本包未接入 480p 草稿转 1080p 的接口，不承诺无损转正。

## 开头检查与裁剪

下载原片后先逐帧看开头，不按固定帧数猜：

```sh
python3 scripts/opening.py inspect --input project/G01-take01.mp4 --out project/G01-take01-opening
```

默认抽前 12 帧（`--frames` 可设 1–60 扩大），写出 frame_01.png… 与 frames.json（每帧 n、pts_time、sha256）。逐张查看：首帧已是干净全屏剧情就不剪，直接交付原片；有参考板、格线或编号残留时，找到第一张完全干净的全屏帧（其 n 即要剪掉的帧数 X），把切点前一帧和这一帧给用户看，确认后才执行：

```sh
python3 scripts/opening.py trim --input project/G01-take01.mp4 --inspect project/G01-take01-opening --clean-frame 7 --confirmed-by "用户确认：第7帧起为干净全屏" --out project/G01-take01-clean.mp4
```

trim 要求 --confirmed-by 非空、抽帧范围完整覆盖 0 到切点每一帧、输出不覆盖已有文件；按帧 trim 并把时间戳归零，用 libx264 重编码（不是流拷贝，不只改播放起点），有音轨时同步 atrim。trim 自动复验：普通抽前 5 帧和加 `-ignore_editlist 1` 再抽一次，都要从所确认的干净帧开始（缩略图平均像素差 ≤8.0/255）、无黑帧，时长与音轨同步在容差内；不通过就不交付剪辑版、原片不动，回原片重定切点并换新文件名。结果写入 `<输出>.opening.json` 与 `<输出>.verify/`，列出剪掉的帧数、秒数和各项检查。也可单独复验：`python3 scripts/opening.py verify --input 原片 --trimmed 剪辑版 --inspect 检查目录 --clean-frame 7 --out 新目录`（不通过时退出码 2）。所确认的首帧已经干净（--clean-frame 0）时 trim 会拒绝并提示直接交原片。

工具只做像素近似、黑帧、时长和音轨检查，visual_qc 仍为 not_run，不能替代人工播放确认首帧干净、过渡自然、音画同步。原片与剪辑版分开交付，写明剪掉的帧数和复验结果；节拍与后续拼接从切点起算，剪辑版比提交时长短剪掉的帧数。

## 对照片段再改

`python3 scripts/frames.py --input 已下载片段.mp4 --out 新目录` 做七帧对照。依次填：镜号/时间、原计划、能看见的偏差、保留项、只改哪一个因素、影响到相邻段吗、需不需要新付费。视觉分析不可用写未检查；闪帧、动作速度、声音须逐帧或实际播放核验。成片里多出路人、文字或边框，先定位来自哪一格，改该格后重新出板并重新核对整板比例与单格大小；脸部或主体漂移就加大该格面积或补一张清晰正脸特写，并在正文写明关键外貌。只改字幕、排列或静音走本地剪辑；人物错位先核读序与参考职责，方向跳变先核出入点，失败只新建受影响单元 revision 与新 state，另行预览。人工过片才记录 accept。按实际可用时长写时间线，保留各原单和采用文件；取外部音轨须有授权。详见运行手册。
