"""Adapters yield (local coordinate, text, forced kind) and a local writer."""
import csv
import io
import json
import re
import zipfile
from difflib import SequenceMatcher

from .detect import COLUMNS


def require(ok):
    if not ok:
        raise ValueError("Unsupported document or edit")


def spreadsheet_safe(value):
    return not value.startswith(("\t", "\r", "\n")) and not value.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠"))


def table(rows):
    require(rows and rows[0] and all(len(r) == len(rows[0]) for r in rows))
    columns = [COLUMNS.get(h.strip().lower().replace("_", " "), "") for h in rows[0]]
    return [(f"R{i+1}C{j+1}", value, columns[j] if i else "")
            for i, row in enumerate(rows) for j, value in enumerate(row)]


def customers(data):
    keys = ["name", "email", "phone", "units", "revenue"]

    def unique(pairs):
        require(len(pairs) == len(dict(pairs)))
        return dict(pairs)

    rows = json.loads(data, object_pairs_hook=unique)
    require(type(rows) is list and rows)
    fields = []
    for i, row in enumerate(rows):
        require(type(row) is dict and set(row) == set(keys))
        for key in keys:
            value = row[key]
            if key in COLUMNS:
                require(type(value) is str)
            else:
                require(type(value) is int and 0 <= value < 2**64)
            fields.append((f"R{i+1}:{key}", str(value), COLUMNS.get(key, "")))

    def write(values):
        for (label, old, _), value in zip(fields, values, strict=True):
            if value != old:
                require(label.endswith(":units") and re.fullmatch(r"[0-9]{1,20}", value))
                require(int(value) < 2**64)
                rows[int(label[1:].split(":")[0])-1]["units"] = int(value)
        return json.dumps(rows, ensure_ascii=False, indent=2).encode()
    return fields, write


def document(ext, data):
    require(0 < len(data) <= 8_000_000)
    if ext == ".json":
        return customers(data)
    if ext == ".txt":
        return [("text", data.decode(), "")], lambda values: values[0].encode()
    if ext == ".csv":
        rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True))
        fields = table(rows)

        def write(values):
            out = io.StringIO(newline="")
            writer = csv.writer(out, quoting=csv.QUOTE_ALL)
            width = len(rows[0])
            for offset in range(0, len(values), width):
                writer.writerow([v if spreadsheet_safe(v) else "'" + v
                                 for v in values[offset:offset + width]])
            return out.getvalue().encode()
        return fields, write
    if ext in (".docx", ".xlsx"):
        return office(ext, data)
    if ext == ".pdf":
        return pdf(data)
    raise ValueError("Unsupported format")


def update_runs(nodes, value):
    old = "".join(n.text or "" for n in nodes)
    if old == value:
        return
    require(max(len(old), len(value)) <= 16000 and "\n" not in value)
    # Equal spans stay in their original runs. New text inherits adjacent styling.
    owners = [i for i, n in enumerate(nodes) for _ in (n.text or "")]
    pieces = [""] * len(nodes)
    for op, a, b, c, d in SequenceMatcher(None, old, value).get_opcodes():
        if op == "equal":
            for i in range(a, b):
                pieces[owners[i]] += old[i]
        elif op != "delete":
            pieces[owners[min(a, len(owners)-1)]] += value[c:d]
    for node, part in zip(nodes, pieces):
        node.text = part
        node.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")


def office(ext, data):
    from lxml import etree as xml
    source = zipfile.ZipFile(io.BytesIO(data))
    names = source.namelist()
    require(len(names) == len(set(names)) < 2000)
    require(sum(info.file_size for info in source.infolist()) <= 32000000)
    require(not any(n.lower().endswith("vbaproject.bin") for n in names))

    def read(name):
        root = xml.fromstring(source.read(name), xml.XMLParser(resolve_entities=False, no_network=True))
        require(not root.getroottree().docinfo.doctype)
        return root

    fields, targets, roots = [], [], {}
    if ext == ".docx":
        path = "word/document.xml"
        roots[path] = root = read(path)
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        for idx, p in enumerate(root.iter(ns + "p")):
            nodes = [n for n in p.iter(ns + "t") if next(n.iterancestors(ns + "p")) == p]
            text = "".join(n.text or "" for n in nodes)
            if text:
                fields.append((f"P{idx+1}", text, ""))
                targets.append(nodes)
    else:
        ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
        shared = []
        if "xl/sharedStrings.xml" in names:
            shared = ["".join(n.itertext()) for n in read("xl/sharedStrings.xml").iter(ns+"si")]
        for path in sorted(names):
            if not re.fullmatch(r"xl/worksheets/sheet\d+\.xml", path):
                continue
            roots[path] = root = read(path)
            headers = {}
            for cell in root.iter(ns+"c"):
                if cell.find(ns+"f") is not None:
                    continue
                ref = cell.get("r")
                col, row = re.fullmatch(r"([A-Z]+)(\d+)", ref).groups()
                kind = cell.get("t", "n")
                val = cell.findtext(ns+"v")
                if kind == "inlineStr":
                    val = "".join(n.text or "" for n in cell.iter(ns+"t"))
                elif kind == "s":
                    val = shared[int(val)]
                elif kind != "n":
                    continue
                if not val:
                    continue
                if row == "1":
                    headers[col] = COLUMNS.get(val.strip().lower().replace("_", " "), "")
                fields.append((f"S{len(roots)}:{ref}", val, headers.get(col, "") if row != "1" else ""))
                targets.append(cell)
    require(fields)

    def write(values):
        for (_, old, _), target, value in zip(fields, targets, values, strict=True):
            if old == value:
                continue
            if ext == ".docx":
                update_runs(target, value)
            elif target.get("t", "n") == "n":
                require(re.fullmatch(r"-?\d{1,15}(?:\.\d{1,12})?", value))
                target.find(ns+"v").text = value
            else:
                require(spreadsheet_safe(value) and len(value) <= 32767)
                for child in list(target):
                    target.remove(child)
                target.set("t", "inlineStr")
                node = xml.SubElement(xml.SubElement(target, ns+"is"), ns+"t")
                node.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                node.text = value
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as result:
            for name in names:
                result.writestr(name, xml.tostring(roots[name]) if name in roots else source.read(name))
        return out.getvalue()
    return fields, write


def pdf(data):
    import pymupdf as fitz
    doc = fitz.open(stream=data, filetype="pdf")
    require(not doc.needs_pass and len(doc) <= 150)
    fields, targets = [], []
    for page in doc:
        for block in page.get_text("dict", flags=0)["blocks"]:
            for line in block.get("lines", []):
                text = "".join(span["text"] for span in line["spans"])
                if text:
                    fields.append((f"P{page.number+1}L{len(fields)+1}", text, ""))
                    targets.append((page.number, line))
    require(fields)

    def write(values):
        edits = {}
        for (_, old, _), (num, line), value in zip(fields, targets, values, strict=True):
            if value == old:
                continue
            require(len(line["spans"]) == 1 and tuple(line["dir"]) == (1, 0))
            require(value.isascii() and value.isprintable())
            span = line["spans"][0]
            rect = fitz.Rect(span["bbox"])
            size = min(span["size"], rect.width / max(0.01, fitz.get_text_length(value, fontsize=1)))
            require(size >= 6)
            edits.setdefault(num, []).append((rect, span["origin"], value, size))
        for num, items in edits.items():
            page = doc[num]
            for rect, *_ in items:
                page.add_redact_annot(rect, fill=False)
            page.apply_redactions(images=0, graphics=0)
            for _, origin, value, size in items:
                page.insert_text(origin, value, fontsize=size)
        return doc.tobytes(garbage=4, deflate=True)
    return fields, write
