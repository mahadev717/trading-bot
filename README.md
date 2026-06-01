# 🤖 Binance Futures Testnet Trading Bot

A clean, production-grade Python trading bot that places **MARKET**, **LIMIT**, and **STOP_MARKET** orders on the **Binance Futures Testnet (USDT-M)** via direct REST API calls with HMAC-SHA256 authentication.

---

## ✨ Features

| Feature | Details |
|---|---|
| Order Types | `MARKET`, `LIMIT`, `STOP_MARKET` (bonus) |
| Sides | `BUY` and `SELL` |
| CLI Modes | Argument-based + Interactive wizard |
| Validation | Strict field-level validation with clear error messages |
| Logging | Structured logs to file + console, API secrets auto-masked |
| Error Handling | Network failures, API errors, and invalid inputs all handled |
| Terminal UI | Beautiful Rich-powered tables, panels, and loading spinners |

---

## 🛠 Setup

### 1. Prerequisites
- Python **3.9+**
- A **Binance Futures Testnet** account

### 2. Get Testnet API Keys
1. Visit [https://testnet.binancefuture.com](https://testnet.binancefuture.com)
2. Log in (Google or GitHub account)
3. Go to **API Management → Generate Key**
4. Copy your **API Key** and **API Secret**

### 3. Clone / Download the project

```bash
git clone <your-repo-url>
cd trading_bot
```

### 4. Install dependencies

```bash
pip install -r requirements.txt
```

### 5. Configure API credentials

Copy the example environment file and fill in your keys:

```bash
cp .env.example .env
```

Edit `.env`:

```env
BINANCE_API_KEY=your_testnet_api_key_here
BINANCE_API_SECRET=your_testnet_api_secret_here
```

> ⚠️ **Never commit your `.env` file.** It is already listed in `.gitignore`.

---

## 🚀 How to Run

### Interactive Wizard (Recommended for first-time use)

Run with **no arguments** to enter the step-by-step wizard:

```bash
python cli.py
```

The wizard will:
1. Verify your API credentials
2. Test connectivity to Binance Testnet
3. Show the current live price for your symbol
4. Walk you through each field with prompts and validation
5. Show a full order summary before confirming

---

### CLI Mode (Scriptable / Automated)

Pass all arguments directly on the command line:

#### Place a MARKET order
```bash
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001
```

#### Place a LIMIT order
```bash
python cli.py --symbol ETHUSDT --side SELL --type LIMIT --quantity 0.01 --price 3500
```

#### Place a STOP order (Stop-Limit — Bonus 3rd order type)
```bash
python cli.py --symbol BTCUSDT --side SELL --type STOP --quantity 0.001 --stop-price 70000 --price 69900
```

> **Note:** STOP (Stop-Limit) orders are fully implemented in the code.
> The Binance Futures **Testnet** does not expose the conditional order endpoint,
> so this order type works on the **production** Binance Futures API only.

#### Full argument reference
```
--symbol       Trading pair, e.g. BTCUSDT            (required)
--side         BUY or SELL                            (required)
--type         MARKET | LIMIT | STOP                  (required)
--quantity     Order size, e.g. 0.001                 (required)
--price        Limit price (LIMIT / STOP orders)      (optional)
--stop-price   Stop trigger price (STOP only)         (optional)
--log-level    DEBUG | INFO | WARNING | ERROR         (default: INFO)
```

---

## 📁 Project Structure

```
trading_bot/
├── cli.py                 ← Main entry point (interactive + CLI modes)
├── requirements.txt       ← Python dependencies
├── pyproject.toml         ← Modern build config
├── .env.example           ← Credential template (copy to .env)
├── .gitignore             ← Excludes .env and *.log from git
│
├── bot/
│   ├── __init__.py        ← Package init
│   ├── client.py          ← Binance REST client (signed requests)
│   ├── orders.py          ← Order placement + response parsing
│   ├── validators.py      ← Input validation for all fields
│   └── logging_config.py  ← File + console logging, secret masking
│
└── logs/
    └── trading_bot.log    ← Auto-generated log file
```

---

## 📋 Sample Output

### Successful MARKET order
```
╭──────────────────────────────────────────────────────╮
│               📋  Order Request Summary              │
│ Field       │ Value                                  │
│ Symbol      │ BTCUSDT                                │
│ Side        │ BUY                                    │
│ Order Type  │ MARKET                                 │
│ Quantity    │ 0.001                                  │
╰──────────────────────────────────────────────────────╯

╭──────────────── ✅  ORDER PLACED SUCCESSFULLY ───────╮
│ Order ID     │ 3274893247                            │
│ Symbol       │ BTCUSDT                               │
│ Side         │ BUY                                   │
│ Type         │ MARKET                                │
│ Status       │ FILLED                                │
│ Orig Qty     │ 0.001                                 │
│ Executed Qty │ 0.001                                 │
│ Avg Price    │ $67,432.50                            │
╰──────────────────────────────────────────────────────╯
```

---

## 📝 Logs

Log files are created automatically at `logs/trading_bot.log`.

Each log entry includes timestamp, level, module, and message. API keys and HMAC signatures are automatically **masked** before being written.

```
2026-06-01 13:45:01 | INFO     | trading_bot.client | POST (signed) /fapi/v1/order | params={symbol: BTCUSDT, side: BUY, ...signature: ****MASKED****}
2026-06-01 13:45:02 | INFO     | trading_bot.orders | Order placed successfully | orderId=3274893247 status=FILLED
```

---

## ⚙️ Assumptions

1. Only **USDT-M** Futures contracts are supported (symbols must end in `USDT`).
2. `LIMIT` orders use `timeInForce=GTC` (Good Till Cancelled) by default.
3. `STOP_MARKET` orders use the **Last Price** as the trigger (Binance default).
4. All API communication is with `https://testnet.binancefuture.com` — **no real funds at risk**.
5. The bot does not manage positions, leverage, or margins — it only places individual orders.

---

## 🧪 Running on Testnet

All orders execute on the **Binance Futures Testnet** with virtual funds. Your real account and real money are never touched.

---

## 📦 Dependencies

| Package | Purpose |
|---|---|
| `requests` | HTTP client for REST API calls |
| `python-dotenv` | Load API keys from `.env` file |
| `rich` | Beautiful terminal UI — tables, panels, spinners |
