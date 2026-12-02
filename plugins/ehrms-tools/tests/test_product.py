# -*- coding: utf-8 -*-
"""EHRMS 1.0 與 MAX 的產品區分（servers/MEMORY/product.py）單元測試，不連資料庫。"""
from pathlib import Path
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "servers" / "MEMORY"))

import jira_core as jc  # noqa: E402
import jira_db  # noqa: E402
import memory_core as mc  # noqa: E402
import memory_db  # noqa: E402
import product as pd  # noqa: E402


def mem_row(i, topic, ref_key="", product=None):
    row = {"id": i, "type": "System", "topic": topic, "content": topic + " 的內容說明",
           "keywords": "特休,結轉", "func_path": "", "entry_path": "", "entry_method": "",
           "supersedes": None, "ref_key": ref_key, "source": "", "created_by": "x(AI)",
           "created_at": "2026-12-01", "hits": 0, "last_hit": "", "review": "pending", "meta": {}}
    if product:
        row["product"] = product
    return row


def jira_row(i, key, title, product):
    return {"id": i, "key": key, "kind": "bug", "title": title, "root_cause": title + " 的根因",
            "resolution": "調整設定", "changed_files": "", "keywords": "特休,結轉", "supersedes": None,
            "created_by": "x(AI)", "created_at": "2026-12-01", "review": "", "meta": {},
            "product": product}


class FakeCursor:
    """依序回傳預先準備的結果：execute 之後可以 fetchone，也可以直接迭代。"""

    def __init__(self, results):
        self.results, self.calls = list(results), []
        self.current = []

    def execute(self, sql, params=None):
        self.calls.append((sql, list(params or [])))
        self.current = self.results.pop(0) if self.results else []
        return self

    def fetchone(self):
        return self.current[0]

    def __iter__(self):
        return iter(self.current)


class ResolveTests(unittest.TestCase):
    def test_of_ref(self):
        self.assertEqual(pd.of_ref("EHRMSONE-35169"), "EHRMS1")
        self.assertEqual(pd.of_ref(" ehrms-31372 "), "MAX")
        self.assertIsNone(pd.of_ref(""))
        self.assertIsNone(pd.of_ref("OTHER-1"))

    def test_resolve(self):
        self.assertEqual(pd.resolve("", "EHRMS-1"), ("MAX", None))
        self.assertEqual(pd.resolve("ehrms1", ""), ("EHRMS1", None))
        self.assertEqual(pd.resolve("MAX", "EHRMS-1"), ("MAX", None))
        for args, expect in ((("", ""), "必須帶 product"), (("EHRMS", ""), "只能是"),
                             (("EHRMS1", "EHRMS-1"), "不一致")):
            product, problem = pd.resolve(*args)
            self.assertIsNone(product)
            self.assertIn(expect, problem)

    def test_of_row_prefers_column_then_ticket_then_ehrms1(self):
        self.assertEqual(pd.of_row("MAX", "EHRMSONE-1"), "MAX")
        self.assertEqual(pd.of_row(None, "EHRMS-1"), "MAX")
        self.assertEqual(pd.of_row("", ""), "EHRMS1")
        self.assertEqual(pd.of_row("亂填", "EHRMSONE-1"), "EHRMS1")

    def test_has_column_failure_is_treated_as_missing(self):
        with mock.patch.dict(pd._has_column, {}, clear=True), \
                mock.patch.object(memory_db, "_get_conn", side_effect=RuntimeError("離線")):
            self.assertFalse(pd.has_column("dbo.HRMS_MEMORY"))
            self.assertEqual(pd._has_column, {})   # 失敗不快取，下次再查


class MemoryTests(unittest.TestCase):
    def test_active_rows_hide_max(self):
        rows = [mem_row(1, "特休結轉規則", product="EHRMS1"),
                mem_row(2, "MAX 特休結轉規則", "EHRMS-31372", product="MAX"),
                mem_row(3, "沒有 product 鍵的舊格式列")]
        self.assertEqual([r["id"] for r in mc.active_rows(rows)], [1, 3])

    def test_remember_rejects_max_ticket_before_touching_db(self):
        with mock.patch.object(memory_db, "db_enabled") as enabled, \
                mock.patch.object(memory_db, "insert_memory") as insert:
            text = mc.remember("System", "特休結轉", "內容", ref_key="EHRMS-31372")
        self.assertIn("max-knowledge", text)
        self.assertIn("未寫入", text)
        enabled.assert_not_called()
        insert.assert_not_called()

    def test_remember_writes_ehrms1(self):
        with mock.patch.object(memory_db, "db_enabled", return_value=True), \
                mock.patch.object(memory_db, "load_all", return_value=[]), \
                mock.patch.object(memory_db, "insert_memory", return_value=9) as insert:
            mc.remember("System", "特休結轉的全新主題", "一段完全不同的內容說明",
                        ref_key="EHRMSONE-35169")
        self.assertEqual(insert.call_args.kwargs["product"], "EHRMS1")

    def load(self, has_column, db_rows):
        cursor = FakeCursor([db_rows])
        conn = mock.Mock()
        conn.cursor.return_value = cursor
        with mock.patch.object(memory_db, "_get_conn", return_value=conn), \
                mock.patch.object(pd, "has_column", return_value=has_column), \
                mock.patch.dict(memory_db._cache, {}, clear=True):
            return memory_db.load_all(), cursor.calls[0][0]

    BASE = (1, "System", "t", "c", None, None, None, None, None, "EHRMS-31372", None, "x", "2026-12-01",
            0, None, "pending", None)

    def test_load_all_before_patch_uses_ticket_prefix(self):
        rows, sql = self.load(False, [self.BASE])
        self.assertNotIn("PRODUCT", sql)
        self.assertEqual(rows[0]["product"], "MAX")

    def test_load_all_after_patch_uses_column(self):
        rows, sql = self.load(True, [self.BASE + ("EHRMS1",)])
        self.assertIn("META,PRODUCT FROM", sql)
        self.assertEqual(rows[0]["product"], "EHRMS1")

    def insert(self, has_column, product):
        cursor = FakeCursor([[[5]]])
        conn = mock.Mock()
        conn.cursor.return_value = cursor
        with mock.patch.object(memory_db, "_get_conn", return_value=conn), \
                mock.patch.object(pd, "has_column", return_value=has_column), \
                mock.patch.object(memory_db, "created_by_ai", return_value="x(AI)"):
            memory_db.insert_memory("System", "t", "c", product=product)
        return cursor.calls[0]

    def test_insert_memory_writes_product_only_when_column_exists(self):
        sql, params = self.insert(True, "EHRMS1")
        self.assertIn("META,PRODUCT)", sql)
        self.assertEqual((len(params), params[-1]), (13, "EHRMS1"))
        sql, params = self.insert(False, "EHRMS1")
        self.assertNotIn("PRODUCT", sql)
        self.assertEqual(len(params), 12)
        sql, params = self.insert(True, None)
        self.assertNotIn("PRODUCT", sql)


class JiraLogTests(unittest.TestCase):
    ROWS = [jira_row(1, "EHRMSONE-35169", "特休結轉天數錯誤", "EHRMS1"),
            jira_row(2, "EHRMS-31372", "特休結轉天數錯誤", "MAX")]

    def lookup(self, query):
        with mock.patch.object(jc.mdb, "db_enabled", return_value=True), \
                mock.patch.object(jc.db, "load_all", return_value=self.ROWS):
            return jc.lookup(query)

    def test_similar_search_only_returns_ehrms1(self):
        text = self.lookup("特休結轉天數錯誤")
        self.assertIn("EHRMSONE-35169", text)
        self.assertNotIn("EHRMS-31372", text)

    def test_exact_max_ticket_is_still_found(self):
        self.assertIn("EHRMS-31372", self.lookup("EHRMS-31372"))

    def insert(self, key, has_column):
        cursor = FakeCursor([[[5]]])
        conn = mock.Mock()
        conn.cursor.return_value = cursor
        with mock.patch.object(jira_db.mdb, "_get_conn", return_value=conn), \
                mock.patch.object(pd, "has_column", return_value=has_column), \
                mock.patch.object(jira_db.mdb, "created_by_ai", return_value="x(AI)"):
            jira_db.insert_case(key, "bug", "t", "r", "s")
        return cursor.calls[0]

    def test_insert_case_derives_product_from_ticket(self):
        sql, params = self.insert("EHRMS-31372", True)
        self.assertIn("META,PRODUCT)", sql)
        self.assertEqual(params[-1], "MAX")
        sql, params = self.insert("EHRMSONE-35169", True)
        self.assertEqual(params[-1], "EHRMS1")
        sql, params = self.insert("EHRMSONE-35169", False)
        self.assertNotIn("PRODUCT", sql)
        self.assertEqual(len(params), 10)


if __name__ == "__main__":
    unittest.main()
