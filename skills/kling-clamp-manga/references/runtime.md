# 可灵 B 端账号、图片与查单

本页的账号、确认有效期与查单规则适用于图片和视频。视频参数、报价和命令见[动画执行](animation.md)，首次单独绑定且目标是视频时用 bind --package-media video。

在用户的项目目录执行。S 指向安装包内 scripts 目录的绝对路径。使用新的任务文件名，照片和方案由用户保留，回执放在项目中。每个命令单独按状态运行，禁止把确认和生成串成无人值守脚本。

## 凭据与区域

- Python 3.9+。可用宿主安全注入的 KLING_API_KEY，不在聊天或文件中索要、展示密钥。系统密钥库是另一种授权方式。首次浏览器绑定需要 Node.js 18+，macOS 用钥匙串，Windows 和 Linux 需 Python keyring 及可用的 Windows 凭据管理器或 Secret Service。不回退明文存储。
- KLING_REGION 为 cn 或 sg。沿用已有区域配置，未配置的客户端默认为 cn，真实发送前核对区域及凭据，不能用语言推断或跨区试探。业务域名分别为 api-beijing.klingai.com 与 api-singapore.klingai.com。绑定仅访问相应可灵官网。授权会传递包名、版本、随机设备编号与平台，并在同一系统用户、存储根和区域内共享安全凭据。DO_NOT_TRACK=1 可关闭可选渠道和宿主字段。渠道由安装包的 data.json 确定。
- 只在用户要求真实制作且需要核验账号时运行 auth。绑定先征得同意。没有任务单独绑定可用 bind，有创作草稿优先按[首次绑定与恢复](purchase.md)执行。绑定不计作付费确认。正常预览只读本机凭据，不向生成接口上传。

```bash
python3 "$S/studio.py" auth
python3 "$S/studio.py" bind
```

## 核价与正式预览

可灵 Image 4.0 标准单图接口按输入参考张数和输出规格核价。纯文 0 张参考，单人照或双人合照 1 张，两张独照 2 张。输出均为 1 张。不同风格的成图各是一笔独立任务，每笔都计算本次参考输入。使用当前区域、账号和合约对应的费率。资源包的余量不能证明单价。

国际站公开单价示例中，单张 2K、4K、8K 输出分别为 16、24、40 Units，参考图每张 0.8 Units。[国际站图片计费表](https://kling.ai/dev/pricing?scrollTo=image-package&packageFilter=flagship-trial) 仅供对照。sg 预览里的 international_list_example 不能作为已核实账号报价，不移用至国内区。费用参数由宿主核实后传入，本包不会自行查询合约价格。TOTAL 为本次参考图与输出合计的正数积分，SOURCE 写明账号适用的区域、规格、输入数量、单价来源和日期，勿写密钥或网址。

```bash
python3 "$S/studio.py" image --brief brief.json --state jobs/art-01.json --estimated-credits "$TOTAL" --price-source "$SOURCE"
```

缺报价时可同时省去两个费用参数，只能准备方案。needs_bind 需处理账号，needs_price 需核价。awaiting_confirmation 才能展示可确认稿。展示全部提示词、参考文件及人物对应关系、区域与模型、画幅、清晰度、图片张数、总积分及依据，并明确提交将把文案和选定照片发送到可灵。只展示用户需要的信息，review_id 和签名由宿主保管。用户明确同意后，仅在刚才的正式预览命令末尾追加以下参数。

```bash
python3 "$S/studio.py" image --brief brief.json --state jobs/art-01.json --estimated-credits "$TOTAL" --price-source "$SOURCE" --submit-approved "$REVIEW_ID"
```

编号有效期 15 分钟，同一请求只能用一次。预览指纹含账号、区域、请求内容、图片字节、报价与状态路径，重看相同预览不续期。改稿先撤销旧授权，再准备新稿。只有未提交的普通预览可用 cancel-review。购买恢复另按对应流程取消。

```bash
python3 "$S/studio.py" cancel-review --state jobs/art-01.json
```

## 查询与下载

[官方生图接口](https://kling.ai/document-api/api/image/4-0/image-generation) 使用 POST /image-generation/kling-4.0，contents 包含文字和按序命名的 refer_image，图片在提交时以 Base64 发送。settings 固定 result_type=single、n=1。[使用指南](https://kling.ai/document-api/api/usage-guide/kling-image-4-0) 说明了图像引用、输出和查询。GET /tasks 按任务号或外部编号查单。

```bash
python3 "$S/studio.py" collect --state jobs/art-01.json --wait 60
python3 "$S/studio.py" collect --state jobs/art-01.json --output results/art-01.png
```

- 查询成功只显示状态和计量，不在聊天暴露临时下载链接。使用 --output 保存到未占用的本地路径，下载为原始字节，不转码。检查实际文件类型与扩展名是否一致，必要时改名。交付用户可打开的路径和实际可核实的内容。
- submitted、processing、not_yet_visible 或 submission_unknown 只用原记录续查。提交中断也保留原记录。服务端未回显外部编号时不能猜号。可在控制台核实后加 --task-id 指定原系统任务号并校验归属。下载失败只重试下载。
- failed、超时、明确拒绝或账单不明都不自动重发。1101 核实后付费账单，1103 核对模型权限。1102 先查是否受理或计量，见[恢复处理](purchase.md)。只有人工核清未决任务未受理且未扣费，才可对原记录运行 reconcile --state 原记录 --confirmed-checked 原追踪号。该命令只解除未决保护，不能生成或恢复过期授权。
- 服务端未返回扣量时标为待核账单。成图已就绪但无法查看时明确说明，不声称通过人物相似度或手部验收。
