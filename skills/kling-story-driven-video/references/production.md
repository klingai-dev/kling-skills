# 《末班车》｜把需求交给制作环节

## 先用一份小样说清楚

“她赶上了车，却没等到送她的人。”4 秒让人看懂她要赶车，6 秒给最难的跨门动作，5 秒留给车内回头。表中 S01 用 direct，可填 refs 保持身份；S02 用 keyframe，frame 是起始画面，不把整串动作塞进去。S03 的 verbatim=true 将 body 作为原文；若有多图，职责行在正文外，原文不得含未匹配的 @引用。verbatim 不补风格和首尾说明，必要信息先请用户确认。去除首尾空白，正文不重写。关键帧模式 refs 只在制图阶段用，视频只传首帧、可选同构图比例尾帧 last；要用多图需重选路径。首帧与目标画幅不符先停。

示例总计 15 秒，若做全片且其他资产齐备，是 1 张起始帧和 3 段视频，不含配音。只试中间跨门动作时先出 S02 图，不生成前后镜；若用户提供首帧就少一张。对连续性要求高时先定主体正侧背、手箱颜色和站台方向；用参考图而非仅靠重复名字。

## 不上传的第一步

把 examples/plan.json 复制到本地项目再改，素材路径相对该计划。项目编号 project、包名 skill、风格 look、固定画幅 ratio、总秒数 total、顺序 shots。每项 id 稳定，revision 从 1 递增；seconds 整秒，in/out 明写身份、视线、位置和道具。上下段不连续须注明 transition，明确是切场、省略还是刻意跳时。body 是给视频的正文；refs 各项用唯一英文 id、职责 role 和本地图 path；角色、场景、道具按首次出现排序。规划中可有待补图，发起依赖请求时必须完整解码。不可越过对应业务校验，直接用底层 CLI 规避审阅。

从包根目录运行，示例均不扣费：

```sh
python3 scripts/flow.py export --plan examples/plan.json --out project/table-v1
python3 scripts/flow.py request --plan examples/plan.json --id S01 --stage video --state project/S01-video-v1.json --dry-run
```

第一条只导出 CSV、计划快照和按编号的提示词；第二条只检查这一单元当前阶段。图像阶段只在缺关键帧或缺板时用；单独资产照用 runtime 的 image 入口。进入视频前，把已采用的关键帧或整板文件名写进该项 board，运行 `python3 scripts/flow.py fingerprint --plan project/plan.json --id S01`，核图后经用户定稿才把返回的 sha256 写入 approved_sha256。此命令本身不代表授权、验收或判断图片语义。换图重新核对。无图直出不做此步。

## 一次只试一个单元

执行 `request` 时换为实际项目、镜号、阶段 image 或 video 和新版本 state；视频可加 `--resolution 480p`，默认 1080p。用 `--quote-file` 引用可追溯的报价。草案输出无授权号；移除 `--dry-run` 产生本地正式预览；只有在下一条明确授权后，原命令加 `--submit-approved REVIEW_ID` 一次。单元版本和上下文只写进本地状态，不进入生成正文。只用 `python3 scripts/studio.py collect --state 原记录 --output 新文件` 取回，不用 request 重发。未选样片不自动转为正式方案。

## 开头检查（多图参考镜头）

关键帧模式只传首帧（可选尾帧），首帧就是画面本身，无需剪片头。用多张参考图直接拍的镜头（direct + refs，走 reference-video）可能把参考图或拼板带进片头：下载后先逐帧看开头，不按固定帧数猜：

```sh
python3 scripts/opening.py inspect --input project/S01-take01.mp4 --out project/S01-take01-opening
```

默认抽前 12 帧（--frames 可设 1–60），逐张查看 frame_01.png…；首帧已是干净全屏剧情就不剪。有残留时找到第一张完全干净的全屏帧（其 n 即剪掉的帧数 X），把切点前后两帧给用户看，确认后才执行：

```sh
python3 scripts/opening.py trim --input project/S01-take01.mp4 --inspect project/S01-take01-opening --clean-frame 7 --confirmed-by "用户确认：第7帧起为干净全屏" --out project/S01-take01-clean.mp4
```

trim 须 --confirmed-by 非空、抽帧范围覆盖 0 到切点每一帧、输出不覆盖；按帧裁剪、时间戳归零、libx264 重编码（非流拷贝），有音轨同步 atrim；自动用普通抽帧和 -ignore_editlist 1 两种方式复验前 5 帧（从干净帧开始、无黑帧）、时长与音轨同步，不通过则不交付剪辑版、原片不动。结果写入 <输出>.opening.json 与 <输出>.verify/。可单独复验：`python3 scripts/opening.py verify --input 原片 --trimmed 剪辑版 --inspect 检查目录 --clean-frame 7 --out 新目录`（不通过退出码 2）。首帧已干净（--clean-frame 0）时 trim 拒绝并提示直接交原片。工具结论 visual_qc=not_run，仍需人工播放确认；原片与剪辑版分开交付，写明剪掉帧数和复验结果。

## 对照片段再改

`python3 scripts/frames.py --input 已下载片段.mp4 --out 新目录` 做七帧对照。依次填：镜号/时间、原计划、能看见的偏差、保留项、只改哪一个因素、影响到相邻段吗、需不需要新付费。视觉分析不可用写未检查；闪帧、动作速度、声音须逐帧或实际播放核验。只改字幕、排列或静音走本地剪辑；人物错位先核参考职责，方向跳变先核出入点，失败只新建受影响单元 revision 与新 state，另行预览。人工过片才记录 accept。按实际可用时长写时间线，保留各原单和采用文件；取外部音轨须有授权。详见运行手册。
