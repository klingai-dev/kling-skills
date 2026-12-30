# B端执行运行说明 · 2.0.0

本包身份为 `kling-cinematic-lighting-master/2.0.0`，中文“电影感布光设计｜分镜与可灵4.5视频提示词”，渠道 `github`。**本轮只做Mock离线回归；未读真实密钥/账号，未真实绑定、上报、生成、付费或发布。** 原1.0.1不改；执行层复用2026-12-29电影级视频导演2.0.0包中已验收的B端执行核心，不宣称独立研发或线上原件最新。

## 1. 依赖与文件职责

Python3标准库、预置Node.js18+（只有明确bind才需要）、预置FFmpeg；Pillow可选。没有Pillow时，PNG/JPEG先读取格式/尺寸并限制5000万像素，再用预置FFmpeg完整解码。不在线安装或下载依赖。解码器缺失时本地素材预检暂停；HTTPS预览仅语法校验，不声称远端图片已经下载、看过或完整解码。

| 文件 | 职责 |
|---|---|
| `scripts/prompt45.py` | **本包新增**。离线生成（compose）与体检（lint）可灵4.5布光提示词；零网络、不读凭据、不保存review。 |
| `scripts/studio.py` | image、text-video、animate、独立reference-video；明确auth/bind；collect、cancel-review、accept、本地mute。无旧remix入口。 |
| `scripts/contract.py` | 当前4.5 flat契约、图片4.0独立预算、首尾帧互斥、多参考顺序/职责、precision声明。 |
| `scripts/review.py`、`pricing.py` | 零远程预览；900秒精确请求授权；用户有效报价只是估算，未查实时价格。 |
| `scripts/jobs.py`、`preflight.py` | state先落盘再一次POST；锁与唯一外部编号；原单恢复、原始回执、usage/billing。 |
| `scripts/download.py`、`media.py` | GET有限重试、验证器续传、2GB上限、原子新建不覆盖；完整解码、SHA256、显式静音新副本。 |
| `scripts/ledger.py` | 本地任务索引及人工QC声明；技术通过不自动变成人工通过。 |
| `scripts/tts.py` | 可选独立zh/en朗读；同步audios无task_id也可成功；原回执本地恢复，不虚构查单路由。 |
| `scripts/account.py`、`bind.mjs`、`shared/*.mjs` | 用户级共享凭据、官方PKCE绑定、包元数据身份与DNT；固定本地stderr事件，不新增统计接口。 |
| `tests/test_lighting45.py` | 提示词工具、4.5/4.0路由与包身份的离线回归。 |

## 2. 安全命令示例

以下在本Skill目录运行，均为示例而非已执行任务。每次实际新任务使用独立state路径；prompt和素材须是真实UTF-8文件/图片。

```bash
# 提示词：从布光表生成初稿，再体检（零网络）
python3 scripts/prompt45.py compose --spec project/S01-spec.json --out project/S01.txt
python3 scripts/prompt45.py lint --prompt-file project/S01.txt --action text-video
# 零网络、无凭据快照、不保存review
python3 scripts/studio.py text-video --prompt-file project/S01.txt --state project/S01.json --dry-run
python3 scripts/studio.py image --prompt-file project/hero.txt --aspect-ratio 3:4 --state project/hero.json --dry-run
python3 scripts/studio.py animate --prompt-file project/S02.txt --first project/first.png --last project/last.png --state project/S02.json --dry-run
# 多图参考：提示词逐行写明 @hero、@room 的职责，顺序与传图一致
python3 scripts/studio.py reference-video --prompt-file project/S03.txt --reference project/hero.png --reference-id hero --reference-role 主角面容与服装 --reference project/room.png --reference-id room --reference-role 房间布局与窗户位置 --state project/S03.json --dry-run
# 需要执行时先产生本地待确认预览，不查询账号、不启动绑定
python3 scripts/studio.py text-video --prompt-file project/S01.txt --state project/S01.json
# 下一条用户明确批准完整请求/费用后，才加 --submit-approved 实际review_id
python3 scripts/studio.py collect --state project/S01.json
python3 scripts/studio.py collect --state project/S01.json --output project/S01_take01.mp4
# 实际看片且技术通过后，记录真实人工结论
python3 scripts/studio.py accept --state project/S01.json --result pass --reviewer 实际验收人 --note 主光左侧冷白与上一镜一致
python3 scripts/studio.py mute --input project/S01_take01.mp4 --output project/S01_silent.mp4
python3 scripts/tts.py tts --text-file project/narration.txt --voice-id 用户指定的官方ID --language zh --state project/tts01.json --dry-run
```

默认视频5秒/1080p/director/16:9；3–45整数秒、480p/1080p；首尾帧不发送aspect_ratio（画幅跟随首帧）。precision需账号/区域/模型一致的有效声明与单独授权，不自动探测。4.5无sound开关；无配乐/对白是设计意图，实际声音须人工听检。多参考片头须逐帧检查残板。

## 3. 预览、授权与报价

纯dry-run不保存review、不读凭据快照、不发送事件。普通预览仅读本地现有凭据/来源和区域用于授权绑定；不查账号，不自动bind。无凭据时显示needs_bind，绑定后原预览失效，须重新预览。

展示真实route/model/region/api_base、prompt及哈希、每个material的来源/职责/哈希类型/技术状态、settings/options、预计任务1/已生成0、费用类型、金额未知或报价估算、白名单声明、QC未运行及声音限制。下一条用户必须批准这个完整请求和费用；review_id本身不是对话授权证据。

review有效期900秒，请求/素材字节/账号/凭据来源/区域/模型/参数/报价/声明/包身份变化均失效。`--quote-file` JSON 字段：route/model/region/resolution、视频prompt_mode、currency（CNY/USD）、unit（image/output_second）、unit_price、source、quoted_at/expires_at。单价分别写明“人民币/每张图片”“美元/每秒输出视频”等；无报价时金额为unknown，不造免费或旧价格。TTS费用独立且金额未知。

precision声明JSON：enabled=true、model=kling-4.5-preview、region、account_sha256、source、expires_at；只是可追溯白名单声明，不代表本包已查平台权限。权限错误时停止，不自动切director或换区域。

## 4. state字段与布光验收的关联

| 字段 | 真实语义 |
|---|---|
| action/route/model/region/settings | 已提交入口与模型；4.5与4.0不能混用。 |
| external_task_id/payload_sha256/prompt_sha256 | 提交前落盘的外部编号、payload和提示词哈希；不是镜头号或版本号。 |
| materials | 来源、sha256、职责、技术预检；本地解码不等于光感通过。 |
| status/task_id | 初始submission_unknown，受理后submitted/processing/succeeded/failed；未知或拒绝不得当成功。 |
| usage/billing | 原样保存；缺失为unknown，不造0，现金与积分不相加。 |
| file/file_sha256/media_check | 实际下载文件与完整解码结果；passed只代表技术检查。 |
| qc | accept写入的人工结论，含reviewer/note/file_sha256；不是完整布光验收表。 |

执行层不携带镜头号或版本号。创作流程须把“镜头S0x/版本vN”与state路径、prompt_sha256、素材哈希、task_id和当前媒体SHA256对应记录在质检信息表里；文件哈希变化后旧QC作废。

## 5. 下载、技术与人工验收

state先原子保存，再最多一次POST；任何已存在state禁止再提交。unknown只用原external_task_id查单，原账号/区域/凭据来源变化阻断恢复。下载GET不发送账号Authorization；拒绝私有地址、重定向和HTML；最大2GB、原子新建不覆盖。

人工布光QC必须实际看过当前文件：主光方向与色温是否符合方案、光比是否到位、多角色主次光是否正确、镜内光线变化是否由画面内事件引起且无闪烁、与相邻镜头是否跳光、片头是否闪现参考板；声音另行听检。授权配置、state、设备ID、真实媒体和Mock临时产物不打包进Skill。

## 6. 复用与验证边界

执行源码来自2026-12-29电影级视频导演2.0.0包，该核心已在其官方接口核对记录中对照可灵B端4.5 Preview、统一tasks与Image 4.0公开文档；本包只改注释、任务索引标题和多参考人工验收提示，新增离线提示词工具。实时价格、真实账号/白名单、后台埋点入库、真实生成质量与发布均未验证。

## 7. 执行源码逐文件差异附表（相对电影级视频导演2.0.0执行核心）

| 文件 | 电影导演2.0.0 SHA256 | 本包 SHA256 | 差异 |
|---|---|---|---|
| scripts/account.py | `d7d9207d65783d98…` | `696d22ba3f1fab73…` | 改动 1 行 |
| scripts/api_errors.py | `ca6dc3a94a52bc8d…` | `ca6dc3a94a52bc8d…` | 字节相同 |
| scripts/bind.mjs | `521b65a6c0a262e2…` | `521b65a6c0a262e2…` | 字节相同 |
| scripts/contract.py | `5b323597229e7f9e…` | `5b323597229e7f9e…` | 字节相同 |
| scripts/download.py | `0ed2f49b86d6ea89…` | `0ed2f49b86d6ea89…` | 字节相同 |
| scripts/jobs.py | `0f9252f7bde21788…` | `0f9252f7bde21788…` | 字节相同 |
| scripts/ledger.py | `47b45430cab52807…` | `802fb28268ab83b5…` | 改动 2 行 |
| scripts/media.py | `ca4d84ee0fa8097f…` | `ca4d84ee0fa8097f…` | 字节相同 |
| scripts/preflight.py | `48e9ea0c8cc2ca92…` | `48e9ea0c8cc2ca92…` | 字节相同 |
| scripts/pricing.py | `18105b5d70f173a3…` | `18105b5d70f173a3…` | 字节相同 |
| scripts/prompt45.py | `—…` | `8452ca19e4cffc3b…` | 本包新增 |
| scripts/review.py | `17cdfb7a919e257a…` | `6568e80be75c4f1e…` | 改动 2 行 |
| scripts/shared/auth.mjs | `007ff9e023434a05…` | `01eb78d7956ac358…` | 改动 1 行 |
| scripts/shared/device.mjs | `743f1967d3656104…` | `743f1967d3656104…` | 字节相同 |
| scripts/shared/events.mjs | `dcce843dbe285c94…` | `dcce843dbe285c94…` | 字节相同 |
| scripts/shared/source.mjs | `041b1f7ea455963e…` | `041b1f7ea455963e…` | 字节相同 |
| scripts/studio.py | `8ca3c1039bd99af7…` | `29117d179f6a78d2…` | 改动 1 行 |
| scripts/tts.py | `7c5169ee92127f32…` | `b13fc1d09ef76c2b…` | 改动 1 行 |

18个源码：11个与电影导演2.0.0执行核心字节相同；6个仅改首行注释、任务索引标题或多参考人工验收提示（布光项），不改请求构造、授权、提交与恢复逻辑；prompt45.py为本包新增的离线工具。
