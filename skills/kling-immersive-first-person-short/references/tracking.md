# 绑定与对应埋点说明 · 2.0.0

## 统一身份

`SKILL.md` 的name/version与`data.json`的name/slug/user_agent_name/skillId、version/skillVersion统一为 `kling-immersive-first-person-short` / `2.0.0`；中文displayName为“可灵AI第一人称POV短片｜沉浸式故事与视频制作”，分发渠道为 **github**。

Python和Node生成/绑定请求的基础User-Agent均为 `kling-immersive-first-person-short/2.0.0`；可选后缀携带固定枚举 `host=...; channel=github`，未知宿主明确为unknown，绝不把环境变量原值/本地路径当宿主名发送。

## 只复用已有官方机制

沿用已核查B端底座的PKCE设备授权流程：官方控制台 `init-sessions`→用户浏览器授权→`exchange`。初始绑定体中的 `skillId/skillVersion` 使用真实包身份，`deviceName`也使用本包名称；`clientInstanceId/platform/hostname`是官方授权所需设备字段，保存在用户级共享配置中，**不随发布包打包**。没有新增自建埋点接口、第三方统计SDK、登记账号或购买动作。

- 绑定请求User-Agent默认携带channel；旧底座 `KLING_REPORT_SOURCE=1` 兼容开关才在官方init body附带 `distributionChannel/callingPlatform`，本包不擅自改平台契约。
- `shared/source.mjs` 保持来源解析与开关机制不变；本包元数据作为唯一业务身份配置来源。
- `auth_start/auth_success/auth_error/auth_rejected` 使用已有 `logSkillEvent` 固定事件机制，**只写本地stderr，不发网络请求**。事件统一 `skillId/skillVersion`，可选channel/callingPlatform；原因/错误码/阶段/状态只允许固定安全字段，不记录API Key、设备ID、用户名或原始服务端错误正文。
- `auth_success`当前语义仅说明绑定客户端流程返回后本机有可恢复凭据（也可能使用已兑换后本机已有凭据）；**仅本地有凭据不足以证明本次新增官方授权成功**，更不证明服务端埋点入库、4.5/precision权限或生成费用已批准。该事件只是固定本地阶段记录；`auth_error`是固定错误诊断，不冒充后台统计。
- 生成state含本包身份/version、实际route/model/settings、channel（DNT关闭时）、真实任务ID、外部编号、请求/素材哈希、原始回执、usage/billing和人工QC。usage计费用量与outputs.duration实际文件时长另列，billing array现金/积分/各余额账户原样保留，不合成金额。state是**本地执行追踪**，不是自建上报，也不自动互通POV output或九维人工QC。

## DO_NOT_TRACK与预览零请求

`DO_NOT_TRACK=1/true/yes` 时：User-Agent仅留必要包名/版本，不带host/channel；可选body来源字段为空；本地事件保留必要skillId/version但省略channel/callingPlatform；state不记录channel归因值。必要业务身份/官方设备授权字段不因可选来源开关而伪造或删除。

`--dry-run`没有任何账号查询、凭据快照、绑定、事件或网络请求；普通本地预览只为请求绑定读取本机已有凭据和区域，不启动绑定、不查询账号、不上报。auth/bind仅在用户单独明确要求时运行。本次所有网络/绑定/任务回执测试都使用Mock，没有访问真实账号。

## 不同证据层级不得混淆

| 层级 | 可证明什么 | 不能证明什么 |
|---|---|---|
| 本地事件/任务state | 脚本到达某阶段、实际提交/查询回执已保存 | 服务端埋点入库、官网落地量、注册量、付费转化 |
| 官方绑定响应/本机凭据 | 对应授权流程与本机凭据可恢复 | 4.5或precision已获白名单、已批准生成费用 |
| 官方任务响应/usage | 原任务受理、状态、真实用量（若返回） | 人工画面通过、账单金额（若没返回） |
| 服务端埋点后台回执 | 须独立取得官方可核查回执/后台数据 | 本轮未取得，不能以本地stderr替代 |
| 官网落地/注册/支付转化 | 须独立授权并查询平台官方统计 | 本轮不执行，不编造注册或支付事件 |

正式联调需在用户分别授权后核实账号、后台埋点回执和价格；本离线验收只证明身份/渠道/DNT和官方绑定请求构造符合本地底座，不证明真实上报、注册或支付转化。测试日志与临时运行媒体仅留在专属缓存，不进入发布包。
