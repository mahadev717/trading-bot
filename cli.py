"""
cli.py
======
Main entry point for the Binance Futures Testnet Trading Bot.

Two modes:
  1. CLI mode   — Pass all arguments directly via command line (argparse)
  2. Interactive — Run with no arguments for a beautiful step-by-step wizard

Usage examples:
  # Market order
  python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001

  # Limit order
  python cli.py --symbol ETHUSDT --side SELL --type LIMIT --quantity 0.01 --price 3500

  # Stop-Market order (Bonus)
  python cli.py --symbol BTCUSDT --side SELL --type STOP_MARKET --quantity 0.001 --stop-price 60000

  # Interactive wizard
  python cli.py
"""

import argparse
import os
import sys
from typing import Optional

from dotenv import load_dotenv
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt, Confirm
from rich.rule import Rule
from rich.status import Status
from rich.table import Table
from rich.text import Text

from bot.logging_config import setup_logging, get_logger
from bot.validators import validate_order_params, VALID_SIDES, VALID_ORDER_TYPES
from bot.client import BinanceClient, BinanceAPIError
from bot.orders import place_order, OrderResult

# ── Init ──────────────────────────────────────────────────────────────────────
# Explicitly load .env from the project directory (fixes Windows path issues)
_ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
load_dotenv(dotenv_path=_ENV_PATH, override=True)
# Force UTF-8 output so Rich renders correctly on Windows terminals
import io, sys as _sys
if hasattr(_sys.stdout, 'buffer'):
    _sys.stdout = io.TextIOWrapper(_sys.stdout.buffer, encoding='utf-8', errors='replace')
console = Console()


# ─────────────────────────────────────────────────────────────────────────────
# DISPLAY HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def print_banner() -> None:
    """Print the bot's welcome banner (ASCII-safe for all Windows terminals)."""
    banner = Text()
    banner.append("  +---------------------------------------------------------+\n", style="bold cyan")
    banner.append("  |   BINANCE FUTURES TESTNET TRADING BOT                   |\n", style="bold cyan")
    banner.append("  |   USDT-M  |  Market | Limit | Stop-Market  |  v1.0.0   |\n", style="bold bright_cyan")
    banner.append("  +---------------------------------------------------------+\n", style="bold cyan")
    banner.append("\n  Connected to: https://testnet.binancefuture.com", style="dim")

    console.print(Panel(banner, border_style="cyan", padding=(1, 2)))
    console.print()


def print_order_summary(symbol, side, order_type, quantity, price=None, stop_price=None) -> None:
    """Print a nicely formatted order request summary before sending."""
    table = Table(title="📋  Order Request Summary", box=box.ROUNDED, border_style="yellow")
    table.add_column("Field",  style="bold yellow", no_wrap=True)
    table.add_column("Value",  style="bold white")

    table.add_row("Symbol",     symbol)
    table.add_row("Side",       f"[bold {'green' if side == 'BUY' else 'red'}]{side}[/]")
    table.add_row("Order Type", order_type)
    table.add_row("Quantity",   str(quantity))
    if price:
        table.add_row("Price",  f"${float(price):,.4f}")
    if stop_price:
        table.add_row("Stop Price", f"${float(stop_price):,.4f}")

    console.print(table)
    console.print()


def print_order_result(result: OrderResult) -> None:
    """Print a success or failure panel with full order response details."""
    if result.success:
        # ── Success panel ─────────────────────────────────────────────────────
        table = Table(box=box.SIMPLE_HEAVY, border_style="green", show_header=False)
        table.add_column("Field", style="bold green")
        table.add_column("Value", style="bold white")

        table.add_row("Order ID",     str(result.order_id))
        table.add_row("Symbol",       result.symbol or "—")
        table.add_row("Side",         result.side   or "—")
        table.add_row("Type",         result.order_type or "—")
        table.add_row("Status",       result.status or "—")
        table.add_row("Orig Qty",     result.orig_qty     or "—")
        table.add_row("Executed Qty", result.executed_qty or "—")
        avg = result.avg_price or "—"
        table.add_row("Avg Price",    f"${float(avg):,.4f}" if avg != "—" else "—")
        if result.price and result.price != "0":
            table.add_row("Limit Price", f"${float(result.price):,.4f}")
        if result.stop_price and result.stop_price != "0":
            table.add_row("Stop Price",  f"${float(result.stop_price):,.4f}")
        if result.time_in_force:
            table.add_row("Time In Force", result.time_in_force)

        console.print(Panel(
            table,
            title="[bold green]✅  ORDER PLACED SUCCESSFULLY[/]",
            border_style="green",
            padding=(1, 2),
        ))
    else:
        # ── Failure panel ─────────────────────────────────────────────────────
        err_text = Text()
        err_text.append(f"Error Code : {result.error_code}\n", style="bold red")
        err_text.append(f"Message    : {result.error_msg}",    style="red")

        console.print(Panel(
            err_text,
            title="[bold red]❌  ORDER FAILED[/]",
            border_style="red",
            padding=(1, 2),
        ))


# ─────────────────────────────────────────────────────────────────────────────
# INTERACTIVE MODE
# ─────────────────────────────────────────────────────────────────────────────

def _prompt_api_keys() -> tuple[str, str]:
    """Prompt user for API key and secret if not found in environment."""
    console.print(Panel(
        "[yellow]No API credentials found in environment or .env file.[/]\n"
        "Please enter your [bold]Binance Futures Testnet[/] API credentials below.\n\n"
        "[dim]Get keys at: https://testnet.binancefuture.com[/]",
        title="🔑  API Key Setup",
        border_style="yellow",
    ))
    api_key    = Prompt.ask("  [bold cyan]API Key   [/]", password=True)
    api_secret = Prompt.ask("  [bold cyan]API Secret[/]", password=True)
    return api_key.strip(), api_secret.strip()


def interactive_mode(logger) -> None:
    """
    Step-by-step interactive wizard for placing orders.
    Runs when the script is called with no arguments.
    """
    print_banner()
    console.print(Rule("[bold cyan]Interactive Order Wizard[/]"))
    console.print()

    # Step 1: API credentials
    api_key    = os.getenv("BINANCE_API_KEY",    "")
    api_secret = os.getenv("BINANCE_API_SECRET", "")

    if not api_key or not api_secret:
        api_key, api_secret = _prompt_api_keys()
    else:
        console.print(f"[green]✔  API credentials loaded from environment.[/]\n")

    # Step 2: Test connectivity
    console.print(Rule("[dim]Step 1 — Connectivity Check[/]"))
    with Status("[cyan]Pinging Binance Testnet...[/]", console=console):
        try:
            client = BinanceClient(api_key=api_key, api_secret=api_secret)
            ok = client.ping()
        except ValueError as exc:
            console.print(f"[bold red]Configuration error:[/] {exc}")
            sys.exit(1)

    if ok:
        console.print("[green]✔  Connected to Binance Futures Testnet[/]\n")
    else:
        console.print("[red]✘  Cannot reach Binance Testnet. Check your internet.[/]")
        sys.exit(1)

    # Step 3: Symbol
    console.print(Rule("[dim]Step 2 — Symbol[/]"))
    symbol = Prompt.ask(
        "  [bold yellow]Symbol[/] [dim](e.g. BTCUSDT, ETHUSDT)[/]",
        default="BTCUSDT",
    ).strip().upper()

    # Live price hint
    with Status(f"[cyan]Fetching current price for {symbol}...[/]", console=console):
        try:
            price_now = client.get_ticker_price(symbol)
            console.print(f"  [dim]Current market price: [bold white]${price_now:,.2f}[/][/]\n")
        except Exception:
            console.print("  [dim](Price not available)[/]\n")
            price_now = None

    # Step 4: Side
    console.print(Rule("[dim]Step 3 — Side[/]"))
    console.print("  [bold green]1[/] → BUY    [bold red]2[/] → SELL")
    side_choice = Prompt.ask("  Choose", choices=["1", "2", "BUY", "SELL", "buy", "sell"], default="1")
    side = "BUY" if side_choice in ("1", "BUY", "buy") else "SELL"
    console.print(f"  [dim]Selected: [bold {'green' if side == 'BUY' else 'red'}]{side}[/][/]\n")

    # Step 5: Order type
    console.print(Rule("[dim]Step 4 — Order Type[/]"))
    console.print("  [bold cyan]1[/] → MARKET      (immediate, any price)")
    console.print("  [bold cyan]2[/] → LIMIT        (execute at your price or better)")
    console.print("  [bold cyan]3[/] -> STOP         (stop-limit: triggers at stop price, fills at limit)  [dim]* Bonus[/]")
    type_choice = Prompt.ask("  Choose", choices=["1", "2", "3"], default="1")
    type_map    = {"1": "MARKET", "2": "LIMIT", "3": "STOP"}
    order_type  = type_map[type_choice]
    console.print(f"  [dim]Selected: [bold cyan]{order_type}[/][/]\n")

    # Step 6: Quantity
    console.print(Rule("[dim]Step 5 — Quantity[/]"))
    quantity_str = Prompt.ask(
        "  [bold yellow]Quantity[/] [dim](e.g. 0.001 for BTC)[/]",
        default="0.001",
    )

    # Step 7: Price / Stop price (conditional)
    price_str      = None
    stop_price_str = None

    if order_type == "LIMIT":
        console.print(Rule("[dim]Step 6 — Limit Price[/]"))
        hint = f" [dim](current: ${price_now:,.2f})[/]" if price_now else ""
        price_str = Prompt.ask(f"  [bold yellow]Limit Price[/]{hint}")

    elif order_type == "STOP":
        console.print(Rule("[dim]Step 6 -- Stop Price (trigger)[/]"))
        hint = " [dim](current: $" + f"{price_now:,.2f})[/]" if price_now else ""
        stop_price_str = Prompt.ask(f"  [bold yellow]Stop Price[/]{hint}")
        console.print(Rule("[dim]Step 7 -- Limit Price (fill at)[/]"))
        price_str = Prompt.ask("  [bold yellow]Limit Price[/] [dim](must be <= stop for SELL, >= stop for BUY)[/]")

    # Step 8: Validate
    console.print()
    console.print(Rule("[dim]Validation[/]"))
    try:
        validated = validate_order_params(
            symbol=symbol,
            side=side,
            order_type=order_type,
            quantity=quantity_str,
            price=price_str,
            stop_price=stop_price_str,
        )
        console.print("[green]✔  All inputs validated successfully.[/]\n")
    except ValueError as exc:
        console.print(f"[bold red]Validation Error:[/] {exc}")
        logger.error("Validation error: %s", exc)
        sys.exit(1)

    # Step 9: Summary & confirm
    print_order_summary(
        validated.symbol,
        validated.side,
        validated.order_type,
        validated.quantity,
        validated.price,
        validated.stop_price,
    )

    if not Confirm.ask("[bold yellow]Confirm and place this order?[/]", default=True):
        console.print("[dim]Order cancelled by user.[/]")
        logger.info("Order cancelled by user before submission.")
        sys.exit(0)

    # Step 10: Place order
    console.print()
    with Status("[cyan]Placing order on Binance Futures Testnet...[/]", console=console):
        result = place_order(client, validated)

    print_order_result(result)


# ─────────────────────────────────────────────────────────────────────────────
# CLI MODE
# ─────────────────────────────────────────────────────────────────────────────

def build_arg_parser() -> argparse.ArgumentParser:
    """Build and return the argument parser."""
    parser = argparse.ArgumentParser(
        prog="trading-bot",
        description=(
            "Binance Futures Testnet Trading Bot (USDT-M)\n"
            "Place MARKET, LIMIT, or STOP_MARKET orders from the command line.\n\n"
            "Run with no arguments to enter the interactive wizard."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.001\n"
            "  python cli.py --symbol ETHUSDT --side SELL --type LIMIT --quantity 0.01 --price 3500\n"
            "  python cli.py --symbol BTCUSDT --side SELL --type STOP_MARKET --quantity 0.001 --stop-price 60000\n"
        ),
    )

    parser.add_argument("--symbol",     required=True,  help="Trading pair (e.g. BTCUSDT)")
    parser.add_argument("--side",       required=True,  choices=["BUY", "SELL", "buy", "sell"],
                        help="Order side: BUY or SELL")
    parser.add_argument("--type",       required=True,
                        choices=["MARKET", "LIMIT", "STOP",
                                 "market", "limit", "stop"],
                        dest="order_type", metavar="TYPE",
                        help="Order type: MARKET | LIMIT | STOP_MARKET")
    parser.add_argument("--quantity",   required=True,  type=float, help="Order quantity")
    parser.add_argument("--price",      required=False, type=float, help="Limit price (LIMIT only)")
    parser.add_argument("--stop-price", required=False, type=float, dest="stop_price",
                        help="Stop trigger price (STOP_MARKET only)")
    parser.add_argument("--log-level",  default="INFO",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="Logging verbosity (default: INFO)")

    return parser


def cli_mode(args: argparse.Namespace, logger) -> None:
    """Execute a single order from parsed CLI arguments."""
    print_banner()

    # Validate inputs
    try:
        validated = validate_order_params(
            symbol=args.symbol,
            side=args.side.upper(),
            order_type=args.order_type.upper(),
            quantity=args.quantity,
            price=args.price,
            stop_price=args.stop_price,
        )
    except ValueError as exc:
        console.print(f"\n[bold red]❌  Validation Error:[/] {exc}\n")
        logger.error("Validation error: %s", exc)
        sys.exit(1)

    # Show summary
    print_order_summary(
        validated.symbol,
        validated.side,
        validated.order_type,
        validated.quantity,
        validated.price,
        validated.stop_price,
    )

    # Init client
    try:
        client = BinanceClient()
    except ValueError as exc:
        console.print(f"[bold red]Configuration Error:[/] {exc}")
        logger.error("Client init failed: %s", exc)
        sys.exit(1)

    # Place order
    with Status("[cyan]Placing order on Binance Futures Testnet...[/]", console=console):
        result = place_order(client, validated)

    print_order_result(result)
    sys.exit(0 if result.success else 1)


# ─────────────────────────────────────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────────────────────────────────────

def main() -> None:
    """
    Main entry point.

    - If arguments are provided → CLI mode (non-interactive, scriptable)
    - If no arguments are provided → Interactive wizard mode
    """
    # If no args, run interactive mode (before argparse, which would error)
    if len(sys.argv) == 1:
        log_level = os.getenv("LOG_LEVEL", "INFO")
        logger    = setup_logging(log_level)
        interactive_mode(logger)
        return

    parser = build_arg_parser()
    args   = parser.parse_args()
    logger = setup_logging(args.log_level)
    cli_mode(args, logger)


if __name__ == "__main__":
    main()
