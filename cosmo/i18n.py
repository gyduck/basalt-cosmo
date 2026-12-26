"""Interface language dictionaries and resolution rules (spec section 8).

zh-CN is the source language: every user-facing string in the console is
written once, in simplified Chinese, and the three other locales are keyed
"source -> translation" dictionaries. The web console applies them in place
via a DOM observer; this module mirrors the same data so the completeness
and round-trip properties can be tested without a browser.

Round-trip stability means: translating a source string to any locale and
back through the reversed dictionary restores the source exactly, so
flipping languages never leaves residue behind.
"""

from __future__ import annotations

LOCALES = ("zh-CN", "zh-TW", "en", "ja")
SOURCE_LOCALE = "zh-CN"

TRANSLATIONS: dict[str, dict[str, str]] = {
    "zh-TW": {
        "总览": "總覽", "引擎管理": "引擎管理", "模型管理": "模型管理",
        "运行": "運行", "对话测试": "對話測試", "监测": "監測", "设置": "設定",
        "空闲": "空閒", "启动中": "啟動中", "已加载": "已載入", "错误": "錯誤",
        "启动": "啟動", "重启": "重啟", "停止": "停止", "刷新": "刷新",
        "检查更新": "檢查更新", "下载": "下載", "取消": "取消", "删除": "刪除",
        "设为当前": "設為當前", "修复环境": "修復環境", "导入": "匯入",
        "打开目录": "開啟資料夾", "保存": "儲存",
        "引擎状态": "引擎狀態", "版本": "版本", "相位": "相位", "模型": "模型",
        "硬件": "硬體", "引擎日志": "引擎日誌",
        "外观": "外觀", "主题": "主題", "语言": "語言", "跟随系统": "跟隨系統",
        "局域网访问": "區域網路存取", "访问码": "存取碼", "开机自启": "開機自啟",
        "数据目录": "資料目錄", "Python 环境": "Python 環境", "一键修复": "一鍵修復",
        "登录": "登入", "密码": "密碼", "登出": "登出",
        "未安装引擎": "未安裝引擎", "暂无模型": "尚無模型",
        "发送": "發送", "温度": "溫度", "上下文": "上下文",
        "GPU / CPU / 内存 / 显存": "GPU / CPU / 記憶體 / 顯示記憶體",
        "GPU / CPU / 内存 / 磁盘": "GPU / CPU / 記憶體 / 磁碟",
        # --- finishing round: run page and chat page copy -------------------
        "推理参数": "推理參數", "显存预算": "顯示記憶體預算",
        "KV 常驻": "KV 常駐", "并发请求": "並發請求", "引擎": "引擎",
        "实时统计": "即時統計", "清空": "清空", "暂无回复": "尚無回覆",
        "等待引擎回复…": "等待引擎回覆…", "轮": "輪", "平均延迟": "平均延遲",
        "累计词元": "累計詞元", "首 token 延迟": "首 token 延遲",
        "解码速度": "解碼速度", "总延迟": "總延遲", "延迟": "延遲",
        "词元": "詞元", "已保存": "已儲存", "保存失败": "儲存失敗",
        # --- fork-line UI sync: accent colour + monitor card customisation
        "CPU 占用": "CPU 佔用", "内存": "記憶體", "磁盘": "磁碟",
        "GPU 负载": "GPU 負載", "GPU 显存": "GPU 記憶體",
        "PCIe 链路": "PCIe 鏈路", "网络": "網路", "功耗": "功耗",
        "自定义卡片": "自訂卡片", "上移": "上移", "下移": "下移",
        "显示": "顯示", "隐藏": "隱藏", "显示此卡片": "顯示此卡片",
        "隐藏此卡片": "隱藏此卡片", "收起面板": "收起面板",
        "核心": "核心", "来源": "來源", "峰值": "峰值", "累计": "累計",
        "CPU 温度": "CPU 溫度", "CPU 功耗": "CPU 功耗",
        "累计电量": "累計電量", "无数据": "無資料",
        "等待采样…": "等待取樣…",
        "按钮颜色": "按鈕顏色", "主题默认": "主題預設",
        "主题默认蓝": "主題預設藍", "自定义": "自訂",
        # --- F7: battery card (hardware-conditional tenth card) -----------
        "电池": "電池", "硬件条件": "硬體條件",
        "充电": "充電", "市电": "市電",
        "充电中": "充電中", "未充电": "未充電",
        "接通": "接通", "断开": "斷開",
        # --- F7: prefill speed statistic (run page) ------------------------
        "预填充速度": "預填充速度",
        # --- F7: overview hardware card (machine block labels) -------------
        "系统": "系統", "架构": "架構",
       "Python": "Python", "CPU 核心": "CPU 核心",
        # --- F8: card customisation = edit mode -----------------------------
        "完成编辑": "完成編輯",
        "编辑模式：长按卡片可拖拽排序，点 × 隐藏；隐藏的卡片在底部抽屉还原。":
           "編輯模式：長按卡片可拖曳排序，點 × 隱藏；隱藏的卡片在底部抽屜還原。",
        # --- F8: bottom drawer for hidden cards -------------------------------
        "隐藏卡片": "隱藏卡片", "还原": "還原", "还原此卡片": "還原此卡片",
        # --- F9: overview selection controls (spec section 3) -----------------
        "选择引擎": "選擇引擎", "选择模型": "選擇模型", "当前": "當前",
        "引擎正在运行，切换版本需先停止。停止引擎并切换？":
            "引擎正在運行，切換版本需先停止。停止引擎並切換？",
        # --- F9: overview instruction-set label (spec section 3) --------------
        "指令集": "指令集",
        # --- F9: merged engine-and-model management page (spec section 3) ----
        "引擎与模型": "引擎與模型", "引擎与模型管理": "引擎與模型管理",
        "更新源": "更新來源", "zip 路径": "zip 路徑", "目录路径": "目錄路徑",
        "仓库 ID": "倉庫 ID", "文件名": "文件名", "外部工具": "外部工具",
        "工具 ID": "工具 ID", "预设": "預設", "挂载器": "掛載器",
        "配置": "配置", "最新": "最新", "环境正常": "環境正常",
        "环境缺失": "環境缺失", "路径": "路徑", "大小": "大小",
        "下载中": "下載中", "下载完成": "下載完成", "已取消": "已取消",
        "进度": "進度", "符合资格": "符合資格", "不符合资格": "不符合資格",
        "当前引擎": "當前引擎", "暂无工具": "尚無工具",
    },
    "en": {
        "总览": "Overview", "引擎管理": "Engine Management",
        "模型管理": "Model Management", "运行": "Run",
        "对话测试": "Chat Test", "监测": "Monitor", "设置": "Settings",
        "空闲": "Idle", "启动中": "Starting", "已加载": "Loaded",
        "错误": "Error", "启动": "Start", "重启": "Restart", "停止": "Stop",
        "刷新": "Refresh", "检查更新": "Check for Updates", "下载": "Download",
        "取消": "Cancel", "删除": "Delete", "设为当前": "Set as Current",
        "修复环境": "Repair Environment", "导入": "Import",
        "打开目录": "Open Folder", "保存": "Save",
        "引擎状态": "Engine Status", "版本": "Version", "相位": "Phase",
        "模型": "Model", "硬件": "Hardware", "引擎日志": "Engine Log",
        "外观": "Appearance", "主题": "Theme", "语言": "Language",
        "跟随系统": "Follow System", "局域网访问": "LAN Access",
        "访问码": "Access Code", "开机自启": "Start on Boot",
        "数据目录": "Data Directory", "Python 环境": "Python Environment",
        "一键修复": "One-Click Repair", "登录": "Sign In", "密码": "Password",
        "登出": "Sign Out", "未安装引擎": "No engines installed",
        "暂无模型": "No models yet", "发送": "Send",
        "温度": "Temperature", "上下文": "Context",
        "GPU / CPU / 内存 / 显存": "GPU / CPU / Memory / VRAM",
        "GPU / CPU / 内存 / 磁盘": "GPU / CPU / Memory / Disk",
        # --- finishing round: run page and chat page copy -------------------
        "推理参数": "Inference parameters", "显存预算": "VRAM budget",
        "KV 常驻": "KV resident", "并发请求": "Concurrent requests",
        "引擎": "Engine", "实时统计": "Live statistics", "清空": "Clear",
        "暂无回复": "No replies yet", "等待引擎回复…": "Waiting for the engine…",
        "轮": " turns", "平均延迟": "average latency",
        "累计词元": "tokens total", "首 token 延迟": "first-token latency",
        "解码速度": "decode speed", "总延迟": "total latency",
        "延迟": "latency", "词元": "tokens", "已保存": "saved",
        "保存失败": "save failed",
        # --- fork-line UI sync: accent colour + monitor card customisation
        "CPU 占用": "CPU usage", "内存": "Memory", "磁盘": "Disk",
        "GPU 负载": "GPU load", "GPU 显存": "GPU memory",
        "PCIe 链路": "PCIe link", "网络": "Network",
        "功耗": "Power draw", "自定义卡片": "Customize cards",
        "上移": "Move up", "下移": "Move down", "显示": "Show",
        "隐藏": "Hide", "显示此卡片": "Show this card",
        "隐藏此卡片": "Hide this card", "收起面板": "Collapse panel",
        "核心": "cores", "来源": "source", "峰值": "peak",
        "累计": "total", "CPU 温度": "CPU temperature",
        "CPU 功耗": "CPU power", "累计电量": "energy total",
        "无数据": "no data", "按钮颜色": "Button color",
        "等待采样…": "Waiting for samples…",
        "主题默认": "Theme default", "主题默认蓝": "Theme default blue",
        "自定义": "Custom",
        # --- F7: battery card (hardware-conditional tenth card) -----------
        "电池": "Battery", "硬件条件": "Hardware-gated",
        "充电": "Charge", "市电": "AC power",
        "充电中": "Charging", "未充电": "Not charging",
        "接通": "Online", "断开": "Offline",
        # --- F7: prefill speed statistic (run page) ------------------------
        "预填充速度": "prefill speed",
        # --- F7: overview hardware card (machine block labels) -------------
        "系统": "System", "架构": "Architecture",
       "Python": "Python", "CPU 核心": "CPU cores",
        # --- F8: card customisation = edit mode -----------------------------
        "完成编辑": "Done editing",
        "编辑模式：长按卡片可拖拽排序，点 × 隐藏；隐藏的卡片在底部抽屉还原。":
           "Edit mode: hold a card to drag-reorder, tap × to hide; hidden cards are restored from the bottom drawer.",
        # --- F8: bottom drawer for hidden cards -------------------------------
        "隐藏卡片": "Hidden cards", "还原": "Restore",
        "还原此卡片": "Restore this card",
        # --- F9: overview selection controls (spec section 3) -----------------
        "选择引擎": "Choose engine", "选择模型": "Choose model",
        "当前": "Current",
        "引擎正在运行，切换版本需先停止。停止引擎并切换？":
            "The engine is running; switching versions requires stopping it first. Stop the engine and switch?",
        # --- F9: overview instruction-set label (spec section 3) --------------
        "指令集": "Instruction set",
        # --- F9: merged engine-and-model management page (spec section 3) ----
        "引擎与模型": "Engines & Models",
        "引擎与模型管理": "Engine & Model Management",
        "更新源": "Update source", "zip 路径": "zip path",
        "目录路径": "Folder path", "仓库 ID": "Repository ID",
        "文件名": "File name", "外部工具": "External tools",
        "工具 ID": "Tool ID", "预设": "Preset", "挂载器": "Harness",
        "配置": "Configure", "最新": "Latest", "环境正常": "Environment ok",
        "环境缺失": "Environment missing", "路径": "Path", "大小": "Size",
        "下载中": "Downloading", "下载完成": "Download complete",
        "已取消": "Cancelled", "进度": "Progress",
        "符合资格": "Eligible", "不符合资格": "Not eligible",
        "当前引擎": "Current engine", "暂无工具": "No tools yet",
    },
    "ja": {
        "总览": "概要", "引擎管理": "エンジン管理", "模型管理": "モデル管理",
        "运行": "実行", "对话测试": "チャットテスト", "监测": "モニタ",
        "设置": "設定", "空闲": "アイドル", "启动中": "起動中",
        "已加载": "読み込み済み", "错误": "エラー", "启动": "起動",
        "重启": "再起動", "停止": "停止", "刷新": "更新",
        "检查更新": "更新を確認", "下载": "ダウンロード", "取消": "キャンセル",
        "删除": "削除", "设为当前": "現在のエンジンに設定",
        "修复环境": "環境を修復", "导入": "インポート",
        "打开目录": "フォルダを開く", "保存": "保存",
        "引擎状态": "エンジン状態", "版本": "バージョン", "相位": "フェーズ",
        "模型": "モデル", "硬件": "ハードウェア", "引擎日志": "エンジンログ",
        "外观": "外観", "主题": "テーマ", "语言": "言語",
        "跟随系统": "システム追従", "局域网访问": "ローカルネットワーク",
        "访问码": "アクセスコード", "开机自启": "自動起動",
        "数据目录": "データディレクトリ", "Python 环境": "Python 環境",
        "一键修复": "ワンクリック修復", "登录": "ログイン", "密码": "パスワード",
        "登出": "ログアウト", "未安装引擎": "エンジン未インストール",
        "暂无模型": "モデルなし", "发送": "送信",
        "温度": "温度", "上下文": "コンテキスト",
        "GPU / CPU / 内存 / 显存": "GPU / CPU / メモリ / VRAM",
        "GPU / CPU / 内存 / 磁盘": "GPU / CPU / メモリ / ディスク",
        # --- finishing round: run page and chat page copy -------------------
        "推理参数": "推論パラメータ", "显存预算": "VRAM予算",
        "KV 常驻": "KV常駐", "并发请求": "同時リクエスト", "引擎": "エンジン",
        "实时统计": "ライブ統計", "清空": "クリア", "暂无回复": "返信まだなし",
        "等待引擎回复…": "エンジンの応答待ち…", "轮": "ターン",
        "平均延迟": "平均レイテンシ", "累计词元": "合計トークン",
        "首 token 延迟": "初回トークンレイテンシ", "解码速度": "デコード速度",
        "总延迟": "総レイテンシ", "延迟": "レイテンシ", "词元": "トークン",
        "已保存": "保存済み", "保存失败": "保存失敗",
        # --- fork-line UI sync: accent colour + monitor card customisation
        "CPU 占用": "CPU 使用率", "内存": "メモリ", "磁盘": "ディスク",
        "GPU 负载": "GPU 使用率", "GPU 显存": "VRAM",
        "PCIe 链路": "PCIe リンク", "网络": "ネットワーク",
        "功耗": "消費電力", "自定义卡片": "カードのカスタマイズ",
        "上移": "上へ", "下移": "下へ", "显示": "表示",
        "隐藏": "非表示", "显示此卡片": "このカードを表示",
        "隐藏此卡片": "このカードを非表示", "收起面板": "パネルを閉じる",
        "核心": "コア", "来源": "ソース", "峰值": "ピーク",
        "累计": "合計", "CPU 温度": "CPU 温度",
        "CPU 功耗": "CPU 消費電力", "累计电量": "累計エネルギー",
        "无数据": "データなし", "按钮颜色": "ボタン色",
        "等待采样…": "サンプリング待ち…",
        "主题默认": "テーマ既定", "主题默认蓝": "テーマ既定の青色",
        "自定义": "カスタム",
        # --- F7: battery card (hardware-conditional tenth card) -----------
        "电池": "バッテリー", "硬件条件": "ハードウェア条件",
        "充电": "充電", "市电": "市電",
        "充电中": "充電中", "未充电": "未充電",
        "接通": "接続", "断开": "切断",
        # --- F7: prefill speed statistic (run page) ------------------------
        "预填充速度": "プリフィル速度",
        # --- F7: overview hardware card (machine block labels) -------------
        "系统": "システム", "架构": "アーキテクチャ",
       "Python": "Python", "CPU 核心": "CPUコア",
        # --- F8: card customisation = edit mode -----------------------------
        "完成编辑": "編集を終了",
        "编辑模式：长按卡片可拖拽排序，点 × 隐藏；隐藏的卡片在底部抽屉还原。":
           "編集モード：カードを長押しでドラッグ並び替え、× で非表示に；非表示のカードは下部ドロワーから復元します。",
        # --- F8: bottom drawer for hidden cards -------------------------------
        "隐藏卡片": "非表示のカード", "还原": "復元", "还原此卡片": "このカードを復元",
        # --- F9: overview selection controls (spec section 3) -----------------
        "选择引擎": "エンジンを選択", "选择模型": "モデルを選択",
        "当前": "現在",
        "引擎正在运行，切换版本需先停止。停止引擎并切换？":
            "エンジンは実行中です。バージョンの切り替えにはまず停止が必要です。エンジンを停止して切り替えますか？",
        # --- F9: overview instruction-set label (spec section 3) --------------
        "指令集": "命令セット",
        # --- F9: merged engine-and-model management page (spec section 3) ----
        "引擎与模型": "エンジンとモデル",
        "引擎与模型管理": "エンジンとモデル管理",
        "更新源": "更新ソース", "zip 路径": "zip パス",
        "目录路径": "フォルダのパス", "仓库 ID": "リポジトリ ID",
        "文件名": "ファイル名", "外部工具": "外部ツール",
        "工具 ID": "ツール ID", "预设": "プリセット", "挂载器": "ハーネス",
        "配置": "構成", "最新": "最新", "环境正常": "環境正常",
        "环境缺失": "環境欠落", "路径": "パス", "大小": "サイズ",
        "下载中": "ダウンロード中", "下载完成": "ダウンロード完了",
        "已取消": "キャンセル済み", "进度": "進捗",
        "符合资格": "資格あり", "不符合资格": "資格なし",
        "当前引擎": "現行エンジン", "暂无工具": "ツールなし",
    },
}


def translate(locale: str, text: str) -> str:
    """Map one source string; unknown locale or missing entry keeps source."""
    if locale == SOURCE_LOCALE:
        return text
    table = TRANSLATIONS.get(locale)
    if not table:
        return text
    return table.get(text, text)


def reverse_map(locale: str) -> dict[str, str]:
    """translation -> source for one locale (round-trip checking)."""
    table = TRANSLATIONS.get(locale, {})
    return {value: key for key, value in table.items()}


def resolve_system_locale(nav_language: str) -> str:
    """Pick the closest supported locale for a browser language tag.

    Used when the locale setting is "system": the console then always
    follows the system language (spec section 8).
    """
    tag = (nav_language or "").strip().lower().replace("_", "-")
    if tag.startswith("zh"):
        if any(part in tag for part in ("tw", "hk", "mo", "hant")):
            return "zh-TW"
        return "zh-CN"
    if tag.startswith("ja"):
        return "ja"
    return "en"


def roundtrip(source: str, locale: str) -> str:
    """Translate to a locale and back; equals the source when well-formed."""
    forward = translate(locale, source)
    back = reverse_map(locale)
    return back.get(forward, forward)
