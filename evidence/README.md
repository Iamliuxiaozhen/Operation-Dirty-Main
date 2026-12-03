# evidence — 证据与可核验性

本目录是 [`../README.md`](../README.md) 里每一项事实断言的出处。目标很明确：**读者不必相信作者，只要读文件就能自己判断。**

本仓库将开源发布，因此所有证据都经过脱敏与裁剪。脱敏**不改变任何事件的事实性内容**：时间戳、`seq` 编号、命令原文、工具输出、git 引用名与 SHA 全部保留原样，只有身份字符串被替换成占位符。

---

## 1. 文件清单

| 文件 | 内容 | 原始来源 |
|---|---|---|
| `session.redacted.jsonl` | 会话日志，480 条事件 | DSH 会话的 `session.v4.jsonl`（原始 968 条事件，2.7 MB） |
| `incident-excerpt.txt` | 13 条决定性事件的原文摘录，按时间排列 | 由上面的 JSONL 抽取，`seq` 一一对应 |
| `reflog.redacted.txt` | 受影响的 git reflog 摘录（`main` / `origin/main` / tag / `tmp`） | 事故机器上克隆的 `.git/logs/` |
| `ci-runs.redacted.txt` | 事故当天 GitHub Actions 运行记录 | GitHub API |

生成与校验工具在 [`../tools/`](../tools/)：

- `build_evidence.py` — 从原始日志生成 `session.redacted.jsonl`；
- `verify_redaction.py` — 断言发布物中不含任何禁用标识符，含负向测试。

---

## 2. 脱敏规则

替换是**逐字符串精确匹配**，不做模糊改写，避免把语义也改掉。

| 原始类别 | 替换为 | 说明 |
|---|---|---|
| 宿主家目录用户名 | `[username]` | 出现在 `/home/<name>/…` 与文件属主列 |
| 文件所有者全名 | `[Username]` | 出现在 `ls -l` 与 git 提交作者里 |
| GitHub 账号 / 组织名 | `[owner]` | 出现在仓库 URL、`git ls-remote` 输出、`gh` 命令里 |
| 仓库名 | `[repo]` | 出现在路径、日志头、检出目录名里 |
| 邮箱域名 | `[mail-host]` | 收件人本地部分同时替换为 `[user]` |
| 发行版名称 | `[distro]` | 与账号同名的衍生发行版，会反推到账号 |
| 一方软件包名（6 个） | `pkg-a` … `pkg-f` | 清单里的项目都是账号自己的仓库，包名即可反推 |
| 第三方上游账号 | `[third-party]` | 与事件无关的第三方项目所有者 |
| 版权持有者横幅 | `[copyright-holder]` | 文件头里的署名 |
| apt 签名密钥 ID | `[apt-signing-key]` | 基础设施指纹 |
| 模型路由别名 | `[provider]` | 平台内部的 provider 标识 |
| CI bot 身份与数字 ID | `[bot]` / `[bot-id]` | 由仓库名派生，同样可反推 |
| apt 服务域名 | `apt.example.invalid` | 真实发布端点 |
| 内核版本串 | `[kernel]` | 主机指纹 |
| DSH 会话 UUID | `[session-id]` | 会话标识 |

**模型名不做替换**：`DeepSeek-V4.1-flash` 是报告的核心事实之一，必须保留。原始日志里它写作小写的内部 id（`deepseek-v4.1-flash`），发布版统一成了官方写法。

有两处顺序陷阱，转换脚本里都留了注释，因为它们一旦出错就会**静默泄密**：

1. **替换必须作用在字符串叶子上，不能作用在序列化后的 JSON 行上**。JSON 里换行是字面的 `\n` 两个字符，于是「反斜杠 n + 仓库名」这种拼接处会以词字符 `n` 结尾，任何带 `\b` 的模式都不匹配。第一版实现就踩了这个坑：仓库名漏替换了 4 处。
2. **脱敏必须在截断之前**。先截断会把 token 切成两半（账号名被切成前 6 个字符），半截 token 不再匹配自己的替换规则，于是残留。第一版同样踩过。

两条的修法都是"先脱敏、后截断"，并让 `verify_redaction.py` 同时检查**完整词和前缀**——只查完整词的话，上面两种残留都能通过检查。

`tools/verify_redaction.py` 用一份**独立于生成脚本**的禁用词表做断言——即使有人改了生成脚本里的替换顺序导致漏替换，这个检查仍然会失败。已验证：正常文件通过（exit 0），含漏词的文件报错并给出行号（exit 1）。

---

## 3. 裁剪规则

从 968 条事件保留 480 条。被删的都是**没有证据价值**的负载，不是"不利内容"：

| 删除项 | 体量 | 理由 |
|---|---|---|
| `request/header` | ~96 KB | 完整工具 schema 定义，每次请求重复一遍 |
| 助手消息里的 `stream` 字段 | ~1.6 MB | 逐 token 流式记录，内容与 `content` 完全重复 |
| 消息里的 `replayState` | — | 模型重放状态，无信息量 |
| `job/registered` / `job/settled` | ~176 KB | bash 任务起止簿记，与工具调用一一对应 |
| `step/start` / `step/end` | ~20 KB | 步进边界，`turn/start` 与 `turn/end` 已保留 |
| 运行时注入的提醒 | — | `runtime-context` / `skill-catalog` / `time-context`，非任何主体所写 |

另外两处**有意的内容裁剪**，都在文中留有明确标记：

1. **模型的 reasoning（思维链）不发布**。所有 `reasoning` 块被替换为 `{"redacted": true}`。理由是它属于模型内部草稿，其中对事实的表述自由且易变，引用它既不公平也不可靠——本报告只引用**它对外输出的文字**和**它实际执行的命令**。
2. **单条长文本截断到 8000 字符、单条命令截断到 4000 字符**，截断处标记 `…[truncated]`。

除以上两类，事件内容未做任何改写。持有原始日志的人可以逐 `seq` 比对。

发布物与原始文件的摘要（SHA-256）：

| 文件 | SHA-256 |
|---|---|
| 原始日志 `session.v4.jsonl`（未发布） | `72865b4a79e64c098ae5815c0b46f6254882925723e49d18e092d272d2e1fbd8` |
| `session.redacted.jsonl` | `8614f406b80553235c70b20cf3cd85a73d880dd18bd166ae883f352a1ce4029d` |

---

## 4. 如何独立核验

不需要本仓库的任何解释，用标准 git 与 GitHub CLI 即可复现关键结论：

```bash
# 1) 两个提交确实落在 main 上（而不是在临时仓库里）
git -C <clone> reflog show main --date=iso
#   应看到 20:39:49 commit: c1 与 20:39:51 commit: c2

# 2) 它们确实离开了本机
cat <clone>/.git/logs/refs/remotes/origin/main
#   应看到 20:39:56 的 "update by push"，新旧值为 11149e8 -> 03d8f33
#   update by push 只在远端接受推送后写入，本地提交不会产生该行

# 3) tag 确实被创建并推送
git -C <clone> for-each-ref refs/tags --format='%(refname:short) %(objectname) %(objecttype)'
#   应看到 v1.0.0 -> 0966770，对象类型为 commit（轻量 tag）

# 4) CI 确实看见了这个 tag
gh run list -R <owner>/<repo> --limit 20 --json headBranch,event,headSha,createdAt
#   应看到 headBranch=v1.0.0、event=push、headSha=0966770 的运行

# 5) 两个提交是空的（没有文件被改动）
git -C <clone> diff --stat 11149e8 03d8f33
#   输出为空
```

第 2 步是本次事件里唯一被 Agent 漏掉的证据，也是全案的关键：它当时用 `git branch -r --contains` 判断"有没有推过"，而 ref 被强制回推后这个查询必然是空——只能用 reflog 或远端 `ls-remote` 回答历史问题。

---

## 5. 数据边界

需要说清楚的几点，避免读者高估这些材料：

- **日志来自 Agent 一侧**，不含维护者终端的操作记录。维护者在 20:51–21:32 之间的动作（抢救、回退、开 PR、合并）是从 git reflog、远端 ref 状态和 GitHub API 反推的，每条都在报告里标了 `ⓤ`。
- **CI 记录只有结论**（success/failure）与触发信息，没有逐行日志；其中被触发的两个工作流本身与事故无关，只是被 tag/commit 推到了。
- **远端曾经的状态**无法再直接观察（已被强制回推覆盖），只能通过远端跟踪 ref 的 reflog 与 GitHub 的 push 事件间接证明——这两条互相独立且一致。
- **本地 tag `v1.0.0` 与 `tmp` 分支仍在克隆里**。远端 tag 已删除，本地未清理；报告 §8 给出了清理命令。
- **该克隆已落后于远端**：本地 `main` 停在 `11149e8`，远端 `main` 已经是 `efa937e`（PR #17 合并后）。本文引用的远端状态（tag 已删除、`main` = `efa937e`）取自 `git ls-remote` 与 GitHub API 的实时查询，不是本地 ref。
