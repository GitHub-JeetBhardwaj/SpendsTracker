# SmartSpend AI – Intelligent Personal Expense & Budget Management

SmartSpend AI is an offline-first, production-structured personal finance and budget management application built in **Python** with **Kivy**, **KivyMD**, **SQLite**, **Pandas**, **Matplotlib**, and **Plyer**, packaged for Android using **Buildozer**.

---

## Key Features

- **Real-Time Home Dashboard**: Displays today's spend, daily budget & remaining balance, monthly expenditure & budget, configured budget savings, utilization progress bars, quick actions, and recent transactions—updated immediately after every mutation.
- **Complete Expense CRUD**: Add, edit, delete, search, filter by category or date range (Today, Week, Month, Custom), and sort by date or amount. Validates titles, numeric amounts, dates, and times.
- **Category Management**: 10 pre-seeded default categories (`Food`, `Transportation`, `Shopping`, `Entertainment`, `Education`, `Healthcare`, `Bills and utilities`, `Groceries`, `Travel`, `Other`) plus create/edit/delete for custom categories.
- **Multi-Scope Budget Engine**: Independent **Daily**, **Weekly**, **Monthly**, and **Category-wise Monthly** budgets with zero-budget and negative-balance handling.
- **Intelligent Notification System**: Evaluates `50%`, `75%`, `90%`, `100%`, and `>100%` (exceeded amount) thresholds with SQLite deduplication (`notification_history`), automatic reset on period rollovers, safe handling on expense edits/deletes, customizable thresholds, per-scope toggles, Android `NotificationChannel` + `POST_NOTIFICATIONS` permission support via `pyjnius`, and a background service entry point (`service/main.py`).
- **Analytics & Smart Financial Insights**: Pandas + Matplotlib charts (`Daily`, `Weekly`, `Monthly`, `Category Pie`, `Cumulative Trend`, `Budget vs Actual`), custom date range selection, weekly/monthly summaries, CSV export, and a modular rule-based Smart Insights engine (spending pace, month-end overrun projection, week-over-week category spikes, large-transaction anomalies, high-spend days, and savings tips).
- **Backup, Restore & Themes**: Light and Dark themes (Navy/Teal fintech palette), multi-currency support (default INR `₹`), JSON full-database backup/restore, and CSV export.
- **Future-Ready Automated Ingestion**: `TransactionSourceAdapter` and `IncomingTransaction` pipeline with `RuleBasedCategorizer` and `external_ref` duplicate prevention—ready for future SMS/UPI parsers without requesting SMS permissions in v1.

---

## Project Structure

```text
smartspend_ai/
├── main.py
├── requirements.txt
├── buildozer.spec
├── service/
│   └── main.py
├── app/
│   ├── database/
│   │   ├── db_manager.py
│   │   ├── migrations.py
│   │   └── models.py
│   ├── services/
│   │   ├── expense_service.py
│   │   ├── budget_service.py
│   │   ├── notification_service.py
│   │   ├── analytics_service.py
│   │   ├── insights_service.py
│   │   ├── settings_service.py
│   │   └── backup_service.py
│   ├── screens/
│   │   ├── dashboard.py
│   │   ├── expenses.py
│   │   ├── add_expense.py
│   │   ├── budgets.py
│   │   ├── analytics.py
│   │   └── settings.py
│   ├── widgets/
│   │   ├── expense_card.py
│   │   ├── budget_card.py
│   │   └── charts.py
│   └── utils/
│       ├── constants.py
│       ├── date_utils.py
│       └── validators.py
└── tests/
    ├── conftest.py
    ├── test_expenses.py
    ├── test_budgets.py
    ├── test_notifications.py
    ├── test_analytics.py
    └── test_date_boundaries.py
```

---

## Desktop Setup & Running Locally

From the workspace root (`MoneyTracker/`):

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r smartspend_ai\requirements.txt
cd smartspend_ai
python main.py
```

---

## Running Automated Tests

```powershell
cd smartspend_ai
..\.venv\Scripts\pytest.exe -v
```

---

## Building the Android APK (Buildozer)

Buildozer requires **Linux** (Ubuntu 22.04/24.04 or **WSL2** on Windows) with Android SDK/NDK build dependencies.

1. Install Buildozer prerequisites on Ubuntu/WSL2:
   ```bash
   sudo apt-get update
   sudo apt-get install -y python3-pip build-essential git zip unzip openjdk-17-jdk \
       autoconf libtool pkg-config zlib1g-dev libncurses5-dev libncursesw5-dev \
       libtinfo6 cmake libffi-dev libssl-dev automake
   pip install --upgrade buildozer cython==0.29.36
   ```

2. Build the debug APK from `smartspend_ai/`:
   ```bash
   cd smartspend_ai
   buildozer -v android debug
   ```

3. The generated APK will appear in `smartspend_ai/bin/`. Install onto a connected Android device via:
   ```bash
   adb install -r bin/smartspendai-1.0.0-arm64-v8a_armeabi-v7a-debug.apk
   ```

### Android Compatibility Notes
- **SQLite**: Uses `android.storage.app_storage_path()` on Android for persistent local storage across app restarts.
- **Notifications (API 26–34+)**: Requests `POST_NOTIFICATIONS` runtime permission on Android 13+ and creates a high-importance `NotificationChannel` via `pyjnius` with `plyer` fallback.
- **Background Execution**: `buildozer.spec` registers `services = monitor:service/main.py:sticky`. Note that Android Doze mode and OEM battery savers (Xiaomi/MIUI, OnePlus, Samsung) can still throttle or kill sticky services when the app is force-stopped; full guaranteed background execution across OEMs requires testing on a physical Android device and, where appropriate, disabling battery optimization or adding native `WorkManager` Java/Kotlin bindings.
- **CSV & Backup Storage**: Exports to `Download/SmartSpendAI/` on Android external storage (or `smartspend_ai/exports/` on desktop).
