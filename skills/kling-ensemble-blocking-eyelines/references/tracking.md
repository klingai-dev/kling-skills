# 绑定与对应归因说明 · 2.0.1

## 身份构造

SKILL.md name/version与data.json name/slug/user_agent_name/skillId、version/skillVersion统一为 `kling-ensemble-blocking-eyelines` / `2.0.1`；中文displayName为“多人对话戏站位与视线｜正反打不跳轴、眼神对得上｜可灵AI”，分发渠道github。Python和Node验证SKILL/data身份一致；冲突停止，不把旧包名或占位身份发往B端。

基础User-Agent为 `kling-ensemble-blocking-eyelines/2.0.1`，默认可选后缀为固定枚举host=...; channel=github。未知宿主明确unknown，不将环境变量原值或本地路径作为宿主名发送。环境信号同时出现时，绑定、请求与本地事件统一按 cursor、claude、codex、workbuddy、openclaw 的顺序识别。站位图、镜头表和场景 JSON 只保存在本地项目，不上报站位、镜号或返修原因。

## 官方PKCE与已有机制

沿用底座官方控制台 `/console/api/auth/skill/init-sessions` → 用户浏览器授权 → `/console/api/auth/skill/exchange`。init body的skillId/skillVersion来自真实包元数据，与User-Agent一致；deviceName使用包名。exchange沿用sessionId/deviceCode/codeVerifier，不擅自添加未经核查字段；其请求User-Agent仍为同一包身份。PKCE为S256，初始codeChallenge及交换codeVerifier按底座流程，不绕过用户浏览器授权。

clientInstanceId/platform/hostname为官方授权所需设备字段，保存于用户级共享私有配置，不随包打包。绑定、账号验证、模型权限、生成费用授权、后台埋点入库是独立行为，不能互相替代。

默认绑定User-Agent可带channel。只有旧底座兼容开关KLING_REPORT_SOURCE=1启用时，才在官方init body带distributionChannel/callingPlatform；本包不擅改官方契约，不新增自建埋点端点、第三方统计SDK、账号注册或支付事件。

已有auth_start/auth_success/auth_error/auth_rejected通过logSkillEvent固定写本地stderr，不发网络请求。事件统一skillId/skillVersion，可选channel/callingPlatform；安全字段仅reason/code/stage/status，不记录明文密钥、设备ID、用户名或原始服务端错误正文。

auth_success只表示本机流程结束且凭据已可恢复（也可能为会话已兑换而本机已有凭据），不是新增授权/服务端入库的证明，不代表4.5或precision已获权限，不代表生成费用已批准。auth_error仅固定阶段诊断。

生成state记录包身份、route/model/settings、唯一外部编号、任务ID、请求/素材哈希、原回执、usage/billing及人工QC；只是本地执行追踪，不是服务端埋点或注册/支付转化。镜头计划与连戏表单由业务层独立核对，不能把state.qc或技术passed当站位与视线的人工QC。

## DNT与零网络预览

DO_NOT_TRACK=1/true/yes时：User-Agent仅保留必要包名/版本，不带host/channel；可选来源body字段为空；本地事件省略channel/callingPlatform；state.channel=null。必要包身份与官方设备授权字段不因可选归因开关被伪造/删除。

--dry-run不保存review、不读取凭据快照、不查账号、不绑定、不发事件、不联网；普通本地预览只为请求绑定读取本机已有凭据/来源和区域，不启动bind或查询账号。auth/bind必须有用户单独明确要求。本轮身份/绑定请求/DNT均用Mock测试，不接真实账号。

## 证据层级

| 层级 | 可证明 | 不可证明 |
|---|---|---|
| 本地stderr/state | 到达某阶段、原回执已保存 | 服务端入库、官网落地/注册/支付量 |
| 官方绑定回执/本机凭据 | 对应绑定流程、本机凭据可恢复 | 4.5/precision白名单、费用已批准 |
| 原任务响应/usage/billing | 原单状态与真实用量/账单（仅返回时） | 人工画面通过，缺失账单时的金额 |
| 官方埋点后台回执 | 须独立取得可核查后台证据 | 本轮未取得，不能以stderr替代 |
| 官网落地/注册/支付统计 | 须独立授权并查官方统计 | 本轮不执行，不造事件 |

正式联调须用户分别授权并取得原账号/区域权限、后台归因回执和当日价格。公开官方契约、离线请求构造、真实账号权限、价格及服务端入库分别验证。本轮只证明本地构造/保护，不宣称真实上报、注册或支付转化。

新客户端的请求身份为 2.0.1。项目格式号与请求版本分开；历史记录保留原版本。场景 JSON、站位图、检查结果、看片记录和改稿均为本地资料，不作为新埋点发送。
