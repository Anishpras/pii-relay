import asyncio
import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf
from cryptography.fernet import InvalidToken
from docx import Document
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from openpyxl import Workbook, load_workbook

from pii_relay import Session, generate_key
from pii_relay.detect import split


class RelayTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "demo.txt"
        self.source.write_text("Alex Reed, alex@example.invalid, 5000 units.\nAlex Reed")
        self.key = self.root / "demo.key"
        self.vault = self.root / "demo.vault"
        self.proposal = self.root / "edits.vault"
        generate_key(self.key)

    def prepared(self, write=True):
        s = Session(self.source, realistic=True)
        s.approve([0] if write else [])
        s.save(self.vault, self.key)
        return s

    def test_detector_fixture(self):
        cases = [
            ("name", "Alex Reed"), ("name", "Mira Patel"), ("name", "Jo O’Neil"),
            ("name", "Madonna"), ("name", "李明"), ("name", "alex reed"),
            ("email", "jo@example.invalid"), ("email", "a+news@demo.invalid"),
            ("email", "a.b@local.invalid"), ("phone", "+91 98765 43210"),
            ("phone", "(212) 555-0100"), ("phone", "+1-415-555-0134"),
            ("id", "123-45-6789"), ("id", "ABCDE1234Z"), ("id", "ID: ZX-139"),
        ]
        missed = [(k, v) for k, v in cases if split(v) != [dict(kind=k, value=v)]]
        self.assertEqual(missed, cases[3:6])
        for k, v in missed:
            self.assertEqual(split(v, terms=[v])[0]["kind"], "private")
        self.assertEqual(split("5000 units, 50,000 revenue")[0]["kind"], "literal")

    def test_text_and_review(self):
        s = Session(self.source, realistic=True)
        with self.assertRaises(ValueError):
            s.read()
        s.approve([0])
        view = s.read()
        text = view["blocks"][0]["text"]
        self.assertNotIn("Alex Reed", text)
        self.assertNotIn("Reed", text)
        self.assertNotIn("alex@", text)
        self.assertTrue(text.startswith(text.splitlines()[1]))
        out = self.root / "new.txt"
        s.export(view["task"], [dict(index=0, text=text.replace("5000", "5500"))], out)
        self.assertEqual(out.read_text(), self.source.read_text().replace("5000", "5500"))
        with self.assertRaises(FileExistsError):
            s.export(view["task"], [dict(index=0, text=text)], out)

    def test_vault_tamper_expiry_and_scope(self):
        s = self.prepared()
        self.assertNotIn(b"Alex Reed", self.vault.read_bytes())
        self.assertEqual(self.vault.stat().st_mode & 0o777, 0o600)
        self.assertEqual(Session.load(self.vault, self.key).read(), s.read())
        with patch("pii_relay.time.time", return_value=s._state["expires"] + 1):
            with self.assertRaises(ValueError):
                Session.load(self.vault, self.key)
            with self.assertRaises(ValueError):
                s.read()
        self.vault.write_bytes(b"x" + self.vault.read_bytes()[1:])
        with self.assertRaises(InvalidToken):
            Session.load(self.vault, self.key)
        view = s.read()
        good = dict(index=0, text=view["blocks"][0]["text"])
        for task, edits in [("another", [good]), (view["task"], [good, good]),
                            (view["task"], [dict(index=0, text="lost")]),
                            (view["task"], [dict(index=1, text="other")])]:
            with self.assertRaises(ValueError):
                s.propose(task, edits, self.proposal, self.key)
            self.assertFalse(self.proposal.exists())

    def replace(self, source, value="5500"):
        s = Session(source)
        item = next(x for x in s.preview() if "5000" in x["text"])
        s.approve([item["index"]])
        out = self.root / ("out" + source.suffix)
        s.export(s.read()["task"], [dict(index=item["index"], text=item["text"].replace("5000", value))], out)
        return out

    def test_sanitized_error_and_reserved_delimiters(self):
        self.source.write_text("Alex Reed ⟦name#1⟧")
        with self.assertRaises(ValueError) as caught:
            Session(self.source)
        self.assertEqual(str(caught.exception), "Document operation rejected")
        self.assertIsNone(caught.exception.__context__)

    def test_json(self):
        p = Path("examples/customers.json")
        s = Session(p)
        self.assertNotIn("Alex", str(s.preview()))
        for i in (0, 1, 2, 4):
            with self.assertRaises(ValueError):
                s.approve([i])
        rows = json.loads(p.read_bytes())
        rows[0]["units"] = 5500
        self.assertEqual(json.loads(self.replace(p).read_bytes()), rows)

    def test_csv(self):
        p = self.root / "demo.csv"
        p.write_text('name,units,note\n"Kim, Jo",5000,=SUM(1)\n')
        self.assertNotIn("Kim", str(Session(p).preview()))
        out = self.replace(p)
        self.assertEqual(list(csv.reader(io.StringIO(out.read_text())))[1], ["Kim, Jo", "5500", "'=SUM(1)"])

    def test_word(self):
        p = self.root / "demo.docx"
        doc = Document()
        para = doc.add_paragraph()
        para.add_run("Alex ").bold = True
        para.add_run("Reed: 5000").italic = True
        doc.save(p)
        self.assertNotIn("Alex", str(Session(p).preview()))
        result = Document(self.replace(p)).paragraphs[0]
        self.assertEqual(result.text, "Alex Reed: 5500")
        self.assertTrue(result.runs[0].bold and result.runs[1].italic)

    def test_excel(self):
        p = self.root / "demo.xlsx"
        wb = Workbook()
        wb.active.append(["name", "units", "total"])
        wb.active.append(["Jo", 5000, "=B2*10"])
        wb.active["B2"].number_format = "#,##0"
        wb.save(p)
        view = str(Session(p).preview())
        self.assertNotIn("Jo", view)
        self.assertNotIn("B2*10", view)
        with self.assertRaises(ValueError):
            self.replace(p, "=A1")
        sheet = load_workbook(self.replace(p)).active
        self.assertEqual(sheet["B2"].value, 5500)
        self.assertEqual(sheet["B2"].number_format, "#,##0")
        self.assertEqual(sheet["C2"].value, "=B2*10")

    def test_pdf(self):
        p = self.root / "demo.pdf"
        with pymupdf.open() as doc:
            page = doc.new_page()
            page.insert_text((72, 80), "Alex Reed: 5000")
            page.insert_text((72, 160), "Other text")
            doc.save(p)
        self.assertNotIn("Alex", str(Session(p).preview()))
        with pymupdf.open(self.replace(p)) as result:
            text = result[0].get_text()
            self.assertIn("Alex Reed: 5500", text)
            self.assertIn("Other text", text)
            self.assertNotIn("5000", text)

    def test_mcp_read_only(self):
        self.prepared(False)
        asyncio.run(self.client(False))

    def test_mcp_propose(self):
        s = self.prepared()
        asyncio.run(self.client(True))
        out = self.root / "restored.txt"
        s.export(**s.review(self.proposal, self.key), output=out)
        self.assertIn("Alex Reed, alex@example.invalid, 5500", out.read_text())

    async def client(self, writable):
        params = StdioServerParameters(command=sys.executable, args=[
            "-m", "pii_relay", "serve", str(self.key), str(self.vault), str(self.proposal)])
        async with stdio_client(params) as (rx, tx), ClientSession(rx, tx) as client:
            await client.initialize()
            names = [t.name for t in (await client.list_tools()).tools]
            self.assertEqual(names, ["read_protected", "propose_edits"] if writable else ["read_protected"])
            result = await client.call_tool("read_protected", {})
            self.assertNotIn("Alex Reed", str(result))
            if writable:
                view = result.structuredContent
                args = dict(task=view["task"], edits=[dict(index=0, text="bad")])
                rejected = await client.call_tool("propose_edits", args)
                self.assertIn("error", rejected.structuredContent)
                args["edits"][0]["text"] = view["blocks"][0]["text"].replace("5000", "5500")
                accepted = await client.call_tool("propose_edits", args)
                self.assertIn("status", accepted.structuredContent)
