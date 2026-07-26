#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""UI language, picked from the operating system.

Adding a language is a self-contained change: copy the `en` block, translate the
values, and register it in LOCALES. Keys are shared by the status bar, the alert
and the dashboard, so a complete block localises all three.

Detection order, and why:
  1. AGENT_QUOTA_LANG           — explicit override always wins
  2. macOS AppleLanguages       — the real answer on a Mac
  3. LC_ALL / LC_MESSAGES / LANG — everywhere else
  4. en

Step 2 comes before the environment on purpose. Claude Code runs hooks with
LANG=C.UTF-8, so trusting the environment first would show English to a user
whose Mac is entirely in Chinese.
"""

import os
import subprocess
import sys
import time

import paths

CACHE_TTL = 86400  # the OS language does not change hourly; don't pay for it hourly

EN = {
    "quota_none": "quota n/a",
    "window_5h": "5h",
    "window_7d": "week",
    # long forms: the status bar needs "5h", prose needs "5-hour quota"
    "window_5h_long": "5-hour quota",
    "window_7d_long": "weekly quota",
    "window_hours": "%dh",
    "window_days": "%dd",
    "window_minutes": "%dm",
    "context": "context",
    "left": "%s left",           # "5h left 96%" -> label, then value
    "session_cost": "session $%.2f",
    "reset_in": "resets in %s",
    "reset_now": "resetting",
    # alert
    "alert_title": "%s: %d%% left",
    "alert_body": "%d%% used, past the %d%% mark.",
    # dashboard
    "page_title": "Agent usage & quota",
    "page_eyebrow": "Claude Code · Codex · Gemini CLI",
    "page_heading": "Usage & quota",
    "page_intro": "The top half is <b>subscription quota</b> — what you actually have left. The bottom half is <b>equivalent cost</b>, reconstructed from local logs. They do not convert into each other.",
    "generated_at": "Generated %s · %d days of data",
    "quota_heading": "Quota remaining",
    "quota_note": "Both are snapshots, not live values: Claude comes from each status-bar render, Codex from your last Codex session.",
    "quota_live_note": "For live numbers, run <code>/usage</code> in Claude Code or <code>/status</code> in Codex. The Codex figure here is read back from <code>%s</code>, so it is as old as your last Codex session.",
    "quota_empty": "No quota snapshot yet. Let the Claude Code status bar render once (send any message), then rebuild.",
    "remaining_suffix": "% left",
    "used_n": "%s%% used",
    "captured": "captured %s",
    "rolling_5h": "rolling 5-hour window",
    "rolling_7d": "rolling 7-day window",
    # every verdict takes the same three arguments, in the same order:
    # (window name, remaining, burn-rate clause). Locales must not reorder them.
    "verdict_ok": "Comfortable — %s has %s left; %s.",
    "verdict_watch": "Worth watching — %s has %s left; %s.",
    "verdict_tight": "Tight — %s has only %s left; %s.",
    "verdict_burn_safe": "at the current rate it lasts past the reset",
    "verdict_burn_risk": "at the current rate it runs out ~%s before the reset",
    "verdict_burn_unknown": "not enough history to project a burn rate yet",
    "history_heading": "Quota burn-down",
    "history_note": "Percentage remaining over time. A jump up is a reset; a steep drop is you working.",
    "history_title": "%s remaining",
    "history_now": "now",
    "history_building": "%s: still collecting (%d point so far). The status bar records one every 10 minutes.",
    "history_building_plural": "%s: still collecting (%d points so far). The status bar records one every 10 minutes.",
    "cost_heading": "Cost overview",
    "cost_note": "Equivalent cost at API prices — not what your subscription charges.",
    "tile_today": "%s today",
    "tile_week": "this week (from %s)",
    "tile_month": "%s this month",
    "tile_all": "all time",
    "tile_none": "no usage",
    "daily_heading": "Daily cost",
    "daily_note": "Stacked by agent.",
    "weekly_heading": "Weekly cost",
    "weekly_note": "Weeks start Monday.",
    "models_heading": "Token share by model",
    "models_note": "Ranked by tokens rather than cost: the Codex log only reports a daily total, with no per-model cost. Splitting it would be inventing numbers.",
    "table_heading": "Detail",
    "table_show": "Show table",
    "table_hide": "Hide table",
    "col_date": "Date",
    "col_total": "Total",
    "col_tokens": "Tokens",
    "col_sum": "Sum",
    "range_7": "7 days",
    "range_30": "30 days",
    "range_90": "90 days",
    "range_all": "All",
    "rebuild_hint": "Rebuild with <code>%s</code>",
    "tokens_label": "tokens",
    "total_label": "total",
    "sev_ok": "healthy",
    "sev_watch": "watch",
    "sev_low": "low",
}

ZH_HANT = {
    "quota_none": "額度 無資料",
    "window_5h": "5小時",
    "window_7d": "本週",
    "window_5h_long": "5 小時額度",
    "window_7d_long": "週額度",
    "window_hours": "%d小時",
    "window_days": "%d天",
    "window_minutes": "%d分",
    "context": "上下文",
    "left": "%s 剩",
    "session_cost": "本次 $%.2f",
    "reset_in": "%s後重置",
    "reset_now": "重置中",
    "alert_title": "%s剩 %d%%",
    "alert_body": "已用 %d%%，超過 %d%% 門檻。",
    "page_title": "Agent 用量與額度",
    "page_eyebrow": "Claude Code · Codex · Gemini CLI",
    "page_heading": "用量與額度",
    "page_intro": "上半是<b>訂閱額度</b>，也就是你真正還剩多少；下半是<b>等值成本</b>，從本機 log 反推。兩者沒有換算關係。",
    "generated_at": "產生於 %s · %d 天資料",
    "quota_heading": "額度剩餘",
    "quota_note": "兩邊都是快照，不是即時值：Claude 來自狀態列每次 render，Codex 來自你最後一次 Codex session。",
    "quota_live_note": "要即時數字：Claude 在 session 內打 <code>/usage</code>，Codex 打 <code>/status</code>。這頁的 Codex 額度是從 <code>%s</code> 反查，你多久沒開 Codex，數字就多久沒動。",
    "quota_empty": "還沒有額度快照。讓 Claude Code 的狀態列 render 一次（送出任何訊息即可），再重新建置。",
    "remaining_suffix": "% 剩餘",
    "used_n": "已用 %s%%",
    "captured": "擷取於 %s",
    "rolling_5h": "每 5 小時滾動重置",
    "rolling_7d": "每 7 天滾動重置",
    "verdict_ok": "還很寬鬆 —— %s剩 %s，%s。",
    "verdict_watch": "可以留意 —— %s剩 %s，%s。",
    "verdict_tight": "很緊 —— %s只剩 %s，%s。",
    "verdict_burn_safe": "照目前速度撐得過重置",
    "verdict_burn_risk": "照目前速度會在重置前約 %s 用完",
    "verdict_burn_unknown": "軌跡還不夠長，算不出消耗速度",
    "history_heading": "額度消耗軌跡",
    "history_note": "剩餘比例隨時間變化。往上跳＝重置，陡降＝那段時間在燒。",
    "history_title": "%s剩餘",
    "history_now": "現在",
    "history_building": "%s：軌跡累積中（目前 %d 筆）。狀態列每 10 分鐘記一筆。",
    "history_building_plural": "%s：軌跡累積中（目前 %d 筆）。狀態列每 10 分鐘記一筆。",
    "cost_heading": "成本概覽",
    "cost_note": "以 API 定價換算的等值成本，不是訂閱扣款。",
    "tile_today": "%s 今日",
    "tile_week": "本週（%s 起）",
    "tile_month": "%s 本月",
    "tile_all": "全期累計",
    "tile_none": "無紀錄",
    "daily_heading": "每日成本",
    "daily_note": "依 agent 堆疊。",
    "weekly_heading": "每週成本",
    "weekly_note": "週一起算。",
    "models_heading": "模型 token 佔比",
    "models_note": "用 token 而非成本排名 —— Codex 的 log 只有整日金額，沒有 per-model 成本，硬分攤等於編數字。",
    "table_heading": "明細",
    "table_show": "展開表格",
    "table_hide": "收起表格",
    "col_date": "日期",
    "col_total": "合計",
    "col_tokens": "Tokens",
    "col_sum": "總計",
    "range_7": "7 天",
    "range_30": "30 天",
    "range_90": "90 天",
    "range_all": "全部",
    "rebuild_hint": "重新產生：<code>%s</code>",
    "tokens_label": "tokens",
    "total_label": "合計",
    "sev_ok": "充裕",
    "sev_watch": "留意",
    "sev_low": "偏低",
}

LOCALES = {"en": EN, "zh-Hant": ZH_HANT}


def _from_macos():
    if sys.platform != "darwin":
        return None
    try:
        out = subprocess.run(
            ["/usr/bin/defaults", "read", "-g", "AppleLanguages"],
            capture_output=True, text=True, timeout=3,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    for token in out.replace('"', " ").replace(",", " ").split():
        if "-" in token or len(token) == 2:
            return token
    return None


def _from_env():
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        val = os.environ.get(var)
        # C / POSIX mean "unset", not "English by choice"
        if val and val.split(".")[0] not in ("C", "POSIX", ""):
            return val.split(".")[0].replace("_", "-")
    return None


def _normalise(tag):
    """Map a BCP-47-ish tag onto one of LOCALES."""
    if not tag:
        return None
    tag = tag.replace("_", "-")
    lower = tag.lower()
    if lower.startswith("zh"):
        # Simplified regions fall through to English rather than being shown
        # Traditional text; translations welcome.
        if "hans" in lower or lower.split("-")[-1] in ("cn", "sg"):
            return "en"
        return "zh-Hant"
    if lower.startswith("en"):
        return "en"
    return None


def _cached_tag():
    try:
        if time.time() - os.path.getmtime(paths.LOCALE_CACHE) < CACHE_TTL:
            with open(paths.LOCALE_CACHE) as fh:
                tag = fh.read().strip()
                if tag in LOCALES:
                    return tag
    except (OSError, IOError):
        pass
    return None


def _store_tag(tag):
    if not paths.ensure_home():
        return
    try:
        with open(paths.LOCALE_CACHE, "w") as fh:
            fh.write(tag)
    except (IOError, OSError):
        pass


def resolve():
    """Return the locale key to use. Cached, because the status bar is hot."""
    forced = _normalise(os.environ.get("AGENT_QUOTA_LANG"))
    if forced:
        return forced

    cached = _cached_tag()
    if cached:
        return cached

    tag = _normalise(_from_macos()) or _normalise(_from_env()) or "en"
    _store_tag(tag)
    return tag


class Strings(object):
    """Dict-with-a-fallback: a partial translation degrades key-by-key to English."""

    def __init__(self, key=None):
        self.key = key or resolve()
        self.table = LOCALES.get(self.key, EN)

    def __call__(self, name, *args):
        text = self.table.get(name) or EN.get(name) or name
        return text % args if args else text

    def as_dict(self):
        merged = dict(EN)
        merged.update(self.table)
        return merged


if __name__ == "__main__":
    s = Strings()
    print("locale:", s.key)
    for probe in ("window_7d", "quota_heading", "verdict_tight"):
        print("  %-16s %s" % (probe, s.table.get(probe)))
