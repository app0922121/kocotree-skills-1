#!/usr/bin/env python3
"""缺数停算门禁（模板，复制进你的 Skill 后按需改）。

检查一份导出（CSV / TXT / XLSX）能不能开算：
  1. 有数据（只有表头的空导出不算）；表头没有重复列名；
  2. 必需字段都在（表头前后空格不算差别；缺字段时如果第二行像表头，提示「第一行可能是标题」）；
  3. 必需字段没有空值：空白、「-」「null」「#N/A」「NaN」「无」「/」都算空；
  4. 给了 --key：主键没有重复行（导出拼接了两次这类）；
  5. 给了 --date-col：日期列存在、每个日期都读得懂；再给 --start/--end 时每一天都要有数据；范围外的日期只提示不拦；
  6. 给了 --expect-header：和上次存下的表头比，列变了就提示（后台改版）；文件不存在时把本次表头存进去。

用法：
  python3 check_input.py 数据.xlsx --required 商品ID,日期,销售额 --key 商品ID,日期 --date-col 日期 --start 2026-12-21 --end 2026-12-27
退出码：0 可以开算；2 不能开算（数据问题，要人补）；1 文件读不了；3 调用参数写错（AI 自己改参数重跑，不要让人补数据）。
"""
import argparse
import datetime as dt
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tablefile import TableError, read_table  # noqa: E402

NULLS = {"", "-", "--", "—", "null", "none", "nan", "#n/a", "n/a", "na", "无", "/", "空"}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f"参数写错了：{message}（这是调用问题，改参数重跑，不是数据问题）")
        sys.exit(3)


def is_null(v):
    return str(v if v is not None else "").strip().lower() in NULLS


def to_date(v):
    if isinstance(v, (dt.datetime, dt.date)):
        return v if isinstance(v, dt.date) and not isinstance(v, dt.datetime) else v.date()
    s = str(v or "").strip()
    m = re.match(r"^(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})", s) or re.match(r"^(\d{4})(\d{2})(\d{2})$", s)
    if m:
        try:
            return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    if re.match(r"^\d{5}(\.\d+)?$", s):  # Excel 日期序号
        return dt.date(1899, 12, 30) + dt.timedelta(days=int(float(s)))
    return None


def main():
    ap = Parser()
    ap.add_argument("file")
    ap.add_argument("--required", required=True, help="逗号分隔的必需字段")
    ap.add_argument("--key", help="主键列（可多列，逗号分隔），用来查重复行")
    ap.add_argument("--date-col")
    ap.add_argument("--start")
    ap.add_argument("--end")
    ap.add_argument("--expect-header", help="存表头的文件；第一次跑会创建")
    a = ap.parse_args()
    if bool(a.start) != bool(a.end) or (a.start and not a.date_col):
        ap.error("查缺天要同时给 --date-col、--start、--end 三个参数")
    start, end = (to_date(a.start), to_date(a.end)) if a.start else (None, None)
    if a.start and not (start and end and start <= end):
        ap.error("--start / --end 要写成 2026-12-21 这样，且开始不晚于结束")

    try:
        head, rows = read_table(a.file)
    except TableError as e:
        print(f"文件读不了：{e}")
        sys.exit(1)

    problems, notes = [], []
    if not rows:
        problems.append("文件里没有数据行（只有表头或是空文件）：多半是导出时日期或筛选条件选错了")
    req = [x.strip() for x in a.required.split(",") if x.strip()]
    missing = [c for c in req if c not in head]
    if missing:
        problems.append(f"缺字段：{', '.join(missing)}（表头里实际有：{', '.join(head)}）")
        if rows and any(str(v).strip() in missing for v in rows[0].values()):
            problems.append("第一行可能是标题或说明，第二行才是表头：删掉第一行再导出")
    for c in req:
        if c in missing:
            continue
        empty = [i + 2 for i, r in enumerate(rows) if is_null(r.get(c))]
        if empty:
            shown = ", ".join(map(str, empty[:10])) + (" …" if len(empty) > 10 else "")
            problems.append(f"字段「{c}」有 {len(empty)} 行为空或是占位符（表格行号：{shown}）")

    if a.key:
        keys = [k.strip() for k in a.key.split(",") if k.strip()]
        bad_keys = [k for k in keys if k not in head]
        if bad_keys:
            ap.error(f"--key 里的列不在表头：{', '.join(bad_keys)}")
        seen, dup = {}, []
        for i, r in enumerate(rows):
            k = tuple(str(r.get(x, "")).strip() for x in keys)
            if k in seen:
                dup.append(f"{'/'.join(k)}（第 {seen[k]} 行和第 {i + 2} 行）")
            else:
                seen[k] = i + 2
        if dup:
            problems.append(f"主键重复 {len(dup)} 处（导出拼接了两次？）：{'; '.join(dup[:5])}")

    if a.date_col:
        if a.date_col not in head:
            problems.append(f"日期列「{a.date_col}」不在表头里（表头里实际有：{', '.join(head)}）")
        else:
            bad = [i + 2 for i, r in enumerate(rows) if not is_null(r.get(a.date_col)) and to_date(r.get(a.date_col)) is None]
            if bad:
                problems.append(f"日期列有 {len(bad)} 行读不懂（表格行号：{', '.join(map(str, bad[:10]))}）")
            if start:
                have = {to_date(r.get(a.date_col)) for r in rows}
                lack, d = [], start
                while d <= end:
                    if d not in have:
                        lack.append(d.isoformat())
                    d += dt.timedelta(days=1)
                if lack:
                    problems.append(f"缺天：{', '.join(lack)}")
                out = sorted({x.isoformat() for x in have if x and not (start <= x <= end)})
                if out:
                    notes.append(f"有范围外的日期（{', '.join(out[:5])}），计算时会排除，确认导出范围选对了")

    if a.expect_header:
        if os.path.exists(a.expect_header):
            old = [h.strip() for h in open(a.expect_header, encoding="utf-8").read().split("\n") if h.strip()]
            added, gone = [h for h in head if h not in old], [h for h in old if h not in head]
            if added or gone:
                notes.append(f"表头和上次不一样（后台可能改版）：新增 {added or '无'}，少了 {gone or '无'}。先确认口径没变")
        else:
            with open(a.expect_header, "w", encoding="utf-8") as f:
                f.write("\n".join(head) + "\n")

    print(f"共 {len(rows)} 行。")
    for n in notes:
        print("提示：" + n)
    if problems:
        print("不能开算：")
        for p in problems:
            print(" - " + p)
        print("请补齐后再跑；不要用不全的数据出结果。")
        sys.exit(2)
    print("检查通过，可以开算。")


if __name__ == "__main__":
    main()
