# Zhiyienv

> Zhiyi（執藝）— 出自《左傳·襄公十四年》：「工執藝事以諫」
> "Craftspeople hold fast to their craft to keep things in check."

[English](README.md) | 繁體中文

零 LLM、決定性的環境變數與部署設定靜態檢查工具。

在部署前抓出缺少的環境變數、跨檔案預設值衝突（`.env` / `Dockerfile` / 程式碼），以及誤洩到前端公開套件（`NEXT_PUBLIC_*`、`VITE_*`）的密鑰。純 Python 3.11+、零外部相依。

## 安裝

```bash
pip install zhiyienv
# 或免安裝直接執行：
uvx zhiyienv check .
```

## 用法

```bash
zhiyienv check .                      # 文字輸出（含 file:line 與盲點明細）
zhiyienv check . --mode cli           # CLI / 套件庫模式（放行有預設值的選用變數）
zhiyienv check . --json               # 結構化 JSON，適合 CI 與 AI Agent
zhiyienv decide . app_runtime::MY_VAR --status accepted --reason "由 k8s 注入"
zhiyienv clear . app_runtime::MY_VAR
```

## 檢查範圍

| 層級 | 支援語法與規則 |
|---|---|
| **Python** | `os.getenv`、`os.environ`（`get`/`pop`/`setdefault`/`[]`/`in`/別名）、Pydantic `BaseSettings`、動態與間接 `os.environ` 引用 |
| **JS / TS** | `process.env` 與 `import.meta.env`（屬性存取、中括號、解構、寫入、動態與間接引用） |
| **Rust** | `std::env::var` / `var_os`、`env!` / `option_env!`、動態呼叫 |
| **設定與 CI** | `.env*`、`Dockerfile*`（`ENV`/`ARG` + `RUN`）、`compose*.yml`（含 `- KEY` 透傳與第三方服務分離）、`.github/workflows/*.yml` |

遇到動態查找、間接引用或尚未支援的檔案（`.sh`、`.tf`、`.go`）皆採 fail-closed（回傳 `exit 1`），絕不給出假的「乾淨」。

### 尚未支援

以下情況目前不在 Zhiyienv 的理解範圍內。它們都不會被誤判成「乾淨」，而是以 `undecided` 或檢查結果的形式列出，交給你檢視並用 `decide` 處理。之後可能會陸續支援。

| 情況 | 例子 | 你會看到 |
|---|---|---|
| 一次讀取整個環境的設定函式庫 | `envalid` 的 `cleanEnv(process.env, { ... })` | 該呼叫處有一筆 `indirect_js_env` 盲點；它讀取的每個變數都會列為 `undecided`，需要各自 `decide`。 |
| Compose 的 `${VAR}` 代換被算成讀取 `.env` | `.env`：`DB_PASS=...`<br>`compose.yml`：`POSTGRES_PASSWORD=${DB_PASS}` | `.env` 裡的 `DB_PASS` 會被回報為宣告了但沒人讀取。 |
| 比執行 Zhiyienv 的 Python 版本更新的語法 | 用 Python 3.13 掃描含有 `except A, B:`（3.14 語法）的檔案 | 該檔案會有一筆 `python_syntax_error` 盲點；不同 Python 版本的結果可能不同。 |
| 備份並還原整個環境 | 測試中的 `os.environ.copy()`、`os.environ.clear()`、`os.environ.update(saved)` | 每個呼叫各有一筆 `unresolved_os.environ.*` 盲點。 |
| Shell、Terraform、Go 檔案 | `.sh`、`.zsh`、`.tf`、`.go` | 每個檔案一筆 `unsupported_*` 盲點；可以 `decide`，或在 `zhiyienv.toml` 排除。 |

已知限制：盲點 ID 依檔案內動態查找的出現順序編號。在既有的動態查找前面新增一處，會讓它們重新編號，原本的決定會顯示為 `stale`，需要再確認一次。

## 設定檔（`zhiyienv.toml`）

```toml
[zhiyienv]
mode = "service" # "service"（預設）| "cli" | "library"
exclude_dirs = ["tmp", "examples"]
extra_external = ["MY_HOST_VAR"]
```

## GitHub Actions

<!-- @link: pyproject.toml -->
```yaml
- uses: actions/checkout@v4
- uses: Kai-Li-Solo-Dev/Zhiyienv@v0.3.1
  with:
    path: .
    # mode: service # 選填：service | cli | library
```

## 真實專案實測（`v0.2.1`，單次冷掃）

| Repo | 模式 | 檔數 | 耗時 | 結果 |
|---|---|---:|---:|---|
| `fastapi/full-stack-fastapi-template` | `service` | 174 | 96 ms | 42 aligned，抓出 3 處 `default_conflict` |
| `t3-oss/create-t3-app` | `service` | 190 | 44 ms | 19 aligned，抓出 1 處 `boundary_mismatch` |
| `docker/awesome-compose` | `service` | 155 | 28 ms | 16 第三方服務 aligned，2 處 `default_conflict` |
| `expressjs/express` | `library` | 147 | 126 ms | `exit 0`（3 aligned，0 drift） |
| `BurntSushi/ripgrep` | `cli` | 108 | 107 ms | 27 aligned，0 drift |

## 架構

由 9 個純單元組成的兩層架構（詳見 [structure_map.md](structure_map.md)）：

- **Fixed Core（`model.py`、`rules_default.py`、`core_reconcile.py`）** — MECE 判定、跨邊界與預設值衝突規則、fail-closed 退出碼、指紋驗證的人類決策紀錄與基準比對。
- **Readers（`reader_python.py`、`reader_js_ts.py`、`reader_rust.py`、`reader_config.py`）** — 零 I/O 靜態抽取器，涵蓋 Python AST、JS/TS、Rust、`.env`、`Dockerfile`、`compose*.yml` 與 GitHub Actions。
- **Store & CLI（`store.py`、`cli.py`、`zhiyienv/__init__.py`）** — 決定性檔案走訪、設定與決策存取、文字／JSON 報表與隔離的 PyPI 套件入口。

## 授權條款

Apache-2.0 — 詳見 [LICENSE](LICENSE)。使用 [Zhiyi](https://github.com/Kai-Li-Solo-Dev/Zhiyi) 建置。
