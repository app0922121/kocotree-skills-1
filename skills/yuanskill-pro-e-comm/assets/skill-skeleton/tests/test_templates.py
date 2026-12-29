#!/usr/bin/env python3
"""模板脚本的边界测试（含架构审查实跑复现的假绿、误报）。用法：python3 tests/test_templates.py（在 Skill 文件夹里跑）。
每条测试写的是「应该怎样」；全过打印 OK，有失败退出 1。改脚本后先跑这个。"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
S = os.path.join(HERE, "..", "scripts")
fails = []


def run(script, *args):
    p = subprocess.run([sys.executable, "-I", os.path.join(S, script), *args],
                       capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def w(d, name, text, enc="utf-8"):
    path = os.path.join(d, name)
    with open(path, "w", encoding=enc, newline="") as f:
        f.write(text)
    return path


def expect(label, got, want, out=""):
    if got != want:
        fails.append(f"{label}：退出码 {got}，应为 {want}\n    {out.strip()[:200]}")


with tempfile.TemporaryDirectory() as d:
    R = "单号,新交期"
    # check_input
    expect("只有表头应停算", run("check_input.py", w(d, "a.csv", "单号,新交期\n"), "--required", R)[0], 2)
    rc, out = run("check_input.py", w(d, "b.csv", "单号,日期\nA,2026-12-01\n"), "--required", "单号",
                  "--date-col", "交易日期", "--start", "2026-12-01", "--end", "2026-12-01")
    expect("日期列不存在应停算", rc, 2, out)
    rc, out = run("check_input.py", w(d, "c.csv", "单号,日期\nA,2026-12-01\n"), "--required", "单号",
                  "--date-col", "日期", "--start", "2026-12-01")
    expect("只给 --start 应报参数错（退出码 3，和数据问题分开）", rc, 3, out)
    rc, out = run("check_input.py", w(d, "d.csv", "单号,日期\nA,2026/1/5\nB,2026/1/6\n"), "--required", "单号",
                  "--date-col", "日期", "--start", "2026-01-05", "--end", "2026-01-06")
    expect("2026/1/5 写法应能认出", rc, 0, out)
    rc, out = run("check_input.py", w(d, "e.csv", " 单号 ,新交期\nA,2027-01-01\n"), "--required", R)
    expect("表头带空格应能认出", rc, 0, out)
    rc, out = run("check_input.py", w(d, "f.csv", "单号,新交期\nA,2027-01-01\n,\n"), "--required", R)
    expect("末尾全空行应忽略", rc, 0, out)
    rc, out = run("check_input.py", w(d, "g.csv", "单号,日期\nA,2026-12-01\nB,不是日期\n"), "--required", "单号",
                  "--date-col", "日期", "--start", "2026-12-01", "--end", "2026-12-01")
    expect("日期读不懂应停算", rc, 2, out)
    rc, out = run("check_input.py", w(d, "h.csv", "单号,新交期\nA,2027-01-01\n", enc="gb18030"), "--required", R)
    expect("GBK 文件应能读", rc, 0, out)

    # readback_check
    P = w(d, "p.csv", "单号,新交期,金额\nA,2027-01-12,100\nB,2027-01-13,50\n")
    expect("一致应通过", run("readback_check.py", P, w(d, "r0.csv", "单号,新交期,金额\nA,2027/1/12,100.00\nB,2027-01-13,50\n"),
                            "--key", "单号", "--fields", "新交期", "--sum", "金额")[0], 0)
    expect("回读主键重复应报", run("readback_check.py", P, w(d, "r1.csv", "单号,新交期,金额\nA,2027-01-12,100\nA,2027-01-12,100\nB,2027-01-13,50\n"),
                              "--key", "单号", "--fields", "新交期", "--sum", "金额")[0], 2)
    expect("金额读不懂应报", run("readback_check.py", P, w(d, "r2.csv", "单号,新交期,金额\nA,2027-01-12,一百\nB,2027-01-13,50\n"),
                            "--key", "单号", "--fields", "新交期", "--sum", "金额")[0], 2)
    BASE = w(d, "base.csv", "单号,新交期,金额\nA,2027-01-10,100\nB,2027-01-10,50\nC,2027-01-20,80\n")
    rc, out = run("readback_check.py", P, w(d, "r3.csv", "单号,新交期,金额\nA,2027-01-12,100\nB,2027-01-13,50\nC,2027-01-20,80\n"),
                  "--key", "单号", "--fields", "新交期", "--sum", "金额", "--baseline", BASE)
    expect("全量回读＋其余没动应通过", rc, 0, out)
    rc, out = run("readback_check.py", P, w(d, "r4.csv", "单号,新交期,金额\nA,2027-01-12,100\nB,2027-01-13,50\nC,2027-01-25,80\n"),
                  "--key", "单号", "--fields", "新交期", "--sum", "金额", "--baseline", BASE)
    expect("不该改的单被改了应报", rc, 2, out)
    rc, out = run("readback_check.py", P, w(d, "r5.csv", "单号,新交期,金额\nA,2027-01-12,100\nB,2027-01-13,50\n"),
                  "--key", "单号", "--fields", "新交期", "--sum", "金额", "--baseline", BASE)
    expect("不该动的单消失了应报", rc, 2, out)

    # run_ledger
    L = os.path.join(d, "led", "ledger.csv")
    for i in range(2):
        expect("台账写入", run("run_ledger.py", "--ledger", L, "--skill", "测", "--user", "甲", "--batch", f"b{i}")[0], 0)
    with open(L, "rb") as f:
        raw = f.read()
    if raw.count(b"\xef\xbb\xbf") != 1:
        fails.append(f"台账里 BOM 出现 {raw.count(chr(0xfeff).encode())} 次，应只在开头 1 次")
    expect("台账回读结果只收固定值", run("run_ledger.py", "--ledger", L, "--skill", "测", "--user", "甲",
                                   "--batch", "b9", "--readback", "差不多")[0], 3)
    # 验收计数：原作者和测试数据不计
    L2 = os.path.join(d, "led", "l2.csv")
    for u, real in (("原作者", True), ("FDE", False), ("乙", True), ("丙", True)):
        for i in range(3):
            run("run_ledger.py", "--ledger", L2, "--skill", "测 ", "--user", u, "--batch", f"b{i}", *(["--real"] if real else []))
    rc, out = run("run_ledger.py", "--ledger", L2, "--summary", "--author", "原作者")
    if "非原作者：2 人" not in out or out.count("测：") != 1:
        fails.append(f"验收计数应只数乙、丙 2 人且 Skill 名去空格：{out.strip()[:200]}")
    # 审批绑定
    F = w(d, "plan_bind.csv", "单号,新交期\nA,2027-01-01\n")
    run("run_ledger.py", "--ledger", L2, "--skill", "测", "--user", "乙", "--run-id", "R1", "--stage", "批准", "--file", F)
    expect("批准的文件没改应放行", run("run_ledger.py", "--ledger", L2, "--run-id", "R1", "--check-file", F)[0], 0)
    w(d, "plan_bind.csv", "单号,新交期\nA,2027-09-09\n")
    expect("批准后被改过应拦下", run("run_ledger.py", "--ledger", L2, "--run-id", "R1", "--check-file", F)[0], 2)
    expect("没批准过应拦下", run("run_ledger.py", "--ledger", L2, "--run-id", "R2", "--check-file", F)[0], 2)

    # —— 架构审查复现的问题 ——
    T = w(d, "t_plan.csv", "单号,新交期,金额\nA,2027-01-12,100\n")
    T_R = w(d, "t_rb.csv", "单号,预计交期,金额\nA,2099-09-09,100\n")
    expect("T1 列名写错不能报一致", run("readback_check.py", T, T_R, "--key", "单号", "--fields", "交期", "--sum", "金额额")[0], 3)
    T8 = w(d, "t8.csv", "单号,新交期,金额\nA,1999-01-01,100\n")
    expect("T8 不给 --fields 不能报一致", run("readback_check.py", T, T8, "--key", "单号")[0], 3)
    expect("--keys-only 显式只核主键", run("readback_check.py", T, T8, "--key", "单号", "--keys-only")[0], 0)
    expect("T2 前导零被吃掉要报", run("readback_check.py", w(d, "t2p.csv", "SKU,色码,数量\n0123,007,5\n"),
                                     w(d, "t2r.csv", "SKU,色码,数量\n123,7,5\n"), "--key", "SKU", "--fields", "色码")[0], 2)
    TB = w(d, "t6b.csv", "单号,新交期,数量\nA,2027-01-01,5\n")
    expect("T6 计划内行别的列被改要报", run("readback_check.py", w(d, "t6p.csv", "单号,新交期\nA,2027-01-12\n"),
                                          w(d, "t6r.csv", "单号,新交期,数量\nA,2027-01-12,0\n"), "--key", "单号",
                                          "--fields", "新交期", "--baseline", TB)[0], 2)
    expect("T7 计划为空不能报一致", run("readback_check.py", w(d, "t7p.csv", ""), w(d, "t7r.csv", ""), "--key", "单号", "--fields", "x")[0], 1)
    expect("T3 日期带 00:00:00 应判一致", run("readback_check.py", T, w(d, "t3.csv", "单号,新交期,金额\nA,2027-01-12 00:00:00,100\n"),
                                            "--key", "单号", "--fields", "新交期", "--sum", "金额")[0], 0)
    rc, out = run("readback_check.py", w(d, "t4p.csv", "单号,x\n3012345678901234567,1\n"),
                  w(d, "t4r.csv", "单号,x\n3.01235E+18,1\n"), "--key", "单号", "--fields", "x")
    if rc != 2 or "科学计数" not in out:
        fails.append(f"T4 科学计数主键应专门提示：{out.strip()[:150]}")
    expect("T5 =\"…\" 外壳应剥掉", run("readback_check.py", w(d, "t5p.csv", "单号,x\n3012345678901234567,1\n"),
                                       w(d, "t5r.csv", '单号,x\n="3012345678901234567",1\n'), "--key", "单号", "--fields", "x")[0], 0)
    expect("T11 全角主键应归一", run("readback_check.py", w(d, "t11p.csv", "单号,x\nＡ１,1\n"),
                                    w(d, "t11r.csv", "单号,x\nA1,1\n"), "--key", "单号", "--fields", "x")[0], 0)
    rc, out = run("readback_check.py", w(d, "t9p.csv", "单号,新交期\nA,2027-01-12\n"),
                  w(d, "t9r.csv", "单号,新交期\nA,2027-01-12\nB,2027-01-01\n"), "--key", "单号", "--fields", "新交期",
                  "--baseline", w(d, "t9b.csv", "单号,新交期,数量\nA,2027-01-01,1\nB,2027-01-01,2\n"))
    if "回读缺列：数量" not in out:
        fails.append(f"T9 回读少列应报「回读缺列」：{out.strip()[:150]}")
    expect("C9 占位空值要拦", run("check_input.py", w(d, "c9.csv", "单号,金额\nA,-\nB,null\nC,#N/A\n"), "--required", "单号,金额")[0], 2)
    rc, out = run("check_input.py", w(d, "c3.csv", "单号,金额,金额\nA,,5\n"), "--required", "单号,金额")
    expect("C3 重复表头要报", rc, 1, out)
    expect("C5 主键重复要拦", run("check_input.py", w(d, "c5.csv", "单号,金额\nA,1\nA,1\n"), "--required", "单号", "--key", "单号")[0], 2)
    expect("C7 制表符分隔应能读", run("check_input.py", w(d, "c7.txt", "单号\t金额\nA\t1\n"), "--required", "单号,金额")[0], 0)
    expect("C11 UTF-16 应能读", run("check_input.py", w(d, "c11.txt", "单号\t金额\nA\t1\n", enc="utf-16"), "--required", "单号,金额")[0], 0)
    rc, out = run("check_input.py", w(d, "c2.xls", "x"), "--required", "单号")
    if rc != 1 or "另存" not in out:
        fails.append(f"C2 老式 xls 应提示另存：{out.strip()[:150]}")
    rc, out = run("check_input.py", w(d, "c8.csv", "订单导出报表\n单号,金额\nA,1\n"), "--required", "单号,金额")
    if rc != 2 or "标题" not in out:
        fails.append(f"C8 第一行是标题应提示：{out.strip()[:150]}")
    rc, out = run("check_input.py", w(d, "c4.csv", "单号,日期\nA,2026-12-20\nB,2026-12-21\nC,2026-12-22\n"), "--required", "单号",
                  "--date-col", "日期", "--start", "2026-12-21", "--end", "2026-12-22")
    if rc != 0 or "范围外" not in out:
        fails.append(f"C4 范围外日期应提示（不拦）：{out.strip()[:150]}")
    H = os.path.join(d, "head.txt")
    run("check_input.py", w(d, "h1.csv", "单号,金额\nA,1\n"), "--required", "单号", "--expect-header", H)
    rc, out = run("check_input.py", w(d, "h2.csv", "单号,实付金额\nA,1\n"), "--required", "单号", "--expect-header", H)
    if "表头和上次不一样" not in out:
        fails.append(f"导出改版应提示：{out.strip()[:150]}")
    # xlsx（纯标准库生成一个最小 xlsx）
    import zipfile
    X = os.path.join(d, "x.xlsx")
    with zipfile.ZipFile(X, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("xl/workbook.xml", '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                   '<sheet name="订单" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr("xl/sharedStrings.xml", '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   '<si><t>单号</t></si><si><t>金额</t></si><si><t>0123</t></si></sst>')
        z.writestr("xl/worksheets/sheet1.xml", '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
                   '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
                   '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>100</v></c></row></sheetData></worksheet>')
    expect("xlsx 不装 openpyxl 也能读", run("check_input.py", X, "--required", "单号,金额")[0], 0)
    expect("xlsx 回读且保留前导零", run("readback_check.py", w(d, "xp.csv", "单号,金额\n0123,100\n"), X,
                                     "--key", "单号", "--fields", "金额", "--sum", "金额")[0], 0)

if fails:
    print(f"{len(fails)} 条没过：")
    for x in fails:
        print(" - " + x)
    sys.exit(1)
print("OK：全部边界测试通过。")
