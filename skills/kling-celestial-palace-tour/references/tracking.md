# 官方绑定与来源归因 · 2.1.0

## 真实包身份

name/slug/skillId/user_agent_name=`kling-celestial-palace-tour`，version/skillVersion=`2.1.0`，channel=`github`。Python/Node从实际SKILL/data.json读取并校验，不继承上游身份；身份/版本/channel不匹配阻断生成和绑定。

基础User-Agent为`kling-celestial-palace-tour/2.1.0`；默认可选后缀host固定枚举、channel=github，未知宿主显式unknown，不透传环境变量原值、本地路径或设备名。

## 沿用官方PKCE，不自建事件endpoint

生产控制台为https://klingai.com（北京业务区）或https://kling.ai（新加坡业务区）。固定官方init-sessions→用户浏览器授权→exchange；S256 challenge来自本地随机verifier。exchange使用原sessionId/deviceCode/codeVerifier，不发送生成Bearer。拒绝自定义base、替换端点与重定向。

init body的skillId/skillVersion/deviceName使用本包真实身份；clientInstanceId/platform/hostname为必要官方设备授权字段。共享.credentials按私有文件写入；identity.json不保存明文Key/AK/SK。配置、设备ID、账号与state不进入发布包。只有用户单独明确要求才绑定；绑定不等于模型权限或生成费用授权。

UA默认携带渠道；兼容开关KLING_REPORT_SOURCE=1才在官方init body添加distributionChannel/callingPlatform，不擅自扩展默认请求体。

auth_start/auth_success/auth_error/auth_rejected仅本地stderr：固定事件名，保留skillId/skillVersion，reason/code/stage/status严格白名单与安全格式过滤；不记录key、设备明文、用户信息或原错误正文，不发事件网络请求。auth_success仅表示客户端绑定流程返回且本机可恢复凭据，不证明本次新增授权、平台埋点入库、注册/支付转化、4.5/precision开通或费用已批准。

生成state保存完整实际request_payload、真实身份/UA/channel、route/model/settings、原task/external编号、哈希、原始回执、usage/billing及媒体技术检查。TTS同样保留完整同步请求与原回执。账单账户原样、不求跨币种/积分总和。本地state、事件或bridge侧录都不是服务端埋点。

注意隐私边界：本地auth事件仅含枚举/代码，授权链接是给操作者的临时交互信息，不是事件，也不得复制进公开日志。state与预览是私有项目文件，可能含完整提示词、素材Base64、授权媒体地址、账号指纹和原响应；本地凭据不作为请求正文或埋点字段。禁止把state、.review.json、.credentials、identity.json、签名URL和授权链接打包或转发。DO_NOT_TRACK是关闭可选来源标识，不是匿名代理，也不删除历史记录。

## DO_NOT_TRACK与零网络规划

DO_NOT_TRACK=1/true/yes：UA仅必要包名/版本，无host/channel；可选init来源字段为空；本地事件省略channel/callingPlatform；state.channel=null。必要真实skill身份与官方授权字段不伪造或删除。UA/来源偏好变化让旧review失效。

纯业务规划与--dry-run零网络、零账号snapshot/查询、零设备身份、零事件、零review；普通本地预览仅读已有凭据/区域，不自动查询或绑定。未绑定preview在绑定后必须重做，下一条用户明确确认本次请求和费用才提交。

## 证据等级与未联调

| 证据 | 可说明 | 不可替代 |
|---|---|---|
| 本地事件/state/sidecar | 本地阶段、原响应持久化、项目版本关联 | 服务端埋点、官网落地、注册、支付转化 |
| 官方授权响应/本机凭据 | 原授权流程及凭据可恢复 | 模型白名单、请求费用确认 |
| 官方原任务/usage/billing | 原受理、终态与返回的用量账单 | 仙宫场景与声音的人工验收 |
| FFmpeg完整解码 | 文件可读、尺寸/时长/fps/音轨 | 人物、结构、光向、故事质量 |

本执行模块只做离线模拟，未查询真实账号、绑定、生成或核验后台归因；参见[接口契约](api-contract.md)。正式联调需分别取得账号/绑定/费用与后台查询授权，并用官方回执证明。不能宣传“注册支付已接通”或把Mock数量当生成量。

复用来源：同日已验收底座的account/bind/shared、state/review/contract/下载等通用机制；本包保留完整请求持久化和本地事件值过滤，增加slug与版本交叉校验，不复制上游创作内容。完整来源登记见NOTICE与改造目录验收报告。
