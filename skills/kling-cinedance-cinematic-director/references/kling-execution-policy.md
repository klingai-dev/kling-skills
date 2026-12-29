# Kling执行与费用授权策略 · 2.2.0

创作方案、素材整理、离线预览、绑定、付费生成、人工验收、成片装配和发布是独立动作。**本轮只Mock离线执行，不读真实密钥/账号、不绑定、不生成、不提交、不发布。** 接入B端4.5，不涉及C端MCP或安装快捷技能。

## 必须顺序

1. 明确剧本/镜头、参考图职责、声音设计和规格；显式选择text-video/animate/reference-video，不偷偷替换模型、旧remix、视频/音频reference或自动延长。
2. --dry-run纯本地构造/完整技术预检，无凭据快照、账号查询、绑定、事件、网络或review编号。HTTPS仅语法校验，远端未核实须说明；工具缺失暂停，不在线安装、不假称通过。
3. 需要执行时运行同一命令的本地awaiting_confirmation；只读本机现有凭据/来源和区域用于绑定，仍不查账号、不上报。展示真实route/model/region/api_base、prompt/hash、materials/职责/哈希种类、settings/options、预计任务1、费用类型、未知金额或报价估算、precision声明和声音限制。
4. 无凭据必须另获绑定同意，才运行官方bind。绑定后旧预览失效，须重新预览；绑定或auth不代表4.5/precision权限和费用授权。
5. 下一条用户明确批准完整review_id请求及费用后，宿主才加--submit-approved实际编号执行一次；CLI字符串不是授权证据，宿主须保存对话级同意。只说继续创作/看看预览/已登录不等于费用批准。
6. 先将唯一external_task_id与submission_unknown state原子落盘，再一次POST。锁防并发，已有state或used review均阻断；禁止删除记录重提unknown。
7. collect只查原单、原账号、原区域；GET/tasks两个选择器二选一。未知/中断/异常只按原external_task_id恢复，不跨区、不换模型、不重提。明确失败/余额不足也保留原响应；调整方案需新state、新预览、新授权。
8. 先保存原终态/usage/billing，再下载新版本。媒体GET不发账号Authorization，有验证器才续传、有限重试、原子新建不覆盖；技术解码、实际人工视觉/听觉/连戏QC分别记录，发布另需授权。

## 授权指纹

900秒有效期，绑定包身份/version、state路径、action/route/model、region、凭据SHA256及来源、body/settings、素材来源与字节哈希、有效报价与precision声明。提示词、规格、素材字节、账号/来源、区域、报价/声明变化或超时均失效。external_task_id由review生成并展示，实际payload哈希包含该编号。

本地/base64素材为字节级绑定；HTTPS仅URL字符串，不能发现同URL内容变化。严格绑定须先在独立步骤取得本地媒体再重新预览，不将远端未核实素材称为已看过/已授权。

## 规格、价格与precision

视频显式默认5秒/1080p/director/16:9；3–45整数秒、480p/1080p；首尾帧不发送aspect_ratio且不混refer_image，多参考1–9图按@id顺序/职责。Image4.0独立single/n1/2k、最多10参考，≤7图50000/21000、8–10图10000/4200加权预算；这些是包收敛边界，不是官方全部上限。

未查实时价时amount=null/unknown，不能引用旧模板价或造免费。用户须明确接受未知费用或提供有效可追溯报价。--quote-file按路由/区域/模型/规格/有效期匹配，人民币或美元分别标明单价及每张图片/每秒输出视频单位、预计金额及数量；只是估算，不是账单。TTS独立费用和实际计费单位本轮未知，不能自动算入视频价。

precision必须有当前账号/区域/4.5模型有效企业声明与可追溯来源，且独立批准完整请求；声明不等于平台权限已查询。无声明不尝试，权限拒绝不自动转director或跨区。

usage.input_duration/output_duration为计费用量，outputs.duration/FFmpeg实测为实际文件时长，不互替。billing array每个现金/积分账户原样保留；cash.currency为人民币/美元，cash_type区分正式/测试/奖励余额；unit.amount为积分、package_type区分视频/图片/音频，无currency。list_price/list_price_original原值保留，绝不跨账户/币种或混现金积分求和。缺usage/billing仍null/unknown。

## 人工验收底线

技术解码不代表AI已看画面，task succeeded不等于人工通过。state.qc初始not_run；pass要求真实成功原单、未变化下载文件、完整技术通过、实际验收人和备注。业务层另按当前shot/revision/媒体哈希记录连戏证据：人物/服化道/道具、场景光线、动作接续、轴线/视线、节奏、声音与多参考首秒残板。not_submitted/rejected/unknown绝不映射succeeded；cancel-review不是远端取消。

4.5声音是设计意图，必须实际人工听检，不能承诺无配乐或逐字对白。严格静音显式本地mute去全部音轨的新副本，完整解码验证、不覆盖原片；副本哈希改变后旧QC不可沿用。TTS同步audios无task_id可成功，从原回执本地恢复；unknown不能猜查单路由或再POST。

凭据/设备ID用用户级私有配置，state/真实媒体仅留项目，Mock临时媒体仅在专属缓存，不进入发布包。现有本地auth事件不是后台入库；没有注册、支付或自动发布接口。正式联调前另行核实账号权限、当日价格、原回执与官方后台归因。
