# 三个业务示例（不付费、不联网）

## 1. 两人咖啡馆纯策划

```bash
python3 workflows/cinema.py validate --plan examples/cafe-plan.json
python3 workflows/cinema.py prepare --plan examples/cafe-plan.json --out project/cafe-orders-v1
```

完整三镜、12秒，含用户事实、原文台词、九维、素材职责和空间连续性卡。这里的角色/场地是示例简报事实；素材都是待提供，不代表真实用户资产。输出零网络、零生成；每镜标出素材和依赖阻塞，不创建伪任务/伪结果。第二镜首帧是另行确认的单人最终构图，而非场景全景/拼板。

## 2. 可选代表性主镜，未来单次授权

```bash
python3 workflows/cinema.py prepare --plan examples/cafe-plan.json --shot S01 --out project/representative-v1
```

只导出S01的5秒工单。先由用户提供并确认林、明、咖啡馆素材，再将来源改成真实local/HTTPS、状态改成ready。选择代表镜头不等于批准付费。执行层展示本镜真实素材指纹、当前账号原记录、route/model/action、秒数、报价和声音意图；下一条用户明确批准才提交一次。没有真实报价就写“价格未知，视频按输出秒计费”，不把例子当实际费用。本例不执行提交。

## 3. 连戏指定返修与装配

真实媒体生成并下载后，复制空证据模板，填写真实原单/原body/下载来源，挂接每镜并逐镜人工看听。不要在模板上批量填passed。

```bash
python3 workflows/cinema.py attach-state --plan project/plan.json --runtime project/runtime.json --shot S02 --state project/S02.state.json --media project/S02.mp4 --evidence project/S02.evidence.json
python3 workflows/cinema.py qc --plan project/plan.json --runtime project/runtime.json --shot S02 --review project/S02.qc.json
python3 workflows/cinema.py revise --plan project/plan.json --runtime project/runtime.json --shot S02 --patch project/S02.patch.json --reason '2.3秒杯未接触桌面即松手，只返修S02'
python3 workflows/cinema.py prepare --plan project/plan.json --runtime project/runtime.json --shot S02 --out project/S02-orders-r2
```

patch至少含完整新prompt，也可含更新的nine/continuity等允许字段。执行层另行预览和用户授权后只制作S02 r2；重新挂接/QC后复看S01→S02、S02→S03。S01/S03已通过媒体可复用，不自动重生成。所有当前镜头与接点通过后：

```bash
python3 workflows/cinema.py assemble --plan project/plan.json --runtime project/runtime.json --out project/delivery-v2 --audio-policy mute --cover
```

不在示例目录伪造真实线上state。`workflows/test_cinema.py`用独立测试目录内本地色卡和明确合成原单验证完整挂接/QC/返修/装配链路；测试回执不是线上认证，色卡不是电影视觉验收结果。运行前明确设置`CINEMA_TEST_TMP`到独立可写测试目录，不在原素材或正式成片目录运行。
