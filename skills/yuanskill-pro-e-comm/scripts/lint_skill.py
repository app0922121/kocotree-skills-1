#!/usr/bin/env python3
"""按公司 Skill 入库标准机械检查一个 Skill 目录（references/08-acceptance-standard.md）。

只查「东西写没写、格式对不对」，不判「好不好用」——全绿之后仍要假数据真跑和同事试用。

用法：
  python3 lint_skill.py <Skill 目录>
  python3 lint_skill.py <Skill 目录> --readonly      # 只读类 Skill（不写任何正式表/后台），回读项降为提示
退出码：0 没有 ❌；2 有 ❌；1 目录或 SKILL.md 不存在。
只用 Python 标准库。
"""
import argparse
import os
import re
import sys

NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

# 每项：(标签, 关键词正则, 缺了算 ❌ 还是 ⚠)
SECTIONS = [
    ("【开头】人定什么", r"【开头】|开头.{0,6}人定|人在开头", "x"),
    ("【中间】AI 和脚本干什么", r"【中间】|中间.{0,6}(AI|脚本)", "x"),
    ("【结尾】人盯什么", r"【结尾】|结尾.{0,6}人(盯|看|审)|人在结尾", "x"),
    ("缺数停算", r"停算|缺数|数据不全.{0,10}停|缺.{0,6}(天|字段|文件).{0,10}停", "x"),
    ("冲突停手", r"停手|冲突.{0,10}停|特殊备注", "x"),
    ("写后回读", r"回读", "x"),
    ("运行台账", r"台账", "x"),
    ("第二维护人", r"第二维护人|维护人", "x"),
    ("关停条件", r"关停|停用条件", "w"),
    ("旧手工停用", r"旧手工|停用.{0,10}(手工|旧)", "w"),
    ("踩坑点区块", r"踩坑", "w"),
    ("白话收尾（今天怎么办）", r"今天怎么办|下一步.{0,10}(导入|发给|交回)", "w"),
]

SECRET_RE = re.compile(r"(sk-[A-Za-z0-9]{16,}|api[_-]?key\s*[:=]\s*['\"]?[A-Za-z0-9]{12,}|"
                       r"(secret|token|password)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{12,})", re.I)
ABS_PATH_RE = re.compile(r"(/Users/[^\s/]+|/home/[^\s/]+|/Volumes/[^\s/]+|[A-Za-z]:\\\\?[^\s\\<>]+)")
# 运行时才知道的占位（命令里合法）；其余 <…> 都是没填的模板
RUNTIME = {"本 Skill 目录", "运行编号", "运行人", "输出目录", "本次运行目录", "日期", "文件", "回读导出", "批次",
           "条数", "停手条数", "一致/有差异", "待写入.csv", "试导-前3条.csv", "编号"}
PLACE_RE = re.compile(r"<([^<>\n]{1,60})>|〔待填[^〕]*〕|verb-object-guard|\bxxx\b|（例：")
TEXT_EXT = (".md", ".py", ".txt", ".json", ".yaml", ".yml", ".csv", ".sh", ".js", ".ts", ".env", ".toml",
            ".ini", ".cfg", ".ps1", ".bat", ".cmd")
PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
IDCARD_RE = re.compile(r"(?<!\d)[1-9]\d{5}(19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)")


def idcard_ok(s):
    w = [7, 9, 10, 5, 8, 4, 2, 1, 6, 3, 7, 9, 10, 5, 8, 4, 2]
    return "10X98765432"[sum(int(c) * k for c, k in zip(s[:17], w)) % 11] == s[17].upper()


def parse_frontmatter(text):
    if not text.startswith("---"):
        return None, text
    end = text.find("\n---", 3)
    if end < 0:
        return None, text
    fm_raw, body = text[3:end], text[end + 4:]
    fm, key = {}, None
    for line in fm_raw.splitlines():
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if m:
            key = m.group(1)
            fm[key] = m.group(2).strip()
        elif key and line.startswith((" ", "\t")):
            fm[key] = (fm[key] + " " + line.strip()).strip()
    for k, v in fm.items():
        if v in (">", ">-", "|", "|-"):
            fm[k] = ""
        fm[k] = fm[k].lstrip(">|- ").strip().strip("'\"")
    return fm, body


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("skill_dir")
    ap.add_argument("--readonly", action="store_true")
    a = ap.parse_args()

    d = os.path.abspath(a.skill_dir)
    sk = os.path.join(d, "SKILL.md")
    if not os.path.isfile(sk):
        print(f"❌ 找不到 {sk}")
        sys.exit(1)
    text = open(sk, encoding="utf-8").read()
    fm, body = parse_frontmatter(text)
    res = []  # (级别, 项, 说明)

    def add(level, item, note=""):
        res.append((level, item, note))

    # 1 frontmatter
    if fm is None:
        add("x", "frontmatter", "SKILL.md 开头没有 --- 包起来的 name/description")
        fm = {}
    name, desc = fm.get("name", ""), fm.get("description", "")
    if not name:
        add("x", "name", "缺 name")
    else:
        bad = False
        if not NAME_RE.match(name) or len(name) > 64:
            add("x", "name 格式", f"「{name}」须为小写字母/数字/连字符，≤64 字符")
            bad = True
        if name != os.path.basename(d):
            add("x", "name 与文件夹同名", f"name={name}，文件夹={os.path.basename(d)}")
            bad = True
        if not bad:
            add("ok", "name", name)
    if not desc:
        add("x", "description", "缺 description")
    else:
        if len(desc) > 1024:
            add("x", "description 长度", f"{len(desc)} 字符，超过 1024 上限")
        elif len(desc) > 400:
            add("w", "description 长度", f"{len(desc)} 字符，偏长；装的 Skill 多时会挤占预算，建议 ≤300")
        else:
            add("ok", "description 长度", f"{len(desc)} 字符")
        if not re.search(r"时使用|时用|用于|when", desc, re.I):
            add("w", "description 触发场景", "没写「什么时候用」（用户会怎么说）")
        if not re.search(r"不用于|不要用|不适用|not for", desc, re.I):
            add("w", "description 反例", "没写「不用于……」，容易和相近 Skill 抢触发")
        if re.search(r"我可以|我会|帮你", desc):
            add("w", "description 人称", "去掉「我/你」，写成「做什么＋何时用」")

    # 2 正文结构（公司入库标准）
    for label, pat, lvl in SECTIONS:
        if label == "写后回读" and a.readonly:
            lvl = "w"
        add("ok" if re.search(pat, body) else lvl, label, "" if re.search(pat, body) else "正文里没找到")

    # 3 体量与引用
    lines = body.count("\n") + 1
    add("ok" if lines <= 500 else "x", "正文行数", f"{lines} 行（上限 500）")
    for sub in ("references", "assets", "scripts"):
        p = os.path.join(d, sub)
        if not os.path.isdir(p):
            continue
        for root, _, files in os.walk(p):
            if "__pycache__" in root:
                continue
            for fn in files:
                rel = os.path.relpath(os.path.join(root, fn), d).replace(os.sep, "/")
                if sub == "references" and rel not in text and fn not in text:
                    add("w", "只放不提", f"{rel} 在正文里没写何时读，模型不会主动去读")
    card = os.path.join(d, "先看这里.md")
    if not os.path.isfile(card):
        add("w", "同事上手卡", "没有 先看这里.md：第一次用的同事找不到入口")
    else:
        n = open(card, encoding="utf-8").read().count("〔待填")
        if n:
            add("w", "上手卡待填", f"先看这里.md 还有 {n} 处〔待填〕：逐条列进 to-confirm，找原作者补")

    # 3b 没填的模板占位（复制骨架后没改的地方）
    bad = []
    for m in PLACE_RE.finditer(text):
        g = m.group(1)
        if g is not None and (g.strip() in RUNTIME or re.fullmatch(r"[A-Za-z_]+", g) or g.startswith(("/", "!", "http"))):
            continue
        bad.append(m.group(0)[:30])
    if bad:
        shared = [b for b in bad if "团队共享目录" in b]
        real = [b for b in bad if "团队共享目录" not in b]
        if real:
            add("x", "没填的模板", f"SKILL.md 里还有 {len(real)} 处：{'、'.join(dict.fromkeys(real[:8]))}")
        if shared:
            add("w", "共享目录位置", "SKILL.md 里的 <团队共享目录> 还没换成实际位置：由 AI 部配置后替换，列进 to-confirm")
    if not a.readonly and not os.path.isdir(os.path.join(d, "scripts")):
        add("w", "脚本", "没有 scripts/：停算、回读这类确定性检查建议用脚本，不靠模型自觉")

    # 4 隐私、密钥、写死路径（扫全部文本文件）
    for root, _, files in os.walk(d):
        if "__pycache__" in root:
            continue
        for fn in files:
            fp = os.path.join(root, fn)
            if not (fn.endswith(TEXT_EXT) or fn.startswith(".")):
                continue
            if os.path.abspath(fp) == os.path.abspath(__file__):  # 只跳过本脚本自己（它的规则会误报）
                continue
            rel = os.path.relpath(fp, d)
            try:
                t = open(fp, encoding="utf-8", errors="ignore").read()
            except OSError:
                continue
            for regex, label, lvl in ((SECRET_RE, "疑似密钥", "x"), (ABS_PATH_RE, "写死个人路径", "x"),
                                      (PHONE_RE, "疑似手机号", "w"), (IDCARD_RE, "疑似身份证号", "x")):
                m = None
                for mm in regex.finditer(t):
                    if regex is IDCARD_RE and not idcard_ok(mm.group(0)):
                        continue
                    m = mm
                    break
                if m:
                    add(lvl, label, f"{rel}：{m.group(0)[:40]}")

    icon = {"ok": "✅", "w": "⚠️", "x": "❌"}
    for lvl, item, note in res:
        print(f"{icon[lvl]} {item}" + (f" —— {note}" if note else ""))
    nx = sum(1 for r in res if r[0] == "x")
    nw = sum(1 for r in res if r[0] == "w")
    print(f"\n合计：❌ {nx}　⚠️ {nw}。" + ("结构项齐了；接下来用假数据真跑、请同事试用。" if nx == 0
                                         else "有 ❌ 的只能算半成品草稿，补齐再验。快修老 Skill 时只要求不新增 ❌，原有的列进 to-confirm。"))
    sys.exit(2 if nx else 0)


if __name__ == "__main__":
    main()
