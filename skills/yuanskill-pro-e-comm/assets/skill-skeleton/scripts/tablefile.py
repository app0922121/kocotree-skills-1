#!/usr/bin/env python3
"""读表格（给 check_input.py / readback_check.py 共用，只用 Python 标准库）。

支持：
  - CSV / TXT：UTF-8（含 BOM）、GBK/GB18030、UTF-16（Excel「Unicode 文本」）；逗号或制表符分隔自动识别；
  - .xlsx / .xlsm：直接读第一个工作表，不需要 openpyxl；
  - .xls（老格式）：读不了，明确提示另存为 xlsx 或 csv。
表头前后空格、BOM 去掉；整行全空的行丢掉。读不了时抛 TableError，消息是给人看的中文。
"""
import csv
import io
import re
import zipfile
import xml.etree.ElementTree as ET


class TableError(Exception):
    pass


NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def clean_head(h):
    return str(h if h is not None else "").replace("\ufeff", "").strip()


def _col_index(ref):
    letters = re.match(r"[A-Z]+", ref).group(0)
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n - 1


def _read_xlsx(path):
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise TableError(f"{path} 不是有效的 xlsx（可能是改了后缀的 xls 或 csv），请在 Excel 里另存为 xlsx 或 csv")
    with z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
                shared.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))
        sheet = "xl/worksheets/sheet1.xml"
        try:
            wb = ET.fromstring(z.read("xl/workbook.xml"))
            first = wb.find("m:sheets/m:sheet", NS)
            rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
            for r in rels:
                if r.get("Id") == first.get(REL):
                    t = r.get("Target").lstrip("/")
                    sheet = t if t.startswith("xl/") else "xl/" + t
        except (KeyError, AttributeError, ET.ParseError):
            pass
        rows = []
        for row in ET.fromstring(z.read(sheet)).iter("{%s}row" % NS["m"]):
            vals = {}
            for c in row.findall("m:c", NS):
                t, v = c.get("t"), c.find("m:v", NS)
                if t == "s" and v is not None:
                    val = shared[int(v.text)]
                elif t == "inlineStr":
                    val = "".join(x.text or "" for x in c.iter("{%s}t" % NS["m"]))
                else:
                    val = v.text if v is not None else ""
                vals[_col_index(c.get("r"))] = val
            rows.append([vals.get(i, "") for i in range(max(vals) + 1)] if vals else [])
        return rows


def _read_text(path):
    raw = open(path, "rb").read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        encs = ("utf-16",)
    else:
        encs = ("utf-8-sig", "gb18030")
    for enc in encs:
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise TableError(f"读不了 {path}：编码不是 UTF-8、GBK 也不是 UTF-16")
    first = text.split("\n", 1)[0]
    delim = "\t" if first.count("\t") > first.count(",") else ","
    return list(csv.reader(io.StringIO(text), delimiter=delim))


def read_table(path):
    """返回 (表头列表, 行字典列表)。表头重复时抛 TableError。"""
    low = path.lower()
    if low.endswith(".xls"):
        raise TableError(f"{path} 是老式 .xls，读不了：请在 Excel 里另存为 .xlsx 或 .csv 再给我")
    try:
        rows = _read_xlsx(path) if low.endswith((".xlsx", ".xlsm")) else _read_text(path)
    except OSError as e:
        raise TableError(f"文件打不开：{e}")
    if not rows:
        return [], []
    head = [clean_head(h) for h in rows[0]]
    seen, dup = set(), []
    for h in head:
        if h and h in seen:
            dup.append(h)
        seen.add(h)
    if dup:
        raise TableError(f"表头里有重复的列名：{', '.join(sorted(set(dup)))}，请先改成不同的名字")
    data = []
    for r in rows[1:]:
        if not any(str(v).strip() for v in r):
            continue
        data.append({h: (r[i] if i < len(r) else "") for i, h in enumerate(head) if h})
    return [h for h in head if h], data
