# EHRMS 知識庫使用說明（ehrms-tools）

處理 EHRMS 問題（Jira 維運單、規則詢問、除錯）時，依本說明查知識與寫回。

工作流程依 skill：處理維運單 → `crisis-triage`；修改程式、上版 → `bug-fix`。

## 先判斷產品

這套工具同時被 EHRMS 1.0 與 MAX 的維運使用，兩個產品的單、知識與筆記不可混用。

| 產品 | 代碼 | Jira 專案 | 單號長相 |
|---|---|---|---|
| EHRMS 1.0 | `EHRMS1` | `EHRMSONE` | `EHRMSONE-35169` |
| EHRMS MAX（2.0） | `MAX` | `EHRMS` | `EHRMS-31372` |

- 有單號時看前綴。使用者只給數字時視為 `EHRMSONE-`；MAX 的單要給完整單號。
- 沒有單號又判斷不出產品時先問使用者，不要猜。
- 本說明的知識來源（Wiki、團隊記憶、FAQ、SOP、Task、公告、結案紀錄）都是 **EHRMS 1.0** 的；
  處理 MAX 時不可拿來當 MAX 的答案，MAX 的知識查 `max-knowledge`（另有 MAX 專用的 skill）。
- MAX 的工作筆記一樣用 `note_log` 寫（產品標 `MAX`）；MAX 已確認的知識寫 `max-knowledge`，
  不用 `remember`、`jira_log`、`faq_log`、`sop_log`、`task_log`。
- 開單用 Jira MCP 的 `create_issue`：`project` 必填，EHRMS 1.0 填 `EHRMSONE`、MAX 填 `EHRMS`，不可開錯專案。

## 知識來源

| 想知道 | 來源 | 工具 |
|---|---|---|
| 系統為什麼這樣（原則、大規則、選單、程式在哪個資料夾） | Wiki | `wiki_lookup` |
| 程式入口、細節、例外、過往排查結論 | 團隊記憶 | `recall` |
| 過往相似案件的根因與解法（過往分析，精度較低，僅供參考） | Jira 結案紀錄 | `jira_lookup` |
| 怎麼回覆客戶（人工整理） | FAQ | `faq_lookup` |
| 已知問題、版本異動 | 公告 | `bulletin_lookup` |
| 回報的錯誤是不是已知版更問題（更新程式、修正版號、適用客戶） | 版更公告（整批列出） | `version_bulletins` |
| 客戶需求怎麼處理：前置確認、操作路徑或該套哪個 Task、要請客戶補什麼 | SOP | `sop_lookup` |
| 修改客戶資料的 SQL 範本 | Task 罐頭語法 | `task_lookup` |
| 這家客戶有沒有客製、客製了哪些程式與規格書 | 客製紀錄（查無分支不等於確定是標準版） | `custom_lookup` |
| 資料表、欄位、關聯 | 資料字典 | DB MCP `search_tables`、`get_table_columns` |
| Jira 單內容 | Jira | Jira MCP `get_issue` |

## 依需求決定查詢順序

先讀單（描述、最新留言、附件），判斷本次需求，**維運單不等於 bug**：

| 需求 | 查詢 |
|---|---|
| 案件摘要／進度 | 只讀單，整理訴求、進度、下一步 |
| 資料查詢／調整／解鎖 | `sop_lookup`（前置確認與該套哪個 Task）→ `task_lookup` |
| 操作／規則詢問 | `wiki_lookup` → `faq_lookup`（或 `sop_lookup` 取操作路徑）→ `recall` |
| 疑似異常 | `recall`＋`jira_lookup`＋`version_bulletins`（並行）→ `wiki_lookup` 確認原則 → 資料不足時 `sop_lookup` 列出要請客戶補的資料 → 仍不足才讀程式 |

`wiki_lookup` 先用 query 搜尋，需要原文再用 `page`＋`section`（例：`R7`、`程式地圖`、`上半`）。

## 來源互相矛盾時

有程式碼證據的記憶 ＞ Wiki ＞ 人工 FAQ／公告／SOP／Task ＞ 🤖 AI 撰寫的 FAQ／SOP／Task ＞ Jira 結案紀錄（僅供參考）。記憶與 Wiki 不符時，以有證據者為準，並在回覆中提醒使用者 Wiki 可能需要修正（由 Wiki 管理者處理）。

寫入者帶 `(AI)`（如 `ziping.zhou(AI)`）的資料是 AI 經工具寫入的；引用時說明出處，Task 語法尤其要逐行確認。

## 工作筆記（一定要做）

這輪只要做過下面任何一件事，就要用 `note_log` 記下來，不用判斷有沒有結論：**讀過程式碼、查過資料表結構、讀過 Jira 單，或被使用者糾正或補充**。

- 不需要確認，對錯不論；寫錯會由審核處理，漏寫才是問題。
- 查到就當場寫，不要等到回覆前；一件事一筆，同一輪可以寫很多筆。
- 產品要分開：有 Jira 單號就填 `ref_key`，產品由單號前綴決定；沒有單號時必須填 `product`（`EHRMS1` 或 `MAX`）。
- 另外只要填 `topic`、`content`。還沒有結論就寫過程（做了什麼、查到什麼、卡在哪、目前的假設）；有結論可標 `kind=finding`，使用者的修正標 `kind=correction`。
- 唯一不用寫：這輪只查了知識庫，沒有做上面任何一件事。不寫客戶的實際資料。
- 工作筆記不是正式知識、查詢工具查不到，審核確認後才會升級。

## 寫回正式知識（確認後才寫）

正式知識（以下各項）只記錄**已確認**的結論；推測、尚未驗證的不寫。這條規則不適用於上一節的工作筆記。

- 案件原因或處理依據確認後，用 `jira_log`（先以 `jira_lookup(單號)` 查重，結論改變才帶 `supersedes`）。
- 跨單可通用的系統行為或程式入口，用 `remember`。已有 Wiki 頁的主題只寫 Engineer 型（程式細節），不再寫 System 型。
- 可直接回覆客戶的問答，且 `faq_lookup` 查無 → `faq_log`。
- 同一種客戶需求的處理步驟已確認，且 `sop_lookup` 查無 → `sop_log`（依 SOP 模板）。
- 實際案件已用某段 SQL 修正資料並確認無誤 → 先 `jira_log`，再 `task_log`（refs 帶該單號）。
- 三個工具的 `refs`（依據）必填；查重擋下時改用回傳的既有 ID。人工資料不可改，只能在回覆中建議。
- 寫入後在回覆中列出新增或更新的 ID，讓使用者知道。

## 必守限制

- **公司 DB 沒有客戶資料**：維運單不可用 DB MCP 查客戶的公司、員工、假勤、薪資資料；需要佐證時提供 SQL 請客戶端執行。DB MCP 只用來查結構。使用者提供客戶端配對碼時，可改用 `ehrms-custom-mcp` 直接查該客戶資料庫（使用規則內建在該 MCP）。
- `task_lookup` 的 SQL 只是範本，須人工確認參數與影響範圍，不可自動執行。
- 查單或分析完成後，不自動改程式、執行資料更新或送出 Jira 評論；需要時先取得使用者同意。
