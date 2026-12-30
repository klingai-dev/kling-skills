# 站位图与轴线视线检查

`workflows/blocking.py` 在本地把场景 JSON 画成彩色俯视站位图，并按几何关系检查轴线、视线、左右关系和遮挡。零网络、不查账号、不花钱。它只检查规划，生成后的画面仍须人工逐镜核对。

## 1. 用户不需要写 JSON

用户给剧本或文字描述即可。Agent 起草场景 JSON，先用文字确认站位，再运行工具。坐标是估计值，按房间尺度合理放置即可，不必精确。

## 2. 命令

```bash
# 只检查，不写文件
python3 workflows/blocking.py check --scene project/scene.json
# 出站位图、镜头表、报告和每镜提示词草稿
python3 workflows/blocking.py render --scene project/scene.json --out project/blocking-v1
# 本机有 Pillow 时可加 --png；没有就只出 SVG
python3 workflows/blocking.py render --scene project/scene.json --out project/blocking-v1 --png
```

输出目录已存在且非空时拒绝覆盖。改版用新目录（blocking-v2），旧版保留。

| 产物 | 用途 |
|---|---|
| `blocking_<节拍>.svg/.png` | 每个节拍一张俯视图：彩色人物、朝向、视线虚线、红色轴线、机位与视野扇形 |
| `shots.csv` | 镜头表：画面从左到右、前后景、视线、轴线侧、检查结果 |
| `blocking_report.md` | 场次概况、问题清单与改法、每镜提示词草稿 |
| `prompts/<镜号>.txt` | 每镜提示词草稿，可修改后交给执行入口 |
| `check.json` | 机器可读的检查结果 |

## 3. 场景 JSON 要点

完整样例见 `examples/living-room-three.json`。

- 坐标：俯视，原点在房间左下角，x 向右，y 向上（图上方是远墙），单位米。角度 0 度指向右，逆时针为正。
- `characters`：id、中文名、颜色（#RRGGBB）、外观描述。
- `beats`：每个节拍的站位 `positions`、视线 `looks`（角色 id、`point:x,y`、`camera` 或自由文本如“地面”）、说话人 `speaking`、视线轴 `axis`（两个角色）、道具 `props`。
- `shots`：镜号、所属节拍、类型（含“反应”视为反应镜头，含“插入”或“空镜”视为插入镜头）、机位 `camera`（x、y、aim、fov）、运镜、时长、表演任务 `acting`、参考图 `references`、越轴说明 `cross_axis.reason`。

可选镜头字段均写在对应的 shot 内，示例见 [SH03 和 SH05](../examples/living-room-three.json)。

- `dialogue` 按发言顺序排列，例如 `[{"who":"lin","to":"zhou","language":"普通话","text":"你看过了？","reaction":"周屿等她说完，才抬眼看向她"}]`。who、to 使用在场角色 id，text 保留完整原句。language、tone、reaction 可省略。不要替用户补台词。
- `opening` 写真实开场或人物运动前的状态。有这个字段时，图上的站位、姿势与视线表示落点，工具会先写开场与动作再写落点。几何检查只核对落点，途中遮挡须另查。
- `end_state` 写可见结果，`props` 可覆盖本节拍的道具描述，填空字符串可省略这个镜头看不到的道具。没提供这些字段仍可按旧格式渲染。

## 4. 检查项与读法

| 级别 | 内容 | 怎么改 |
|---|---|---|
| error | 结构错误：未知角色、重复编号、视野角超出 10–120 度、颜色格式错 | 修正 JSON，不出图 |
| warning | 越轴且未说明 | 把机位移回参考侧，或补写五种合法越轴方式之一 |
| warning | 正反打视线方向相同 | 检查两个单人镜是否在轴线同侧 |
| warning | 相邻镜头两人左右互换 | 同上；若是有意越轴，补说明 |
| warning | 可能遮挡 | 拉开两人的横向距离，或换机位 |
| warning | 直视镜头 | 剧情片一般避免；刻意如此需说明 |
| note | 机位在轴线上（中性镜头）、轴线重建、已说明的越轴、说话人不在画内 | 确认是否符合意图 |

图中机位颜色：绿色合规，红色越轴未说明，橙色已说明越轴，灰色在轴线上。

## 5. 边界

- 几何计算只看平面位置和视野角，不考虑镜头高度、人物身高与家具遮挡。
- 提示词草稿需要结合剧情润色。用户提供的对白按镜头填写，纯视觉稿把原台词留在场记。
- 检查通过不等于生成画面正确。生成后按[看片复查](review-continuity.md)逐镜核对。
