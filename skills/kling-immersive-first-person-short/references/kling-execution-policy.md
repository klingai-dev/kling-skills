# Kling 执行与费用授权策略

适用于本包2.0.0 B端入口，不涉及C端MCP。创作方案、素材整理、离线预览、账号绑定、付费生成、结果验收与发布是独立行为；任何一项都不能替代另一项授权。本次改造仅离线执行，**没有真实查账号、绑定、上报、生成或发布**。

## 必须遵守的顺序

1. 明确第一人称故事、镜头、图片职责和输出规格。默认视频5秒/1080p/director/16:9；根据需求明确选择 text-video、animate 或独立 reference-video，不偷偷替换模型，不调用旧 remix。
2. 运行 `--dry-run`：纯本地构造/技术预检；不读取凭据快照、不查询账号、不联网、不发事件、不保存review编号。素材本地完整解码；HTTPS只校验地址语法，远端未核实必须直说。依赖缺失时暂停，不在线安装、不假称通过。
3. 需要执行才运行不带 `--dry-run` 的同一完整命令，产生 **本地** `awaiting_confirmation`。此步仅读取本地凭据/区域用于绑定，仍不调用远端账号或上报。逐项展示真实route/model/区域/API base、prompt/hash、materials/哈希类型、实际settings/options、一个预计任务、费用类型、报价或金额未知、白名单声明、QC未运行和声音限制。
4. 无凭据时只能单独征得绑定同意后执行官方bind。**未绑定的预览不能在绑定后直接批准**，须按新账号重新预览。绑定不等于付费授权，auth也不能证明4.5/precision权限。
5. **下一条用户回复明确批准这个review_id的完整请求及费用后**，宿主才可加 `--submit-approved REVIEW_ID` 执行一次。CLI的字符串参数不能自行证明用户同意；宿主须维护对话级授权。用户只说“继续写故事”“看看预览”“已登录”“试试看”不是本次费用授权。
6. 获授权后，先将唯一external_task_id和submission_unknown state原子落盘，再POST一次。已有state/已使用review一律阻断重复。不要删state重新POST。
7. 收集只查原单、原账号、原区域。unknown、网络中断或状态不可识别不能自动跨区、换模型或重提；原state继续collect。明确失败/余额不足/资源拒绝也保留原响应和终态，调整方案须新路径、新预览、新用户授权。
8. 成功回执、usage和billing先保存，再可下载。下载为GET、无Authorization到媒体地址、有限重试/有验证器才续传、原子新建且不覆盖。技术解码和人工视觉/听觉QC分别记录，最终发布另需明确授权。

## 有效授权的绑定范围

15分钟本地review有效期；绑定包身份/version、state路径、action、实际route/model、region、本地凭据SHA256及来源、正文/settings、所有素材来源与哈希、用户报价文件/有效期和precision声明。提示词、时长、画幅、清晰度、模型、素材字节、区域、账号、报价或白名单变化均失效。外部编号由review产生并在预览显示，真正提交的payload_sha256包含该编号。

本地图片/内嵌base64的绑定是字节级；HTTPS只绑定URL字符串，不声称它能识别同URL远端内容变化。需要严格字节绑定时先在独立步骤取得本地媒体，再重新预览。不可把未核实远端素材描绘为已完整解码或已授权素材。

## 费用和precision

- 未取得实时单价时金额为未知，不引用过期模板价、不造“免费”、不根据估算秒数伪造账单；未知费用必须显式展示给用户接受，或由用户提供有效可追溯报价。Image4.0提示词按≤7参考50000/21000、8–10参考10000/4200加权校验；single/n1/2k是本包收敛，不是官网上限。
- `--quote-file` 仅支持当前生成路线/账号区域/模型/分辨率/视频prompt_mode匹配的报价，单位为图片每张或输出视频每秒；报价变化会使review失效。货币写明人民币或美元，分别标注单价与单位、预计金额与数量。任务最终使用真实usage和billing，没有账单就仍未知。
- precision须明确企业白名单声明，绑定当前凭据/区域/模型/有效期和可追溯来源；声明不等于本包已查平台权限。无声明不尝试；声明通过后仍需要独立用户确认，无白名单拒绝时不自动转director。

查询GET/tasks必须且只能选task_ids或external_task_ids。usage.input_duration/output_duration是计费用量，outputs.duration/FFmpeg实测是实际文件时长，不互相替代。billing array每个账户原样保存：cash的amount为人民币/美元现金金额（currency只用于cash），cash_type区分正式/测试/奖励余额；unit的amount为积分、package_type区分视频/图片/音频，没有currency；list_price和list_price_original按官方原值保留。积分、现金和不同币种绝不能加成一个金额；缺usage/billing仍unknown。

运行state到POV output必须按[runtime人工桥接](runtime.md)独立核对镜头/revision/原单/文件和哈希。not_submitted/rejected/unknown绝不能映射succeeded；本地accept不产生POV九维人工QC，也不把state改为画面passed。

## 验收底线

技术检查不代表看过画面：本地首帧完整解码≠符合严格POV；FFmpeg完整解码≠身份/机位/剪辑通过；task succeeded≠人工通过。state初始 `qc.result=not_run`，人工实际观看/听检后由指定验收人留下备注才可记录。multi-reference片头须逐帧检查参考板闪现，不自动裁片。严格静音采用显式本地mute新副本；无配乐只作为提示意图，必须人工听检。

凭据与设备ID使用底座的用户级私有配置，state和实际媒体只保存在用户项目，不打包进Skill。未知或敏感的原始回执不得作为公开宣传材料。正式联调前应另行核实官方追加契约、账号权限、当日价格与服务端埋点回执。
