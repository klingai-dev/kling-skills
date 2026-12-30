# 审片板、真实首帧、独立参考和一图多参

先看实际素材。明确每张图管什么、不能引入什么。一个人的正侧背仍只算一人。角色图管身份与衣色，场景图管空间和光向，道具图管形状、数量和归属，姿态图只借轮廓。相互冲突时优先保留用户指定的信息，影响身份或结局才合并询问。未看到图片就说清尚未核实，不猜左右。只做板或写词，到对应步骤即停。

| 需要 | 处理 |
|---|---|
| 真实首帧、首尾帧、必须连续开场、开头绝不能闪板 | 按真实画面承接，指定尾帧须抵达。不能用设定板占掉指定首帧。 |
| 多张独立人物、场景、服装等参考 | 默认保持分图，用 reference-video 和 1–9 张 refer_image，按上传顺序写 @id 和各自职责。 |
| 用户选择一图多参，把人物和场景汇在一张板上 | 先看板、对照位置、告知首帧闪板和耗时风险。选择后仅传板图一张作为 animate 的 first_frame，不另传原图、尾帧、画幅或独立参考。 |
| 联系表、审片九宫格、视频截帧、分镜草图 | 只用于对照。普通 review_board 不充当剧情首尾帧。原视频提帧另取授权。 |

## 本地制板

用户已给整板就按真实位置手工标注，避免再次拼版。需要制板且有 Pillow 9.1+ 时，用本地 PNG/JPEG，先清理不想带入的内容或换素材。工具不擦除原图文字、水印或背景，只做方向纠正、等比缩放、透明底合成和排版。清单路径相对清单文件，顺序从左到右再从上到下。权重 1–3 仅分配面积，重要角色可设 3。画幅支持 16:9、9:16、1:1、4:3、3:4、21:9。

```json
{"ratio":"16:9","images":[
  {"path":"blue.png","weight":3,"role":"青衣短发、衣色与白鞋"},
  {"path":"red.jpg","weight":3,"role":"朱衣高髻与黑鞋"},
  {"path":"stage.jpg","weight":2,"role":"戏台左红柱、右白灯和悬铃的位置"}
]}
```

将清单另存为 project/manifest.json，和示例中的三张真实图片放在一起。沿用[镜头写作](compose.md)中的全新 input.json。以下为另一份独立草稿。

```bash
python3 workflows/sheet.py --manifest project/manifest.json --out project/board
python3 workflows/compose.py --plan project/input.json --shot S02 --style wuxia --mode continuous --map project/board/map.json --out project/sheet-plan.json
python3 workflows/cinema.py prepare --plan project/sheet-plan.json --out project/sheet-orders
```

- 查看 sheet.png、map.json、prefix.txt。位置按最终排版写，xywh 是左上角像素与宽高。核实可辨识度、服色归属与角色数，板内左右不等于成片站位。太小就减少本镜素材。没有 Pillow 时可手工制同规格板和映射或继续独立参考，不静默改路线。
- 已有合适整板可用同名 sheet.png，映射含 size 数组、ratio、sha256、confirmed 为 false 和 panels 数组。每区含唯一 position、自然语言 role、实际 xywh。不得重叠。不写图片编号、@、协议标签。手工另核像素与画幅。
- 合成稿保留板图文件指纹，只在用户看过板图并认可职责和风险后，把目标镜头的 sheet.confirmed 改成 true，再导出到全新目录。这个确认仅针对素材，生成仍须按实际预览另行授权。改图或映射从原始新稿重建，重新确认。已有工单不直接改文件。
- 提示词先说明首帧设定板静默，下一帧直接全屏单场景。开场从剧情第一处动作写起，按剧情相对时间分拍，不让人物从各格飞出，不平移扫描版面。服务总时长仍含开头，不承诺切换帧号或自动补时。

## 人工验收

逐帧看原片开头至少 7–12 帧，若仍有残影，继续看到全屏稳定。回看第一秒、重拍、尾帧和声音起点，检查串角、重影、分屏、首动作丢失及错位。抽样拼图不能证明连续帧干净。通过时在原有人工 QC 顶层增加 opening，填实际 frames_checked、clean_from_start、audio_checked 和 note。原片闪板就记录对应检查为失败，不伪造通过。经同意才按实测首个干净帧另存剪辑版，保留原片，复看声音、动作、时长及相邻镜头。剪辑版单独交付和验收，不挂成原单，不自动重跑。
