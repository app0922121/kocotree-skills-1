#!/usr/bin/env python3
"""写后回读核对（模板）。

把「准备写进去的」和「写完从正式表/后台重新导出的」两份表（CSV / TXT / XLSX）按主键逐行比：
  - 有没有漏写的主键；回读里主键有没有重复（重复导入）；
  - 指定字段逐行是否一致：日期 2027/1/12、2027-01-12、2027-01-12 00:00:00 视为相同；
    数字只在 --sum 和 --numeric 列里按数值比（100 与 100.00 相同），编码类字段（SKU、单号、色码）按原样比，前导零不能丢；
  - 指定金额/数量列合计是否守恒；读不懂的数字单独报，不按 0 算；空值按 0 计并注明；
  - 给了 --baseline（写入前的导出）时：回读可以是全量导出，计划外的行必须和写入前一模一样、一行不能少；
    计划内的行，除了这次要改的字段，其他列也必须和写入前一样；没给 --baseline 时：回读里多出来的主键都报出来。
主键会去掉 ="…" 外壳、首尾空格，全角字母数字转半角；像 3.01235E+18 这种被 Excel 改成科学计数的主键会单独提示。

用法：
  python3 readback_check.py 计划写入.csv 回读导出.xlsx --key 单号 --fields 交期,数量 --sum 金额 [--numeric 数量] [--baseline 写入前导出.csv]
  只核主键在不在时显式写 --keys-only。
退出码：0 一致；2 有差异（逐条列出，交人处理，不要当作成功）；1 文件问题；3 调用参数写错（AI 改参数重跑，不要让人补数据）。
"""
import argparse
import os
import re
import sys
import unicodedata
from decimal import Decimal, InvalidOperation

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tablefile import TableError, read_table  # noqa: E402

DATE_RE = re.compile(r"^(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})日?(?:[ T]00:00(?::00)?(?:\.0+)?)?$")
SCI_RE = re.compile(r"^\d(\.\d+)?[eE]\+\d+$")


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f"参数写错了：{message}（这是调用问题，改参数重跑，不是数据问题）")
        sys.exit(3)


def load(path, key, cols, name):
    try:
        head, rows = read_table(path)
    except TableError as e:
        print(f"{name}文件读不了：{e}")
        sys.exit(1)
    if key not in head:
        print(f"{name}里没有主键列「{key}」（表头：{', '.join(head) or '空'}）")
        sys.exit(1)
    lack = [c for c in cols if c not in head]
    if lack:
        print(f"{name}里没有列：{', '.join(lack)}（表头：{', '.join(head)}）。列名写错就改参数重跑；后台改了列名先确认口径")
        sys.exit(1 if name != "计划写入" else 3)
    return head, rows


def num(v):
    s = str(v if v is not None else "").replace(",", "").replace("¥", "").replace("￥", "").strip()
    if s == "":
        return Decimal(0)
    try:
        return Decimal(s)
    except InvalidOperation:
        return None


def key_of(v):
    s = unicodedata.normalize("NFKC", str(v if v is not None else "")).strip()
    if s.startswith('="') and s.endswith('"'):
        s = s[2:-1]
    return s.strip()


def norm(v, numeric=False):
    s = unicodedata.normalize("NFKC", str(v if v is not None else "")).strip()
    m = DATE_RE.match(s)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    if numeric:
        n = num(s)
        if n is not None:
            return format(n.normalize(), "f") if n else "0"
    return s


def index(rows, key, name, diffs):
    m, dup = {}, set()
    sci = [key_of(x.get(key)) for x in rows if SCI_RE.match(key_of(x.get(key)))]
    if sci:
        diffs.append(f"{name}里主键像被 Excel 改成了科学计数（{', '.join(sci[:3])}）：请从后台重新导出，或把主键列设成文本再另存")
    for x in rows:
        k = key_of(x.get(key))
        if k in m:
            dup.add(k)
        m[k] = x
    if dup:
        diffs.append(f"{name}里主键重复 {len(dup)} 个（重复导入？）：{', '.join(sorted(dup)[:10])}")
    return m


def main():
    ap = Parser()
    ap.add_argument("planned")
    ap.add_argument("readback")
    ap.add_argument("--key", required=True)
    ap.add_argument("--fields", default="", help="逐行比对的字段，逗号分隔（除非 --keys-only，至少一个）")
    ap.add_argument("--keys-only", action="store_true", help="确实只核主键在不在")
    ap.add_argument("--sum", default="", help="要核合计守恒的数值字段，逗号分隔")
    ap.add_argument("--numeric", default="", help="按数值比的字段（100 和 100.00 相同），逗号分隔")
    ap.add_argument("--baseline", help="写入前的导出，用来核对没让改的地方没被动过")
    a = ap.parse_args()
    split = lambda s: [x.strip() for x in s.split(",") if x.strip()]
    fields, sums, numeric = split(a.fields), split(a.sum), set(split(a.numeric)) | set(split(a.sum))
    if not fields and not a.keys_only:
        ap.error("没给 --fields：至少写一个要比对的字段；确实只核主键时写 --keys-only")
    cols = list(dict.fromkeys(fields + sums))

    diffs, notes = [], []
    _, p = load(a.planned, a.key, cols, "计划写入")
    _, r = load(a.readback, a.key, cols, "回读导出")
    if not p:
        print("计划写入文件里一行都没有：没有可核对的东西。先确认待写入文件选对了")
        sys.exit(1)
    pm = index(p, a.key, "计划写入", diffs)
    rm = index(r, a.key, "回读导出", diffs)

    lost = sorted(set(pm) - set(rm))
    if lost:
        diffs.append(f"回读里找不到 {len(lost)} 条（没写进去？）：{', '.join(lost[:10])}")
    for k in sorted(set(pm) & set(rm)):
        for f in fields:
            if norm(pm[k].get(f), f in numeric) != norm(rm[k].get(f), f in numeric):
                diffs.append(f"主键 {k} 的「{f}」：计划 {pm[k].get(f)!r}，回读 {rm[k].get(f)!r}")
    for f in sums:
        bad = [k for k in pm if num(pm[k].get(f)) is None] + [k for k in rm if num(rm[k].get(f)) is None]
        if bad:
            diffs.append(f"「{f}」有读不懂的数：{', '.join(sorted(set(bad))[:10])}")
            continue
        empty = sum(1 for k in pm if not str(pm[k].get(f, "")).strip())
        if empty:
            notes.append(f"「{f}」有 {empty} 行是空值，合计时按 0 计")
        sp = sum(num(pm[k].get(f)) for k in pm)
        sr = sum(num(rm[k].get(f)) for k in pm if k in rm)
        if sp != sr:
            diffs.append(f"「{f}」合计不守恒：计划 {sp}，回读 {sr}，差 {sr - sp}")

    others = sorted(set(rm) - set(pm))
    if a.baseline:
        bhead, b = load(a.baseline, a.key, [], "写入前导出")
        bm = index(b, a.key, "写入前导出", diffs)
        rcols = set(r[0].keys()) if r else set()
        gone_cols = [c for c in bhead if c not in rcols and c != a.key]
        if gone_cols:
            diffs.append(f"回读缺列：{', '.join(gone_cols)}（写入前有，回读没有：后台改版或导出选错了模板）")
        comp = [c for c in bhead if c != a.key and c in rcols]
        gone = sorted(set(bm) - set(pm) - set(rm))
        if gone:
            diffs.append(f"计划外的 {len(gone)} 条在回读里不见了：{', '.join(gone[:10])}")
        new = [k for k in others if k not in bm]
        if new:
            diffs.append(f"回读里多出写入前没有的 {len(new)} 条：{', '.join(new[:10])}")
        for k in others:
            if k in bm:
                changed = [c for c in comp if norm(bm[k].get(c), c in numeric) != norm(rm[k].get(c), c in numeric)]
                if changed:
                    diffs.append(f"计划外的 {k} 被改了：{'、'.join(changed)}")
        for k in sorted(set(pm) & set(rm) & set(bm)):
            changed = [c for c in comp if c not in fields and c not in sums
                       and norm(bm[k].get(c), c in numeric) != norm(rm[k].get(c), c in numeric)]
            if changed:
                diffs.append(f"主键 {k} 不该动的列被改了：{'、'.join(changed)}")
    elif others:
        diffs.append(f"回读里多出 {len(others)} 条（不是这次写的？回读是全量导出的话加 --baseline）：{', '.join(others[:10])}")

    print(f"计划 {len(p)} 条，回读 {len(r)} 条。")
    for n in notes:
        print("提示：" + n)
    if diffs:
        print(f"回读有 {len(diffs)} 处差异，不能当作成功：")
        for d in diffs[:50]:
            print(" - " + d)
        if len(diffs) > 50:
            print(f" …另有 {len(diffs) - 50} 处")
        sys.exit(2)
    print("回读一致。" + ("（只核了主键在不在）" if a.keys_only and not fields else ""))


if __name__ == "__main__":
    main()
