# AGENTS.md

compute-atlas:AI 算力与 Kubernetes 生态的个人技术研究总结,从芯片到集群。
主要由 AI Agent 编写与维护,kitsnail 决策与把关。

本文件只写**现状**。历史在 git 与 [docs/decisions.md](docs/decisions.md),不在此留"原来是……"。

## 三条原则

1. **单一事实源**:每类信息只有一个权威位置,别处只链接、不复述。同一事实出现两处,视为缺陷,开 issue 修。
2. **逻辑一致**:规则之间不矛盾。改一条规则,同时处理所有引用它的地方。
3. **结构不随时间膨胀**:增长只发生在固定容器里(issue、`docs/decisions.md`、`content/`、`evidence/`),不新增文件类型或目录层级。

每条规则要么能被 CI 检查,要么能一句话说清;说不清也查不了的不写。

**够用即可,不过度设计**:没有现实需求的机制不预先建,等需要时再加。

## 信息归属

| 信息 | 唯一位置 | 别处怎么处理 |
| --- | --- | --- |
| 任务与进度 | issue、里程碑 | 不在文档、记忆文件里另记 |
| 重大决定及理由 | `docs/decisions.md` | 本文件只写结论并链接条目 |
| 当前硬规则 | 本文件 | README、模板不复述 |
| 页面元信息 | 页面文件头 | 索引、sitemap 由构建生成,不手写 |
| 页面论断依据 | `evidence/` 对应文件 | 页脚只放来源链接 |
| 构建产物 | `public/` | 只由构建生成,不手改 |
| 个人偏好与教训 | 记忆文件 | 不放任务状态与项目规则 |

## 仓库地图

顶层目录固定,**新增顶层目录属于决策项,先问 kitsnail**。

- `content/`:页面(模板在 `content/_templates/`)
- `site/`:共享 CSS、`_headers`、`site.toml`(站点地址)
- `evidence/`:研究总结,与页面一一对应,不放中间产物
- `docs/`:只有 `decisions.md`
- `tools/`:构建与守卫,只用 Python 标准库,带测试
- 根目录文件:`wrangler.jsonc`(站点行为)、`package.json`(仅固定 wrangler 版本)
- `public/`:构建产物,入库,不手改([D-001](docs/decisions.md))
- `.github/`:模板与 CI

目录按需创建,尚未建立的以实际存在为准。

## 工作流

- **一页流水线**(人给出主题与读者后,同一会话从头做到发布 PR;各步规则见下面对应条目,此处只排顺序):
  1. 立项者(人或会话)按四步定形,产物依次写进初稿 issue,确认后再取证:
     a. 定中心问题:一句话的中心问题、读完能做的判断、明确不写的范围。
     b. 理阅读逻辑线:每节让读者得到什么、为何接在上一节后面;标出转折点与贯穿全页的枢纽概念。
     c. 写逻辑骨架:只有各节 h2 结论句、本节论点与转场,不含数字与细节;只读 h2 应能复述整页论证。
     同时开页面初稿 issue 与取证 issue:初稿 issue 写 a–c 的产物与待证清单(每节需要什么证据;只写候选分岔,不写推论的结论,推论在语义核对后才写,D-012);取证 issue 标 `auto`、依赖 `无`,候选来源按清单给出 URL。初稿 issue 依赖取证 issue,但两者同时开启,骨架先于取证开始。
  2. 取证:`evidence fetch` 落盘原文,`evidence excerpt` 定位摘录,写 `evidence/<页名>.toml`,PR 标题 `docs(evidence): …`,开 PR 并 auto-merge。取证只服务于待证清单;清单外的新发现先回写 issue,再补取证。取不到的来源记在 issue 评论。
  3. 语义核对:派 subagent 逐条核对,会话写回 `verified`、`checked_by`、`checked_quote_sha`;`evidence todo` 应为空,另开取证 PR 合并。
  4. 初稿与修订:调用 `writing-technical-docs`,按骨架逐节填充,只补到「每节核心讲清楚」,不逐节加码;填充不改变 h2 与转场,新增内容须服务所在节论点;按「页面引用」写页,用 `used_by` 登记依据;推论在取证与语义核对完成后才写,并按写作条结构化;已有相关页须互相回链;最多一轮修订。
  5. 发布 PR:把 `status` 改为 `reviewed`,`Closes #N`,`build` 后含 `public/`;开 PR 前派独立 subagent 做判断复审(逐条核对推论的前提、失效条件与结论是否自洽,结论是否超出证据;标题、摘要、一句话与各节 h2 里的结论须对应页内仍存在的推论或 supported 论断,删推论时同步删这些结论),结果写进 PR,不合格退回修订,最多两轮;第二轮仍不过,删去站不住的推论并收窄页面,或把该节改为「开放问题」(写明缺哪些证据),之后可发布(D-012);草稿 PR 用 `Refs #N`,只有发布 PR 才写 `Closes #N`;发布前若 main 已前进,先 rebase 并重新 `build`。
  6. kitsnail 阅读 CI 的 `public` 产物与 summary 清单后手动合并;`verify-live` 通过即完成。
  会话自己做:写 toml、开 issue 与 PR、合并取证与初稿 PR。可派 subagent:语义核对、判断复审、冷读(只产出定位清单)。只有 kitsnail 能做:定主题与读者、发布合并。
- **issue 是唯一任务登记处。** 只有一个 `task` 模板:问题、可验证的验收标准、依赖;内容页另写读者、中心问题与逻辑线(含枢纽)。勘误用同一模板加 `erratum` 标签。禁用空白 issue。
- **标签只有五个**:`content`、`infra`、`decision`、`erratum`、`auto`。不加。前四个表示类型,每个 issue 恰有一个;`auto` 表示可由定时轮询自动完成,没有 `auto` 即需与 kitsnail 交互([D-008](docs/decisions.md))。
- **依赖**:issue 正文的「依赖」段写 `无`,或列出前置的 `#N`(派发读取 `#N`,须均已关闭;决策依据写 `D-NNN`)。标签与依赖段由 `.github/workflows/issue-check.yml` 在 issue 开启、编辑、改标签时检查,不合格则失败并评论一次;它不是必选检查。
- **能否自动的判据**:验收能由工具判定且不需要 kitsnail 取舍,才可标 `auto`(取证、机械校验、整理资料、页面初稿)。需判断的(定中心问题、冷读与优化、决策、设置)不标。自动任务执行中发现需要判断,停下并在 issue 评论说明,去掉 `auto`。
- **页面只开一张 issue**:初稿(`auto`,依赖取证)。修订与发布不单开 issue:修订在该 issue 的 PR 内完成;发布是页面 PR 把 `status` 改为 `reviewed`,由 kitsnail 阅读确认后合并。
- **取证先于页面**:取证可先于页面存在,`evidence check` 对没有同名页面的证据按 `draft` 校验,所以取证 issue 不依赖页面。
- **摘录取自原文**:`quote` 必须从 `evidence fetch` 落盘的原文里取,并用 `evidence excerpt` 定位过。摘要工具只作线索;只有摘要没有原文时 `verified = pending`,不得填 `supported`。
- **取证 PR 与缺口**:证据 PR 的标题用 `docs(evidence): …`。候选来源取不到(403、检索不到等)时,取不到的来源与原因写在 issue 评论里,issue 照常关闭,确需补的另开 issue。与已有页面重叠的论断不重取,由页面正文链接到那一页。
- **候选来源带 URL**:取证 issue 的候选来源须写出 URL,由立项者先确认状态 200 且为 HTML 或 raw 文本;PDF 暂不能摘录,换内容相同的 HTML 来源;执行会话不依赖检索工具。
- **原文地址**:`source` 的字段与取值由 `tools/evidence.py` 校验;`url` 必须指向字节稳定的原文,并按 `evidence fetch` 打印的 `sha256` 记录哈希。arXiv HTML(`arxiv.org/html/…`)的哈希只取 `<article>` 正文,外层站点外壳随 arXiv 部署变化;代码托管上的文档用 raw 文件地址:GitHub 渲染页每次请求带 `fetch-nonce`、`request-id` 等随机值,哈希必然变化,不能作 `url`。
- **页面引用(认知页)**:正文与页脚都不放证据路径与行内标记(无上标、无 `evidence/…` 代码)。页脚「来源与口径」按来源分组,每个来源一条,写文档名、支撑了正文的什么、https 原文链接;取用日期与版本只在页脚第一条写一次。页脚链接必须落在该页证据的 source 里(守卫检查)。证据与论断的对应只在 `evidence/<页名>.toml` 里。页面只能依据 `supported` 论断:依据某论断的页面登记在该论断的 `used_by` 里,守卫检查登记了的论断必须为 `supported`;未登记的使用由语义核对与 kitsnail 人工阅读兜底。论断可单一来源(D-009),但论断文字与页脚须标注「单一来源」。内容页验收标准统一写「引用按本约定」与「含一张结构图或取舍表(守卫检查)」。
- **语义核对(取代「摘录即核对」)**:机械校验只证明摘录在原文里,不证明论断不超出摘录。每条论断在写入 `verified` 前,由**另一个会话**逐条对照「论断文字」与「引文」:引文完整支持论断填 `supported`;只支持一部分填 `partial`,并把论断收窄到引文支持的范围;不支持或无法判断填 `unsupported` 或 `pending`。页面只能引用 `supported`。核对结果写入论断的 `checked_by`(核对来源)与 `checked_quote_sha`(引文哈希);`supported`/`partial` 必填,`checked_by` 须以 `语义核对 #N`(N 为 issue 号)开头,守卫检查它与哈希和引文一致,引文改动后须重新核对。
- **写作**:新写或改写内容页前调用用户级技能 `writing-technical-docs`。每个 h2 是一句带结论的话,只读各节 h2 能复述整页论证;每节先给 lead,再给图、卡片或表,最后一句不是总结而是转场:说明本节结论如何引出下一节,或把本节方案的代价挂账;只读各节末尾句应能复述整页链条。列「先查什么」的表,每格写「看什么、什么算异常、去哪」,来源没给阈值时写「未给出阈值」,不写「对照某文档」「见某页」。图只用于结构,取舍与属性用表。内容页至少一张结构图或一张取舍表(守卫检查);结构图的读法先用文字写明箭头含义。推论段以「推论」开头,放在 `class="callout inference"` 的块里,并各写一行「前提」(规模、版本、环境)与「失效条件」;「前提」须用 `<code>` 引用本页 `evidence/<页名>.toml` 中 `supported` 的论断 id,或写明「未取证的假设」;守卫机械检查三样存在与引用的论断为 supported,不判语义(D-012 之前的三页暂免,按修订逐页移出)。豁免需 kitsnail 决定,当前没有豁免机制。
- **版式参照**:改版式或新增页型前先定参照,不自行发明;参照取仓库内已有页面,其次取 kitsnail 指定的外部参照项目(现用出处记在 `site/base.css` 首行)。参照里没有的页型与组件不自行补,先在 issue 里问。版式改动由 kitsnail 人工阅读发布产物后提出。
- **派发**:定时轮询与交互会话用同一规则。候选属于当前里程碑或始终参与(当前里程碑 = 有到期日的开放里程碑中到期最早者;无到期日的里程碑与无里程碑的 issue 都始终参与;到期日由 kitsnail 设置)、依赖均已关闭、尚未被领取的 issue,取最小编号;轮询只取带 `auto` 的。**已领取**指存在带 `Closes #N` 的开放 PR,或存在远程分支 `<类型>/<N>-<slug>`,所以动手前先开带编号的分支。开放的任务 PR 达到上限 2 或 main 红时不派发。
- **里程碑**:目前只有长期的 `infra`。领域里程碑待内容模型定后按需创建。进度由 GitHub 统计,不手写复选框。
- **issue 做完即关**,不留长期 epic。每季度过一遍未关 issue。
- **PR**:一个问题一个 PR;Conventional Commits;署名只用 kitsnail,**不加** `Co-Authored-By`、"Generated with" 等行,PR 正文同理。
  - 内容页草稿 PR 写 `Refs #N`,发布 PR 与决策 PR 写 `Closes #N`(CI 检查:发布 PR 由 `publishes` 识别后强制 `Closes`);内容页与决策 PR 不能写 `No-issue`;小修(错别字、CI 微调、依赖升级)可写 `No-issue: 原因`。
  - 正文三块:动机与关联 issue、范围、验证(命令与输出,标明已验证/未验证);另加一致性检查:这条规则是否与已有规则冲突,是否已有权威位置。
  - 分支名 `<类型>/<N>-<slug>`(无关联 issue 时 `<类型>/<slug>`,类型取 Conventional Commits 的类型或 `content`、`infra`、`decision`、`evidence`、`erratum`),PR 标题符合 Conventional Commits。以上规则由 `pr-check` 在 CI 检查。检查全绿后 squash 合并,无需人工批准;合并后自动删分支。PR 开出后可用 `gh pr merge --auto --squash` 排队自动合并;把页面 `status` 改为 `reviewed` 的 PR 不用:CI 用 `publishes` 识别并取消 auto-merge,须 kitsnail 阅读确认后手动合并([D-010](docs/decisions.md));CI 同时上传 `public` 产物,并在 job summary 写出人工核对清单与该页未 supported 的论断。发布 PR 等待阅读期间 main 若已前进,执行会话须 rebase 并重新 `build` 后再请 kitsnail 合并(否则 `public/` 可能是旧构建,合并后 main 变红)。
  - 合并后由 `.github/workflows/verify-live.yml` 对改动的 `public/*.html` 执行 `verify-live URL --wait 300 --expect <文件>`,轮询到线上 200 且字节数与产物一致;`public/` 无变更时(如 `draft` 初稿)跳过。该 workflow 失败表示部署未生效,不计入「main 红」,但须手动复核。
  - 改动 `evidence/` 的 PR 与 main 推送由 `.github/workflows/evidence-live.yml` 联网执行 `evidence verify`,核对来源哈希与摘录;它不是必选检查,失败表示外部原文已变或摘录失效,不计入「main 红」,但须手动复核。
- **打磨期**:现在任务由人触发,不启用定时轮询。结束判据:一个新页面走完取证、初稿、修订、发布,从取证 issue 开启到发布 PR 合并之间,没有新开用于修规则或工具缺陷的 `infra` issue(`gh issue list --label infra` 按创建时间核对)。满足后由 kitsnail 决定是否启用轮询,本条不自动解除。
- **main 红了**:修复 PR 优先,修好前不合并其他 PR。
- **冷读**不作为发布门槛,不单开 issue。冷读派独立 subagent 执行,它不继承写作会话的上下文,逐段标注四类:卡住(缺前置)、信了没懂(结论无推导)、读累(结构与措辞摩擦)、找不到(信息不在预期位置),并注明「材料缺失」或「有材料没写」;只产出定位清单,不给通过与否的结论。阻塞修订的判据只有三类:无证据的结论、未定义的术语、缺结构图或表;措辞强弱与机制解释记为非阻塞建议,写在 issue 评论里。是否顺畅由 kitsnail 读构建产物判断。修订最多一轮自动修订,之后由 kitsnail 阅读发布产物确认。

## 决策

写入 `docs/decisions.md`,追加式。收录条件:**有两个以上可行方案,且选错代价高、难回退**。流程规则、写作约定、命令用法写在本文件,不入决策日志。

- 每条 5 到 10 行:编号(D-001)、日期、状态、背景、决定、否决的备选(一行)、后果。
- 被推翻时只改旧条目的状态行为 `Superseded by D-0xx`,再追加新条目。
- 长篇比较留在带 `decision` 标签的 issue,日志里只放链接。
- 超过 30 条时由 kitsnail 决定是否合并整理。

## 命令

```bash
python3 -I tools/atlas.py test              # 工具与守卫的测试(标准库 unittest)
python3 -I tools/atlas.py check             # 全部守卫,通过输出一行
python3 -I tools/atlas.py build [--out DIR] # content/ + site/ → public/
python3 -I tools/atlas.py evidence …        # 证据层的取证、摘录、核对、校验;`evidence todo` 列出还不是 supported 的论断([D-006](docs/decisions.md))
python3 -I tools/atlas.py verify-live URL [--wait SECONDS] [--expect FILE]   # 合并后核对线上:轮询到 200,并与产物字节数比对
python3 -I tools/atlas.py pr-check --body-file F --files-file F --messages-file F [--branch B] [--title T] [--publish yes]   # CI 用:PR 署名行、Closes/Refs、正文四段、分支名、标题
python3 -I tools/atlas.py publishes BASE_REF   # CI 用:列出相对 BASE_REF 改为 reviewed 的页面
python3 -I tools/atlas.py issue-check --body-file F --labels A,B   # CI 用:issue 的类型标签与依赖段
```

本地与 CI 调用同一组命令,命令清单只在此处(`check` 校验它与 `atlas.py` 的子命令一致)。npm 仅用于固定版本的 wrangler,不承载项目命令([D-007](docs/decisions.md))。

## 构建与部署

- 产物入库,CI 构建到临时目录并与 `public/` 做 `diff -r`,不一致则失败([D-001](docs/decisions.md))。
- 页面元信息写在页面文件头,构建汇总索引与 sitemap([D-002](docs/decisions.md))。
- 部署:Cloudflare Workers 静态资源,只部署 `public/`,Cloudflare 侧不构建([D-003](docs/decisions.md))。dashboard → Settings → Build 的值(Cloudflare 只从这里读,`wrangler.jsonc` 写不了):构建命令**留空**,部署命令 `npx wrangler deploy`,根目录留空。`public/` 必须在提交里,否则部署因目录不存在而失败。
- 规范网址不带 `.html`;`404.html` 由构建生成。
- 分支保护:只要求 GitHub Actions 的 `build`,不要求分支与 main 同步([D-004](docs/decisions.md))。
- 页面元信息必含 `status`(`draft` 或 `reviewed`);`draft` 页不进 `public/` 的页面、索引与 sitemap,kitsnail 人工确认后改为 `reviewed` 才发布([D-008](docs/decisions.md))。
- 聚合产物(索引页、sitemap)在并发合并后冲突时,重新构建,不手工合并。

## 边界

- **自主**:读、本地构建、起草、分支上提交、跑检查、开 PR、检查全绿后合并。
- **先问**:仓库可见性与设置、分支保护、凭据、新增顶层目录、需要取舍的决策项(给 2 到 3 个方案与推荐)。
- **禁止**:凭据入库、直推 `main` 或强推、绕过守卫、编造出处、手改 `public/`。
