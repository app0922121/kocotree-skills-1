#!/usr/bin/env python3
"""运行台账（模板）：每跑一次记一行，供「2 名非原作者 × 3 批」验收计数，也把「人批的文件」和「执行的文件」绑在一起。

台账文件用 --ledger 指定，放在团队共享目录，不要放在 Skill 安装目录里（升级会被覆盖）。
要同步到飞书多维表的，按公司现有做法另行同步；本脚本只写 CSV。

用法：
  # 生成一个本次运行编号（待写入文件名里用它，多人同一天跑不会互相覆盖）
  python3 run_ledger.py --new-run-id --user 张三
  # 人确认了待写入文件：记下它的指纹
  python3 run_ledger.py --ledger <共享目录>/skill-ledger.csv --skill 采购初核 --user 张三 --run-id <编号> \
      --stage 批准 --file <待写入文件>
  # 真正写入前：核对现在这份文件就是人批过的那份（不一致退出码 2，不许写）
  python3 run_ledger.py --ledger <...> --run-id <编号> --check-file <待写入文件>
  # 跑完（或被拦下）记一行
  python3 run_ledger.py --ledger <...> --skill 采购初核 --user 张三 --run-id <编号> --stage 完成 \
      --batch 2026-12-29 --items 132 --stopped 3 --readback 一致 --real --note "3 条冲突交人"
  # 验收计数（只数真实数据、非原作者）
  python3 run_ledger.py --ledger <...> --summary --author 原作者
退出码：0 成功；2 指纹不一致或未批准（不许写入）；1 文件问题；3 调用参数写错。
"""
import argparse
import csv
import datetime as dt
import hashlib
import os
import secrets
import sys
from collections import defaultdict

COLS = ["时间", "运行编号", "Skill", "运行人", "阶段", "批次", "真实数据", "处理条数", "停手条数",
        "回读结果", "文件", "文件指纹", "备注"]


class Parser(argparse.ArgumentParser):
    def error(self, message):
        print(f"参数写错了：{message}（这是调用问题，改参数重跑）")
        sys.exit(3)


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def read_rows(ledger):
    if not os.path.exists(ledger):
        return []
    with open(ledger, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if rows and not {"Skill", "运行人", "批次"} <= set(rows[0]):
        print("台账表头不对（要有 Skill、运行人、批次 等列），先检查台账文件。")
        sys.exit(1)
    return rows


def main():
    ap = Parser()
    ap.add_argument("--ledger")
    ap.add_argument("--new-run-id", action="store_true")
    ap.add_argument("--run-id", default="")
    ap.add_argument("--skill")
    ap.add_argument("--user")
    ap.add_argument("--stage", default="完成", choices=["批准", "完成", "停算", "停手"])
    ap.add_argument("--batch", default="")
    ap.add_argument("--real", action="store_true", help="用的是真实业务数据（不写就记成测试）")
    ap.add_argument("--items", type=int, default=0)
    ap.add_argument("--stopped", type=int, default=0)
    ap.add_argument("--readback", default="未回读", choices=["一致", "有差异", "未回读", "不适用"])
    ap.add_argument("--file", help="待写入文件：记下指纹")
    ap.add_argument("--check-file", help="核对这份文件和「批准」那一行的指纹一致")
    ap.add_argument("--note", default="")
    ap.add_argument("--summary", action="store_true")
    ap.add_argument("--author", default="", help="原作者（逗号分隔可多个），验收计数时排除")
    a = ap.parse_args()
    clean = lambda s: (s or "").strip()

    if a.new_run_id:
        print(f"{dt.datetime.now():%Y%m%d-%H%M%S}-{clean(a.user) or '匿名'}-{secrets.token_hex(2)}")
        return
    if not a.ledger:
        ap.error("要给 --ledger（台账文件位置）")

    if a.check_file:
        if not a.run_id:
            ap.error("--check-file 要和 --run-id 一起给")
        ok = [r for r in read_rows(a.ledger) if r.get("运行编号") == a.run_id and r.get("阶段") == "批准"]
        if not ok:
            print(f"台账里没有运行编号 {a.run_id} 的「批准」记录：人还没确认，不能写入。")
            sys.exit(2)
        if not os.path.exists(a.check_file):
            print(f"找不到文件 {a.check_file}")
            sys.exit(1)
        if sha(a.check_file) != ok[-1].get("文件指纹"):
            print("这份文件和人批准时的不是同一份（批准后被改过或换了文件）：不能写入，重新给人确认。")
            sys.exit(2)
        print("指纹一致：就是人批准的那份，可以写入。")
        return

    if a.summary:
        authors = {clean(x) for x in a.author.split(",") if clean(x)}
        runs = defaultdict(lambda: defaultdict(set))
        skipped = defaultdict(int)
        for row in read_rows(a.ledger):
            sk, u = clean(row.get("Skill")), clean(row.get("运行人"))
            if row.get("阶段", "完成") == "批准":
                continue
            if row.get("真实数据", "是") != "是" or u in authors:
                skipped[sk] += 1
                continue
            runs[sk][u].add(clean(row.get("批次")))
        if not runs and not skipped:
            print("台账还没有记录。")
        for sk in sorted(set(runs) | set(skipped)):
            users = runs[sk]
            ok = [u for u, b in users.items() if len(b) >= 3]
            print(f"{sk}：" + ("；".join(f"{u} {len(b)} 批" for u, b in users.items()) or "无合格记录")
                  + f"（跑满 3 批的非原作者：{len(ok)} 人，入库要 ≥2 人；另有 {skipped[sk]} 条测试或原作者记录不计）")
        if not authors:
            print("提示：没给 --author，原作者的记录也被算进去了；验收时要加上。")
        return

    for need in ("skill", "user"):
        if not clean(getattr(a, need)):
            ap.error(f"记一行需要 --{need}")
    if a.stage == "批准" and not a.file:
        ap.error("「批准」要用 --file 给出人确认的那份待写入文件")
    if a.stage != "批准" and not clean(a.batch):
        ap.error("记运行结果需要 --batch（批次，例如日期）")
    fp = ""
    if a.file:
        if not os.path.exists(a.file):
            print(f"找不到文件 {a.file}")
            sys.exit(1)
        fp = sha(a.file)
    new = not os.path.exists(a.ledger)
    os.makedirs(os.path.dirname(os.path.abspath(a.ledger)), exist_ok=True)
    try:
        with open(a.ledger, "a", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            if new:
                w.writerow(COLS)
            w.writerow([dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), clean(a.run_id), clean(a.skill), clean(a.user),
                        a.stage, clean(a.batch), "是" if a.real else "否", a.items, a.stopped, a.readback,
                        os.path.basename(a.file) if a.file else "", fp, a.note])
    except PermissionError:
        print(f"台账写不进去：{a.ledger} 可能正被 Excel 或别人打开着。关掉后重跑这一条；这次运行本身不受影响。")
        sys.exit(1)
    print(f"已记入台账：{a.ledger}")


if __name__ == "__main__":
    main()
