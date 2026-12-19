# Zhiyienv

確定性、零 LLM 的環境變數與邊界契約驗證工具，支援 Python、JS/TS、Rust、`.env`、Dockerfile、Docker Compose 與 GitHub Actions workflow。採用純 Python 3.11+ 標準函式庫（零第三方執行期依賴）。

## 快速開始

```bash
pip install -e .

zhiyienv check .                      # 嚴格服務模式（預設）
zhiyienv check . --mode cli           # CLI 模式（放行具預設值之選用環境變數）
zhiyienv check . --mode library       # 套件庫模式（全為建議性提示）
zhiyienv check . --json               # 輸出相容 Zhiyi 的 FactEnvelope JSON 與 <= 4 KB packs
zhiyienv inventory . --json           # 完整盤點（設定與狀態合法時恆回傳 exit 0）
zhiyienv packs . --json               # 讀取頂層 <= 4 KB Domain Type packs
zhiyienv get boundary_consumers . --filter key=PORT --json
zhiyienv search SECRET . --json
zhiyienv ingest runtime_bundle.json . --json
zhiyienv decide <fact_id> . --status accepted --reason "documented"
zhiyienv verify-report report.md . --json
```

## 設定檔（`zhiyienv.toml`）

同時支援 v1.0 頂層欄位與舊版 `[zhiyienv]` 區段：

```toml
[zhiyienv]
exclude_dirs = ["units", "tests"]
mode = "cli" # "service"（預設）| "cli" | "library"

[contracts.env_var]
strict_test_env = false
strict_third_party_env = false
```

所有工具狀態集中存放於 `.zhiyienv/`（`.zhiyienv/catalog.json`、`.zhiyienv/decisions.json`、`.zhiyienv/ingested/*.json`）。

## 結束碼

- `0`：通過（或 `inventory` 盤點完成）。
- `1`：存在阻塞性漂移、未解盲點、過期決策或未落地引用（`verify-report`）。
- `2`：用法、設定檔、舊版根目錄狀態檔（`HD-ENV-1`）或非 TTY `decide`（`HD-ENV-3`）錯誤。
- `3`：決策帳本指紋毀損（`decision_fp` 不符）或覆蓋率守恆異常。

在 `--json` 模式下，**所有**結束碼（`0`、`1`、`2`、`3`）皆於 stdout 輸出合法的 `Zhiyi` `FactEnvelope` JSON。

## 架構

Zhiyienv v1.0 採用嚴格五層 DAG 架構：

- **Layer 0（純核心基礎型別）**：`zhiyienv/core/schema_core.py`、`zhiyienv/core/rules_core.py`
- **Layer 0.5（通用資料接收器）**：`zhiyienv/core/intake_receiver_core.py`
- **Layer 1（環境變數規則與讀取器）**：
  - `zhiyienv/policies/env_var_rules_core.py`、`zhiyienv/policies/env_var_policy_core.py`
  - `zhiyienv/readers/python_reader_core.py`、`zhiyienv/readers/js_ts_reader_core.py`、`zhiyienv/readers/rust_reader_core.py`
  - `zhiyienv/readers/yaml_subset_core.py`、`zhiyienv/readers/dotenv_reader_core.py`、`zhiyienv/readers/docker_compose_reader_core.py`、`zhiyienv/readers/gha_reader_core.py`
- **Layer 2（通用契約無關引擎）**：`zhiyienv/core/domain_types_core.py`、`zhiyienv/core/coverage_gate_core.py`、`zhiyienv/core/decision_ledger_core.py`、`zhiyienv/core/reconcile_core.py`、`zhiyienv/core/query_verify_core.py`、`zhiyienv/core/report_render_core.py`、`zhiyienv/core/pipeline_core.py`
- **Layer 3（薄層 I/O 轉接器與 CLI）**：`zhiyienv/adapters/walk_adapter.py`、`zhiyienv/adapters/store_adapter.py`、`zhiyienv/adapters/decide_guard_adapter.py`、`zhiyienv/cli.py`
- **Layer 4（AI 操作契約）**：`SKILL.md`
