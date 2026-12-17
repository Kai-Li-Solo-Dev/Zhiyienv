# Zhiyienv v2.0.0

以**執行圖（Execution Graph）**為核心、採 fail-closed 設計的環境變數合約檢查工具（純 Python 3.11+ 標準函式庫、零外部相依）。

## v2.0.0 核心架構精簡與升級

- **以啟動邊推導執行邊界（`execution_graph_core`）**：移除 v1 寫死的檔案類型 `boundary` 標籤與 `child_process:` 字串拼接，由各語言與設定讀取器統一產出 `launch_edges`（`repo_target`、`external_binary`、`dynamic_target`），再透過 BFS 計算環境變數可達性與外部二進位消費（例如 GHA `env:` + `run: gh` 不再誤報 `unused_provider`）。
- **100% 唯讀的 `check` 與 `inventory`**：檢查過程絕不在目標專案寫入任何檔案；`.zhiyienv/` 僅保留人工簽核的 `decisions.json`。
- **無狀態執行時追蹤（`check --trace <bundle.json>`）**：取代 v1 的 `ingest` 與 `.zhiyienv/ingested/`，將 `Zhiyiline` 8 欄位追蹤資料以無狀態參數匯入，附掛至靜態盲點的 `runtime_evidence[]` 且絕不自動消除靜態盲點。
- **精簡為 3 個子指令**：`check`、`inventory`、`decide`（含 `--version`）。

## 使用方式

```bash
# 唯讀檢查（service 模式阻擋所有未宣告讀取；cli 模式僅阻擋無預設值的必填讀取）
zhiyienv check . --mode service --json
zhiyienv check . --mode cli --trace trace.json --json

# 唯讀非阻擋盤點
zhiyienv inventory . --json

# 紀錄人工決定（強制要求互動式 TTY）
zhiyienv decide <fact_id> --expr-hash <hash> --status external --reason "由 K8s 注入"
```
