# Skill身份、渠道与归因 · 2.0.1

## 本包固定身份

| 字段 | 来源与值 |
|---|---|
| SKILL name / slug | kling-asset-production-master |
| 公开展示名 | 可灵AI创作资产工作室｜角色设定、商品套图与场景资产 |
| SKILL version | 2.0.1 |
| data.json.user_agent_name | kling-asset-production-master |
| data.json.channel | github |
| data.json.version | 2.0.1；与SKILL保持一致，运行版本从SKILL读取 |
| 绑定skillId | data.json.user_agent_name；缺失时使用SKILL name |
| 绑定skillVersion | SKILL version |
| User-Agent基础值 | kling-asset-production-master/2.0.1 |

名称不使用共享供应商占位符。保留旧slug以延续商店身份和历史归因；中文展示名优化不导致skillId变化。渠道包只能使用实际分发渠道，不得虚报渠道。本包用于GitHub渠道。

## 已接入的三层记录

1. **账号绑定请求**：向可灵对应区域的`/console/api/auth/skill/init-sessions`提交必要skillId/skillVersion，以及授权所需clientInstanceId、deviceName、platform、hostname、requestedScopes和PKCE codeChallenge；交换阶段沿官方流程完成。它让服务端能够识别发起授权的具体Skill，但本地构造成功不等于真实绑定成功。
2. **业务请求User-Agent**：绑定、账号检查、生成和查单使用本包名称／版本。开启来源时附实际宿主与channel，例如`kling-asset-production-master/2.0.1 (host=cursor; channel=github)`；未知宿主不猜测。业务API使用`Authorization: Bearer`，凭据不写日志。
3. **本地执行记录**：授权开始`auth_start`、未完成／超时拒绝`auth_rejected`记录于本地stderr；任务state保留实际模型、route、task_id、状态、人工QC、usage与billing。它们用于排查和交接，不是新建的远程分析服务。

## 可选来源关闭

`DO_NOT_TRACK=1`（也接受true/yes）关闭User-Agent中的host/channel，以及绑定请求中可选distributionChannel/callingPlatform；本地auth_start同样不记录这两项。必要skillId和skillVersion仍保留，不影响真实授权。不要把这个开关解释为“所有授权字段完全匿名”。

## 不混淆漏斗与费用

| 观察 | 可以判断 | 不能据此推断 |
|---|---|---|
| GitHub公开下载数 | 页面展示的下载热度 | 独立用户、绑定用户、付费用户或收入 |
| 本地auth_start | 启动过授权流程 | 官网落地、注册、授权成功 |
| 成功授权与服务端凭据 | 当前账号已完成对应授权 | 已购买套餐或已生成 |
| submitted / task_id | 原付费请求已受理／可续查 | 媒体已完成、人工合格或最终账单 |
| succeeded / 实际文件 | 接口任务完成／文件已取回 | 角色或产品事实通过验收 |
| usage / billing | 服务端真实返回的计费与用量字段 | 未返回的价格、币种、现金收入 |

官网落地、注册完成、资源包购买、充值、付费完成等事件属于服务端真实业务链，本包**未新增其服务端实现**。如要经营看板，需由团队接入对应服务日志并统一去重口径；不能仅靠Skill内本地事件宣称已经端到端上报。

## 发布前与真实联调检查

- 每渠道核对name/slug、data.user_agent_name、version、绑定skillId/Version与UA一致。
- 离线检查绑定请求构造、来源开关和事件脱敏；不向真实账号发起绑定。
- 经用户单独批准后再验证真实绑定与服务端可检索到的skillId；保存脱敏结果，不保存密钥。
- 真实生成需再次按逐项费用预览授权；核对服务端实际模型与任务、usage、billing。线上联调结果与离线报告分开。
