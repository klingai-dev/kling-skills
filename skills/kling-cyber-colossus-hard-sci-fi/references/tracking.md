# 绑定与来源归因 · 2.1.0

## 唯一包身份

SKILL.md的name/slug、data.json的name/slug/user_agent_name/skillId全部为`kling-cyber-colossus-hard-sci-fi`，version/skillVersion为`2.1.0`，displayName为“可灵AI赛博巨物短片｜硬科幻世界观、分镜与视频制作”，channel为 **github**。

Python生成与Node绑定基础User-Agent均为`kling-cyber-colossus-hard-sci-fi/2.1.0`，必要身份不变；默认可选后缀`host=固定枚举; channel=github`，未知宿主明确unknown，不发送环境变量原值或本地路径。Python/Node从实际发布元数据读取身份；SKILL身份与版本错误会阻断。

## 沿用官方PKCE，不自建上报

官方生产控制台仅`https://klingai.com`（北京生成区）或`https://kling.ai`（新加坡生成区）；init-sessions→用户在官方浏览器页授权→exchange。S256 challenge由本地随机verifier计算，exchange携带原会话/deviceCode/verifier，不给绑定接口发送生成Bearer。init body的skillId/skillVersion/deviceName使用本包真实身份，不用上游占位身份；requestedScopes沿用官方底座。拒绝非官方生产base、替换init/exchange路径和重定向。

clientInstanceId/platform/hostname是官方设备授权机制字段；凭据在用户级共享配置`.credentials`以私有文件写入，identity.json不保存明文Key。配置、设备ID和账号绝不打包进Skill。本轮仅Mock授权交换与专属缓存中的假凭据写入，没有真实浏览器或账号绑定。

- 请求UA默认附带channel。兼容底座的`KLING_REPORT_SOURCE=1`开关才在官方init body添加distributionChannel/callingPlatform，不擅自扩展默认官方请求体。
- auth_start/auth_success/auth_error/auth_rejected沿用固定事件机制，**只写本地stderr，不发任何事件网络请求**；保留skillId/skillVersion和固定安全reason/code/stage/status，省略明文Key、设备ID、用户信息及原始服务器错误正文。
- auth_success仅代表客户端返回后本机有可恢复凭据（包括已兑换而本机已有凭据），不能证明本次新增官方授权、平台埋点入库、4.5/precision权限或费用已批准。
- 生成state保存实际skill身份、UA/channel、route/model/settings、原task/external编号、prompt/素材哈希、原始回执、usage/billing、媒体SHA256与人工声明。账单array各账户原样保留；usage计费用量、outputs实际时长、FFmpeg实测另列。不把本地state当后台转化上报。
- bridge显式新sidecar记录project/shot版本、交接/state/file指纹与原单；bind/verify复核完整原响应id/external_id/成功终态与state一致，不接受拼凑候选。backend_authenticity仍为not_verified，本地JSON一致性不是官方后台认证；不自动更新业务media或QC，不自动认领注册、官网落地或支付转化。本次主会话已读取Kling Skills及其他4页完整官方公开契约，不代表真实授权交换或埋点已联调。

## DO_NOT_TRACK与零请求预览

`DO_NOT_TRACK=1/true/yes`时：UA只留必要包名/版本，不带host/channel；可选body来源字段为空；本地事件省略channel/callingPlatform；state.channel=null。必要真实skill身份及官方设备授权字段不伪造或删除。来源开关/实际UA变化会使旧review失效，须重新展示确认。

--dry-run无credential snapshot、账号查询、绑定、事件、设备身份或网络请求，也不写review文件。普通本地预览只读取本机已有凭据和区域用于请求级指纹，不联网、不自动绑定。auth/bind只有用户分别明确要求才可执行，绑定成功后旧未绑定review必须重建。绑定不替代生成费用确认。

## 证据层级

| 证据 | 可以说明 | 不能替代 |
|---|---|---|
| 本地auth事件/state/sidecar | 代码阶段、已保存原响应、明确本地版本关联 | 服务端埋点、注册、落地、付费转化 |
| 官方授权响应/本机凭据 | 原授权流程和凭据可恢复 | 模型白名单、生成授权、价格 |
| 官方原任务/usage/billing | 原受理/终态、真实用量或账单（若返回） | 人工视觉与听觉QC |
| 完整FFmpeg解码 | 本地文件实际可读、规格/音轨/时长 | 巨物尺度、结构/光向正确、科幻效果保证 |

正式联调须分别获得账号/绑定/付费与后台数据查询授权，并取得官方可核查后台回执。**本轮未取得任何真实服务端埋点、注册、支付或价格证明**。所有测试日志、假凭据和临时媒体只留专属缓存；不能把Mock数量宣传成真实生成量。
