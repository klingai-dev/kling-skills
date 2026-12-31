# 静态分镜｜B 端操作手册

Python 3.9+，人工开启设备授权需 Node 18+；本地标注只用标准库，浏览器审阅需有中文覆盖的字体；生成素材完整解码需 Pillow 或 FFmpeg。没有条件时先交文字与排版数据。每个项目放在独立目录，使用未占用的状态文件。选择 cn 或 sg 官方区域，禁止跨区重提。已有 API Key 由本机配置提供，不在聊天传递。只读核验账号、首次授权须分别获准。

在包目录用 `python3 scripts/studio.py` 后接：

- `auth`：用户明确要求才联网只读查凭据；不会探测4.5/precision权限。
- `bind`：用户单独同意才执行官方浏览器PKCE设备绑定；不是生成授权。
- `image --prompt-file FILE --state FILE [--reference PNG_OR_HTTPS --reference-id ID --reference-role ROLE（每图一组三参数，可重复）] [--aspect-ratio RATIO] [--quote-file JSON] [--dry-run | --submit-approved REVIEW_ID]`：默认1:1，固定single/n1/2k；参考≤10，每图提示词逐行@id职责与CLI一致，无参考时不要求三参数。
- `collect --state FILE [--output NEW_FILE] [--task-id ORIGINAL_ID] [--wait NONNEGATIVE_SECONDS]`：默认wait=0，仅查原单；task-id只用于核对/恢复原记录，不接受另一个任务。
- `cancel-review --state FILE`：只取消本地待确认预览，不取消远端任务。
- `accept --state FILE --result pass|rework --reviewer NAME [--note TEXT]`：pass须实际下载文件未变化、原成功终态、技术检查通过且人工备注非空。

只做底图时，先用 `python3 scripts/studio.py image --prompt-file project/art.txt --aspect-ratio 16:9 --state project/grid-v1.json --dry-run`；按目标画幅修改。需参考图时逐一核对提示词中的 @ref1、@ref2 与参考顺序、职责原文，并按序传入对应三参数；若尚未带 @ 标记，先将各行改为“@ref1 参考用途原文”再预览。无字底图不要让模型画箭头和中文。下单经单独授权后仅一次。`python3 scripts/studio.py collect --state project/grid-v1.json --output project/grid-v1.png` 下载原单；检查实际格式及分格。命令用实际文件名替代。排版只读已核对的本地图，流程见 [审阅板](board.md)。

## 4. 预览、绑定与费用

--dry-run零网络、零账号查询、无credential snapshot、无设备身份/事件/review文件；普通预览只读本地凭据与区域，不联网、不绑定。预览须完整展示route/model/API base、prompt/hash、材料来源/职责/哈希种类/检查状态、settings/options、任务数、费用类型/未知金额或报价、账号指纹、有效期、图像用途。

review有效期900秒，包身份/实际UA/DO_NOT_TRACK跟踪偏好、state路径、请求、素材、参数、区域、账号及来源、报价或白名单变化均失效。未绑定预览在绑定后必须重做。下一条用户明确批准本次完整请求及费用后才使用review_id；CLI字符串不是对话授权证据，宿主负责确认记录。先state原子落盘再一次POST；unknown原单恢复，不删state重发。

quote-file为当前route/model/region/resolution/输出规格匹配的有效JSON：currency=CNY/USD、unit=image、unit_price有限非负、source可追溯、quoted_at/expires_at为有效Unix秒。中文输出分别写人民币/美元、每张图片的单价和请求数量下的估算金额。没有有效报价则金额未知，不能说免费。最终billing各现金/积分账户原样保留，不用估算或文件时长制造账单。

