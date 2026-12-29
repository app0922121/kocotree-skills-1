# 09 · 一份 Skill 同时给 Codex 和 Claude Code 用

何时读：阶段 5 写 frontmatter 和起名时、阶段 6 写安装说明时、阶段 7 测触发时。

核查日期 2026-12-29。两边更新很快，**满 90 天或升级大版本后复核**（Codex 看官方 skills 文档和 releases，Claude Code 看官方 skills 文档）。

---

## 1 · 格式：一份 SKILL.md 两边通用

两边都遵守 Agent Skills 开放标准（agentskills.io）。

- 必填只有两个字段：
  - `name`：≤64 字符，只能用小写英文字母、数字和连字符，**和文件夹同名**，不要包含 `claude` 或 `anthropic`；
  - `description`：≤1024 字符。
- 可选字段只用这几个：`license`、`metadata`（`version` 放在这里）、`compatibility`。这样上传到别的平台也不会报错。
- 目录结构两边都认：`scripts/`、`references/`、`assets/`。
- 脚本优先用 **Python 标准库**写，Mac 和 Windows 都能跑；不要只写 `.sh`。命令写成 `python3 "<本 Skill 目录>/scripts/…"`：Skill 运行时当前目录不一定是 Skill 文件夹。Windows 上没有 `python3` 命令，依次试 `py -3`、`python`；都没有就是这台电脑没装 Python，要停下来找人装，不能当成缺数（这条至今未在 Windows 实机验证）。
- Codex 专属的 `agents/openai.yaml` 可选，只管 Codex app 里的显示名称和默认提示。**不要写 `policy.allow_implicit_invocation: false`**：社区报告写了它，Skill 在模型那边就「消失」了。

## 2 · 触发：两边差别最大的地方

| | Claude Code | Codex（CLI 0.176.0 起，2026-12-10 发布） |
|-|-|-|
| 自动选中靠什么 | `description` | **默认只看 `name`**：模型拿到的 skill 列表里只有名字和位置，没有 description（官方发布说明 #65812；文档说 name 和任务对得上才会被选中） |
| 手动调用 | `/名字` | `$名字` |
| 恢复看 description | — | `~/.codex/config.toml` 里写 `[features]` 下的 `omit_skill_descriptions = false`，然后重启 |

由此推出四条写法：

1. **name 本身要说清做什么**：用英文动词＋对象，例如 `purchase-order-precheck`、`kb-publish-guard`，不要用 `tool1`、`my-skill`、`kk-helper`。name 只能是英文，中文提问很难靠 name 自动匹配上。
2. **description 仍要写好**：Claude Code 和老版本 Codex 靠它。最关键的用途和触发说法放在前 200 字。
3. **教同事显式调用**：上手卡里写死 `$名字`（Codex）和 `/名字`（Claude Code）。不要指望自动触发。
4. **团队要不要统一开 `omit_skill_descriptions = false`**：这会改每台电脑的 Codex 配置，由 FDE/AI 部决定并统一下发，本 skill 只给建议，不替用户改配置。

## 3 · 装在哪

两边**没有一个共同目录**，必须放两份（复制，或在维护者自己电脑上用软链接）：

| 工具 | 个人级 | 项目级（团队共用仓库） |
|-|-|-|
| Codex | `~/.agents/skills/<名字>/`（旧路径 `~/.codex/skills` 目前仍兼容） | `<仓库>/.agents/skills/<名字>/`（从当前目录往上找到仓库根） |
| Claude Code | `~/.claude/skills/<名字>/`（官方说明不读 `.agents/`） | `<仓库>/.claude/skills/<名字>/` |

Windows 上的家目录推断是 `%USERPROFILE%`，**未在 Windows 实机验证**。第一次给 Windows 同事装，要按 §5 验一遍。

**团队分发建议**：在团队 Git 仓库里放 `skills/<名字>/`，配 `assets/install/` 里的两个安装脚本，把它们复制到两处个人目录。不要把软链接提交进仓库：Windows 上检出后软链接会变成一行文字。

## 4 · 安装脚本

`assets/install/install.sh`（Mac）和 `assets/install/install.ps1`（Windows）会把一个 Skill 文件夹复制到上面两处个人目录。覆盖旧版前会先把旧版备份成带日期的文件夹。交付时把它们和 Skill 一起给同事。

## 5 · 装完必做的验证（交付前写进上手卡）

1. Codex：重启后输入 `$`，列表里要有这个 Skill；再新开一个会话问「你有哪些可用的 skill」，确认模型那边也能看到。界面里看得到、模型看不到的情况，社区有过报告。
2. Claude Code：输入 `/名字`，能补全出来。
3. 触发测试：准备「该触发」和「相近但不该触发」的中文说法各 5 条以上，两边各跑一遍。Codex 按新版默认配置（不带 description）测，因为新装的同事都是这个配置。
4. 跑一次用假数据的完整流程，看停算、停手、回读是否真的拦住了问题。
