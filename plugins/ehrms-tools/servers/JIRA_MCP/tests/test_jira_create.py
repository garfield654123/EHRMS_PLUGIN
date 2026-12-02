"""Network-free tests for product detection, create-field metadata, create_issue and attachments."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for key, value in {"JIRA_BASE_URL": "https://example.invalid", "JIRA_EMAIL": "test", "JIRA_API_TOKEN": "test"}.items():
    os.environ[key] = value

import httpx
from jira_mcp.client import JiraClient

RealAsyncClient = httpx.AsyncClient

CUSTOMER = "customfield_12722"
SEVERITY = "customfield_11949"
NOTE = "customfield_90001"


def default_fields():
    return [
        {"fieldId": "summary", "name": "Summary", "required": True, "schema": {"type": "string", "system": "summary"}},
        {"fieldId": "project", "name": "Project", "required": True, "schema": {"type": "project"}},
        {"fieldId": "issuetype", "name": "Issue Type", "required": True, "schema": {"type": "issuetype"}},
        {"fieldId": "reporter", "name": "Reporter", "required": True, "schema": {"type": "user"}},
        {"fieldId": "description", "name": "Description", "required": False,
         "schema": {"type": "string", "system": "description"}},
        {"fieldId": "labels", "name": "Labels", "required": False, "schema": {"type": "array", "items": "string"}},
        {"fieldId": "priority", "name": "Priority", "required": False, "hasDefaultValue": True,
         "schema": {"type": "priority"},
         "allowedValues": [{"id": "3", "name": "Medium"}, {"id": "2", "name": "Major"}]},
        {"fieldId": "components", "name": "Components", "required": False,
         "schema": {"type": "array", "items": "component"},
         "allowedValues": [{"id": "10", "name": "FAE"}, {"id": "11", "name": "TECH"}]},
        {"fieldId": CUSTOMER, "name": "客戶名稱", "required": True,
         "schema": {"type": "option", "custom": "x:select"},
         "allowedValues": [{"id": "501", "value": "11111111 甲公司"},
                           {"id": "502", "value": "22222222 甲乙公司"},
                           {"id": "503", "value": "33333333 丙公司"}]},
        {"fieldId": SEVERITY, "name": "嚴重度", "required": False,
         "schema": {"type": "option", "custom": "x:select"},
         "allowedValues": [{"id": "601", "value": "Fatal"}, {"id": "602", "value": "Minor"}]},
        {"fieldId": NOTE, "name": "補充說明", "required": False,
         "schema": {"type": "string", "custom": "com.atlassian.jira.plugin.system.customfieldtypes:textarea"}},
    ]


class FakeJira:
    """極簡假 Jira：提供開單欄位定義，記錄所有請求。"""

    def __init__(self, fields=None, page_size=100):
        self.fields = fields if fields is not None else default_fields()
        self.page_size = page_size
        self.requests = []
        self.uploads = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.split("/rest/api/3/", 1)[-1]
        params = dict(request.url.params)
        if request.method == "POST" and path.endswith("/attachments"):
            self.requests.append((request.method, path, params, None))
            self.uploads.append((request.headers.get("x-atlassian-token"), request.content))
            name = request.content.split(b'filename="', 1)[1].split(b'"', 1)[0].decode("utf-8")
            return httpx.Response(200, json=[{"id": str(len(self.uploads)), "filename": name, "size": 3}])
        body = json.loads(request.content) if request.content else None
        self.requests.append((request.method, path, params, body))
        if request.method == "GET" and path.endswith("/issuetypes"):
            return httpx.Response(200, json={"issueTypes": [
                {"id": "100", "name": "Crisis - Level C", "subtask": False},
                {"id": "101", "name": "Story", "subtask": False},
                {"id": "102", "name": "Sub-task", "subtask": True},
            ]})
        if request.method == "GET" and "/issuetypes/100" in path:
            start = int(params.get("startAt", 0))
            return httpx.Response(200, json={
                "fields": self.fields[start:start + self.page_size], "total": len(self.fields)})
        if request.method == "POST" and path == "issue":
            return httpx.Response(201, json={"id": "1", "key": f"{body['fields']['project']['key']}-99"})
        return httpx.Response(404, json={})

    def writes(self):
        return [r for r in self.requests if r[0] != "GET"]


class CreateTests(unittest.IsolatedAsyncioTestCase):
    async def run_with(self, fake, coro_factory):
        def new_session(*args, **kwargs):
            return RealAsyncClient(transport=httpx.MockTransport(lambda r: fake.handler(r)))
        with patch("jira_mcp.client.httpx.AsyncClient", side_effect=new_session):
            return await coro_factory(JiraClient())

    # ── 產品判斷 ──
    def test_product_of(self):
        self.assertEqual(JiraClient.product_of("EHRMSONE-35169"), "EHRMS1")
        self.assertEqual(JiraClient.product_of("ehrms-31372"), "MAX")
        self.assertEqual(JiraClient.product_of("EHRMS"), "MAX")
        self.assertIsNone(JiraClient.product_of("OTHER-1"))
        self.assertIsNone(JiraClient.product_of(None))

    # ── 開單欄位定義 ──
    async def test_get_create_fields_lists_issue_types_without_subtasks(self):
        fake = FakeJira()
        r = await self.run_with(fake, lambda c: c.get_create_fields("EHRMS"))
        self.assertEqual(r["issue_types"], ["Crisis - Level C", "Story"])
        self.assertEqual(r["product"], "MAX")
        self.assertEqual(fake.writes(), [])

    async def test_get_create_fields_required_and_query(self):
        fake = FakeJira(page_size=4)   # 強迫分頁
        r = await self.run_with(fake, lambda c: c.get_create_fields("ehrmsone", "crisis - level c"))
        self.assertEqual(r["issue_type"], "Crisis - Level C")
        self.assertEqual([f["id"] for f in r["required_fields"]],
                         ["summary", "project", "issuetype", "reporter", CUSTOMER])
        self.assertEqual(r["optional_field_count"], 6)
        self.assertNotIn("matched_fields", r)

        r = await self.run_with(fake, lambda c: c.get_create_fields(
            "EHRMSONE", "Crisis - Level C", query="客戶", option_query="甲"))
        self.assertEqual(r["matched_fields"][0]["options"], ["11111111 甲公司", "22222222 甲乙公司"])
        self.assertEqual(fake.writes(), [])

    async def test_unknown_issue_type_lists_available(self):
        with self.assertRaises(ValueError) as ctx:
            await self.run_with(FakeJira(), lambda c: c.get_create_fields("EHRMS", "Bug"))
        self.assertIn("Crisis - Level C", str(ctx.exception))

    # ── 開單 ──
    async def test_create_issue_body(self):
        fake = FakeJira()
        r = await self.run_with(fake, lambda c: c.create_issue(
            "EHRMSONE", "Crisis - Level C", "  【甲】  無法登入 ", description="第一行\n第二行",
            labels=["待確認", "待確認"],
            fields={CUSTOMER: "33333333", "嚴重度": "Fatal", "priority": "Major",
                    "components": ["FAE"], NOTE: "補充", "labels_dummy": None}))
        self.assertEqual(r["key"], "EHRMSONE-99")
        self.assertEqual(r["product"], "EHRMS1")
        self.assertEqual(r["url"], "https://example.invalid/browse/EHRMSONE-99")
        method, path, _, body = fake.writes()[0]
        self.assertEqual((method, path), ("POST", "issue"))
        f = body["fields"]
        self.assertEqual(f["project"], {"key": "EHRMSONE"})
        self.assertEqual(f["issuetype"], {"name": "Crisis - Level C"})
        self.assertEqual(f["summary"], "【甲】 無法登入")
        self.assertEqual(f["description"]["type"], "doc")
        self.assertEqual(f["labels"], ["待確認"])
        self.assertEqual(f[CUSTOMER], {"id": "503"})
        self.assertEqual(f[SEVERITY], {"id": "601"})
        self.assertEqual(f["priority"], {"id": "2"})
        self.assertEqual(f["components"], [{"id": "10"}])
        self.assertEqual(f[NOTE]["type"], "doc")
        self.assertNotIn("reporter", f)

    async def test_create_issue_rejects_without_writing(self):
        cases = {
            "專案不在白名單": dict(project="OTHER", issue_type="Crisis - Level C", summary="x"),
            "專案空白": dict(project="", issue_type="Crisis - Level C", summary="x"),
            "標題空白": dict(project="EHRMS", issue_type="Crisis - Level C", summary="   "),
            "單別空白": dict(project="EHRMS", issue_type="", summary="x"),
            "單別不存在": dict(project="EHRMS", issue_type="Bug", summary="x", fields={CUSTOMER: "丙"}),
            "缺必填": dict(project="EHRMS", issue_type="Crisis - Level C", summary="x"),
            "欄位不存在": dict(project="EHRMS", issue_type="Crisis - Level C", summary="x",
                          fields={CUSTOMER: "丙", "不存在的欄位": "1"}),
            "選項不存在": dict(project="EHRMS", issue_type="Crisis - Level C", summary="x",
                          fields={CUSTOMER: "丁公司"}),
            "選項對到多個": dict(project="EHRMS", issue_type="Crisis - Level C", summary="x",
                           fields={CUSTOMER: "甲"}),
            "標籤含空白": dict(project="EHRMS", issue_type="Crisis - Level C", summary="x",
                          labels=["待 確認"], fields={CUSTOMER: "丙"}),
            "內建欄位放進 fields": dict(project="EHRMS", issue_type="Crisis - Level C", summary="x",
                                 fields={CUSTOMER: "丙", "summary": "y"}),
        }
        for label, kwargs in cases.items():
            with self.subTest(label):
                fake = FakeJira()
                with self.assertRaises(ValueError) as ctx:
                    await self.run_with(fake, lambda c: c.create_issue(**kwargs))
                self.assertEqual(fake.writes(), [], label)
                if label in ("專案不在白名單", "專案空白", "標題空白", "單別空白", "缺必填",
                             "欄位不存在", "選項不存在", "選項對到多個", "內建欄位放進 fields"):
                    self.assertIn("未建立任何單", str(ctx.exception))

    async def test_exact_option_wins_over_partial(self):
        fake = FakeJira()
        await self.run_with(fake, lambda c: c.create_issue(
            "EHRMS", "Crisis - Level C", "x", fields={CUSTOMER: "11111111 甲公司"}))
        self.assertEqual(fake.writes()[0][3]["fields"][CUSTOMER], {"id": "501"})

    async def test_labels_rejected_when_screen_has_no_labels_field(self):
        fake = FakeJira(fields=[f for f in default_fields() if f["fieldId"] != "labels"])
        with self.assertRaises(ValueError):
            await self.run_with(fake, lambda c: c.create_issue(
                "EHRMS", "Crisis - Level C", "x", labels=["待確認"], fields={CUSTOMER: "丙"}))
        self.assertEqual(fake.writes(), [])

    # ── 附件 ──
    async def test_add_attachments_uploads_each_file(self):
        fake = FakeJira()
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d, "名單.xlsx"), Path(d, "畫面.png")
            a.write_bytes(b"abc")
            b.write_bytes(b"png")
            r = await self.run_with(fake, lambda c: c.add_attachments("EHRMS-1", [str(a), str(b)]))
        self.assertEqual([u["filename"] for u in r["uploaded"]], ["名單.xlsx", "畫面.png"])
        self.assertEqual(r["product"], "MAX")
        self.assertEqual([w[1] for w in fake.writes()], ["issue/EHRMS-1/attachments"] * 2)
        self.assertEqual([u[0] for u in fake.uploads], ["no-check", "no-check"])
        self.assertIn(b"abc", fake.uploads[0][1])

    async def test_add_attachments_checks_all_files_before_uploading(self):
        with tempfile.TemporaryDirectory() as d:
            ok, empty = Path(d, "ok.txt"), Path(d, "empty.txt")
            ok.write_bytes(b"abc")
            empty.write_bytes(b"")
            cases = {
                "沒有檔案": [],
                "檔案不存在": [str(ok), str(Path(d, "missing.txt"))],
                "空檔": [str(ok), str(empty)],
                "太多檔": [str(ok)] * (JiraClient.MAX_ATTACH_FILES + 1),
            }
            for label, paths in cases.items():
                with self.subTest(label):
                    fake = FakeJira()
                    with self.assertRaises(ValueError) as ctx:
                        await self.run_with(fake, lambda c: c.add_attachments("EHRMS-1", paths))
                    self.assertIn("未上傳任何檔案", str(ctx.exception))
                    self.assertEqual(fake.writes(), [])
            with patch.object(JiraClient, "MAX_ATTACH_BYTES", 2):
                fake = FakeJira()
                with self.assertRaises(ValueError):
                    await self.run_with(fake, lambda c: c.add_attachments("EHRMS-1", [str(ok)]))
                self.assertEqual(fake.writes(), [])


if __name__ == "__main__":
    unittest.main()
