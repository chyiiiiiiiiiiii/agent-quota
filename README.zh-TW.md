# agent-quota

[English](README.md) · **繁體中文**

**在狀態列看到訂閱額度還剩多少 —— 在撞牆之前。**

Claude Code 與 Codex 的用量工具算的都是**成本**：燒掉幾個 token、換算成 API 定價多少錢。
但那不是你需要的數字。訂閱制真正的問題是「我的額度還剩多少、撐不撐到重置」—— 兩個 CLI
都拿到了答案，卻都沒把它放在你會看到的地方。

這個專案把它撈出來。

```
Opus 5 · high │ 5小時 剩 96% ↻2小時 │ 本週 剩 11% ↻20小時 │ 上下文 剩 90% │ 本次 $2.48
```

另外附一個看全局的 dashboard，以及週額度快見底時的系統通知。

![Dashboard, light](docs/dashboard-light.png)

<details>
<summary>深色主題</summary>

![Dashboard, dark](docs/dashboard-dark.png)
</details>

截圖用的是 `--demo` 假資料。你自己的數字不會離開這台機器 —— 除了 `ccusage` 去抓模型定價，
這裡不發任何網路請求。

## 數字從哪裡來

兩個來源都沒有文件，這正是為什麼沒有工具在顯示它們。都是從 CLI 寫進磁碟的東西讀出來的：

**Claude Code** 每次 render 狀態列時，都會把一包 JSON 從 stdin 餵給 `statusLine` 指令。裡面有：

```json
"rate_limits": {
  "five_hour": {"used_percentage": 6,  "resets_at": 1785060000},
  "seven_day": {"used_percentage": 89, "resets_at": 1785124800}
}
```

沒有對應的 CLI 指令 —— `claude` 沒有 `usage` 子命令 —— 所以狀態列是唯一能撈到它的地方。
`statusline.py` 讀完之後會順手落檔，dashboard 與通知才看得到同一份資料。

**Codex** 同樣沒有用量指令，但它每次收到 API 回應後，會把伺服器回報的額度寫進
`~/.codex/sessions/YYYY/MM/DD/rollout-*.jsonl`：

```json
{"type":"event_msg","payload":{"type":"token_count",
  "rate_limits":{"primary":{"used_percent":3.0,"window_minutes":10080,
                            "resets_at":1785555123},
                 "plan_type":"plus"}}}
```

`codex_quota.py` 讀最新的那一筆（約 2 ms；它按日期目錄剪枝，而且只讀每個檔的尾巴）。

所以兩邊都是**快照，不是即時值** —— 新鮮度分別等於「你上次 render 狀態列」與
「你上次開 Codex」。這裡每個介面都會標出數字多舊，如果你要拿它做東西，請保持這個習慣。

## 安裝

需要 Python 3.8+（macOS 內建的 `python3` 就夠，沒有第三方套件），成本那半需要
[ccusage](https://github.com/ryoppippi/ccusage)：`npm i -g ccusage`。

```sh
git clone https://github.com/chyiiiiiiiiiiii/agent-quota.git ~/agent-quota
python3 ~/agent-quota/install.py
```

不想打兩行的話：

```sh
curl -fsSL https://raw.githubusercontent.com/chyiiiiiiiiiiii/agent-quota/main/install.sh | sh
```

把網路上的腳本直接餵給 shell，這件事本來就有人會拒絕，所以上面的 clone 才是文件的主路徑 ——
這條一行版只是幫你省掉 clone。它會裝到 `~/agent-quota`（用 `AGENT_QUOTA_SRC` 覆寫）、
遇到不是這個 repo 的目錄會直接拒絕、重跑是原地更新所以也可以當升級指令用。
要帶參數就 `sh -s -- --dry-run`。

安裝腳本會幫你改 `~/.claude/settings.json`：它是把檔案 parse 進來、加上狀態列與額度 hook、
其他設定原樣寫回。動手前先備份並告訴你備份路徑，而且可以重複執行 —— 第二次跑是替換自己的
條目，不會疊出第二份。如果你已經有別的 statusLine，它會講出來然後什麼都不做，不會蓋掉你的選擇。

```sh
python3 install.py --dry-run     # 只顯示會改什麼，不寫入
python3 install.py --no-alert    # 只裝狀態列，不裝通知
python3 install.py --uninstall   # 兩個都移除
```

接著重開 Claude Code（或開一次 `/hooks`）讓它重讀設定，然後送任何訊息。要確認整條鏈都通：

```sh
python3 ~/agent-quota/doctor.py
```

它會檢查 Python、ccusage、兩個設定條目、快照到底有沒有被寫出來、軌跡累積了幾筆、
Codex 讀取器與 dashboard —— 不對的項目會直接印出修法。通知權限是 macOS 唯一不讓程式查詢的，
所以用實測代替：`python3 quota_alert.py --test`。

<details>
<summary>改用手動設定</summary>

`python3 install.py --print-config` 會印出要合併的 JSON，而且是用安裝腳本會寫入的同一份值
產生的 —— 所以手動路徑不可能跟自動路徑漂掉。它印的是片段而不是完整檔案，因為印一個完整的
物件會誘導人整份取代掉自己本來就有東西的 settings.json。

**狀態列** —— 寫進 `~/.claude/settings.json`：

```json
"statusLine": {
  "type": "command",
  "command": "/usr/bin/python3 /Users/you/agent-quota/statusline.py",
  "padding": 0
}
```

**額度通知**（選用，macOS）—— 同一個檔案。每個門檻在每個重置週期只叫一次，所以它會一直
值得你看：

```json
"hooks": {
  "Stop": [{"matcher": "*", "hooks": [
    {"type": "command",
     "command": "/usr/bin/python3 /Users/you/agent-quota/quota_alert.py",
     "timeout": 10}
  ]}]
}
```

macOS 是透過 `osascript` 發通知，所以終端機 App 需要在「系統設定 → 通知」裡被允許 ——
沒開的話 hook 會照跑，但你什麼都不會看到。

</details>

**Dashboard**：

```sh
python3 ~/agent-quota/build_dashboard.py --open           # 你的資料
python3 ~/agent-quota/build_dashboard.py --demo --open    # 假資料，先看看長什麼樣
```

要每小時自動重建：複製 `launchd/com.agent-quota.dashboard.plist.template`，把兩個佔位路徑
換掉，丟進 `~/Library/LaunchAgents/`，然後 `launchctl load`。

⚠️ repo **不要放在 `~/Desktop`**。macOS 的 TCC 會讓 launchd 起的行程讀不到桌面資料夾
（`Operation not permitted`），排程會靜靜地一直失敗。`~/Developer` 這類位置沒問題。

## 設定

| 環境變數 | 預設 | 用途 |
|---|---|---|
| `AGENT_QUOTA_HOME` | `~/.agent-quota` | 狀態目錄（快照、歷史、語言快取） |
| `AGENT_QUOTA_LANG` | 跟隨系統 | 強制 `en` 或 `zh-Hant` |
| `AGENT_QUOTA_THRESHOLDS` | `seven_day=95\|85 five_hour=95` | 通知門檻，單位是「已用百分比」 |
| `CODEX_HOME` | `~/.codex` | Codex CLI 的狀態目錄 |

沒有任何地方寫死家目錄。`ccusage` 是依序找 `PATH`、nvm、Volta、Bun、Homebrew ——
寫死 nvm 的版本目錄會在下一次 `nvm install` 之後直接壞掉。而且它是 node shim，
子行程的 PATH 必須含有同目錄下的 `node`，否則會 exit 127。

## 語言

UI 跟隨作業系統，目前有 `en` 與 `zh-Hant`。在 macOS 上會**先讀 `AppleLanguages`
偏好、才看環境變數** —— 因為 Claude Code 執行 hook 時是 `LANG=C.UTF-8`，先信環境變數
就會把英文餵給一台全中文的 Mac。

新增語言是一個獨立的改動：把 `i18n.py` 裡的 `EN` 區塊複製一份、翻譯 value、註冊到
`LOCALES`。狀態列、通知、dashboard 共用同一組 key，所以一個完整的區塊就能翻完三個介面；
翻一半也沒關係，缺的 key 會逐條退回英文，而不是顯示空白。

翻譯時有兩個硬約束：

- **不要調換格式引數的順序。** `verdict_*` 一律收到
  `(視窗名稱, 剩餘, 消耗速度子句)`。調換之後會靜靜產生像
  「Tight — Claude Code week left on the 9% window」這種句子。
- **狀態列要維持精簡。** 目前兩個語言都落在 86–87 個顯示欄（中日文算兩欄），
  請把 ~90 當上限。終端機是從右邊截斷，所以太長的那條，被切掉的正是你新加的東西。

## 設計筆記

看起來像細節、但其實是承重結構的東西：

- **每一段都要自己說明自己。** 光給一個 `11%` 不算資訊 —— 讀的人無法判斷那是什麼的
  百分比、也不知道是「剩下」還是「用掉」。所以格式一律是：名詞、「剩」、數值。
- **一頁只用一種語意方向。** 卡片講「剩餘」，趨勢圖就也畫「剩餘」。剩餘與已用混用，
  會逼讀者為了比較兩個並排的數字而在腦中做減法。
- **成本只到 agent／日。** Codex 的 log 只有整日金額、沒有 per-model 成本，所以模型是
  用 token 排名。把那筆總額硬分攤到各模型，等於編數字。
- **消耗軌跡是分面而不是疊圖。** 藍色與橘色在這頁下半已經是「Claude」與「Codex」的意思，
  在這裡再加第三、第四條線會被讀成又多了幾個 agent。
- **通知按重置週期去重。** 每回合都跳的通知，一天內就會被關掉，那等於沒有通知。
- **絕不對 ccusage 加 `--offline`。** 它的快取定價實測低估約 10%；一個快的錯數字比一個
  慢的對數字更糟。

## 已知限制

- 實務上**只支援 macOS**。dashboard 與狀態列是可攜的 Python，但語言偵測與通知用的是
  macOS 的機制。
- **依賴未公開欄位。** 兩個 CLI 都沒有對 `rate_limits` 做任何相容性承諾。哪天改名或移除，
  額度那幾段會變成「額度 無資料」、狀態列其他部分照常運作 —— 這個降級是刻意設計的，
  但你會需要一個 patch。
- **`/usage` 與 `/status` 才是權威。** 需要即時數字而不是快照時，在 session 裡打它們。

## 授權

MIT
