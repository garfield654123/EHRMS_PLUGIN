# -*- coding: utf-8 -*-
"""產品區分：EHRMS 1.0 與 MAX 共用同一套知識庫資料表，用 PRODUCT 欄位分開。

- EHRMS1：EHRMS 1.0，Jira 專案 EHRMSONE
- MAX   ：EHRMS MAX（2.0），Jira 專案 EHRMS
MAX 的專案代碼剛好叫 EHRMS，所以 1.0 的代碼寫成 EHRMS1，避免混淆。
代碼與 Jira MCP 的 JiraClient.PRODUCT_PROJECTS 相同，兩邊要一起改。

有 Jira 單號時由單號前綴決定產品（不能填錯）；沒有單號時寫入端必須明確帶 product。
欄位由 hrms_product_patch.sql 加上；補丁還沒套用時照常寫入，只是不記錄產品。
"""
EHRMS1, MAX = "EHRMS1", "MAX"
PRODUCTS = (EHRMS1, MAX)
PROJECTS = {"EHRMSONE": EHRMS1, "EHRMS": MAX}
NAMES = {EHRMS1: "EHRMS 1.0", MAX: "EHRMS MAX"}
HINT = "EHRMS1（EHRMS 1.0，Jira 專案 EHRMSONE）或 MAX（EHRMS MAX，Jira 專案 EHRMS）"

_has_column = {}


def of_ref(ref_key):
    """由 Jira 單號前綴判斷產品；空字串或不是這兩個專案回 None。"""
    project = str(ref_key or "").strip().upper().split("-", 1)[0]
    return PROJECTS.get(project)


def resolve(product, ref_key):
    """回傳 (產品代碼, 錯誤訊息)。兩者擇一有值。"""
    given = str(product or "").strip().upper()
    if given and given not in PRODUCTS:
        return None, f"⚠️ product 只能是 {HINT}。"
    from_ref = of_ref(ref_key)
    if from_ref and given and given != from_ref:
        return None, (f"⚠️ product（{given}）與單號 {str(ref_key).strip()} 的產品（{from_ref}）不一致，未寫入。"
                      "有單號時產品由單號前綴決定，product 可以不填。")
    if from_ref or given:
        return from_ref or given, None
    return None, (f"⚠️ 沒有 Jira 單號時必須帶 product：{HINT}。"
                  "判斷不出這次處理的是哪個產品就先問使用者，不要猜。")


def of_row(column_value, ref_key):
    """一筆既有資料的產品：欄位有值就用欄位，否則看單號前綴，都沒有就當作 EHRMS 1.0
    （這些資料表原本就是 1.0 的；補丁套用前也靠這個判斷）。"""
    value = str(column_value or "").strip().upper()
    return value if value in PRODUCTS else (of_ref(ref_key) or EHRMS1)


def has_column(table):
    """資料表有沒有 PRODUCT 欄位（每個行程查一次）。查詢失敗當作沒有，不擋寫入。"""
    import memory_db as db   # 用到時才載入：memory_db 也會用這個模組
    name = table.split(".")[-1]
    if name not in _has_column:
        try:
            cur = db._get_conn().cursor()
            cur.execute(
                "SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS "
                "WHERE TABLE_NAME = ? AND COLUMN_NAME = 'PRODUCT'", [name])
            _has_column[name] = bool(cur.fetchone()[0])
        except Exception:
            return False
    return _has_column[name]
