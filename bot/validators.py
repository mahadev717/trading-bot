"""
validators.py
=============
Input validation for all order parameters.

Each validator raises a ValueError with a clear, human-readable message
so the CLI layer can display exactly what went wrong to the user.
"""

import re
from dataclasses import dataclass
from typing import Optional

from .logging_config import get_logger

logger = get_logger("validators")

# ── Allowed values ────────────────────────────────────────────────────────────
VALID_SIDES      = {"BUY", "SELL"}
VALID_ORDER_TYPES = {"MARKET", "LIMIT", "STOP"}
SYMBOL_PATTERN   = re.compile(r"^[A-Z]{2,10}USDT$")   # e.g. BTCUSDT, ETHUSDT


# ── Result container ─────────────────────────────────────────────────────────
@dataclass
class OrderParams:
    """
    Validated and normalised order parameters, ready to send to the API.
    """
    symbol:     str
    side:       str
    order_type: str
    quantity:   float
    price:      Optional[float] = None        # required for LIMIT
    stop_price: Optional[float] = None        # required for STOP_MARKET


# ── Individual field validators ───────────────────────────────────────────────

def validate_symbol(symbol: str) -> str:
    """
    Validate trading symbol.

    Rules:
        - Must be a non-empty string
        - Uppercase alphanumeric characters only
        - Must end with 'USDT' (USDT-M Futures)
        - Length: 5-13 characters total

    Examples:
        OK  -> BTCUSDT, ETHUSDT, SOLUSDT, BNBUSDT
        BAD -> btcusdt, BTC-USDT, BTC_USDT, BITCOIN
    """
    if not symbol or not isinstance(symbol, str):
        raise ValueError("Symbol cannot be empty.")

    symbol = symbol.strip().upper()

    if not SYMBOL_PATTERN.match(symbol):
        raise ValueError(
            f"Invalid symbol '{symbol}'. "
            "Symbol must be uppercase and end with 'USDT' (e.g. BTCUSDT, ETHUSDT)."
        )

    logger.debug("Symbol validated: %s", symbol)
    return symbol


def validate_side(side: str) -> str:
    """
    Validate order side.

    Allowed values: BUY | SELL
    """
    if not side or not isinstance(side, str):
        raise ValueError("Side cannot be empty.")

    side = side.strip().upper()

    if side not in VALID_SIDES:
        raise ValueError(
            f"Invalid side '{side}'. Must be one of: {', '.join(sorted(VALID_SIDES))}."
        )

    logger.debug("Side validated: %s", side)
    return side


def validate_order_type(order_type: str) -> str:
    """
    Validate order type.

    Allowed values: MARKET | LIMIT | STOP_MARKET
    """
    if not order_type or not isinstance(order_type, str):
        raise ValueError("Order type cannot be empty.")

    order_type = order_type.strip().upper()

    if order_type not in VALID_ORDER_TYPES:
        raise ValueError(
            f"Invalid order type '{order_type}'. "
            f"Must be one of: {', '.join(sorted(VALID_ORDER_TYPES))}."
        )

    logger.debug("Order type validated: %s", order_type)
    return order_type


def validate_quantity(quantity) -> float:
    """
    Validate order quantity.

    Rules:
        - Must be a positive number
        - Maximum 8 decimal places
        - Cannot be zero
    """
    try:
        qty = float(quantity)
    except (TypeError, ValueError):
        raise ValueError(f"Invalid quantity '{quantity}'. Must be a positive number (e.g. 0.001).")

    if qty <= 0:
        raise ValueError(f"Quantity must be greater than zero. Got: {qty}")

    # Round to 8 decimal places (Binance standard)
    qty = round(qty, 8)

    logger.debug("Quantity validated: %s", qty)
    return qty


def validate_price(price, field_name: str = "price") -> float:
    """
    Validate a price field (used for both 'price' and 'stop_price').

    Rules:
        - Must be a positive number
        - Cannot be zero or negative
    """
    try:
        p = float(price)
    except (TypeError, ValueError):
        raise ValueError(
            f"Invalid {field_name} '{price}'. Must be a positive number (e.g. 65000.50)."
        )

    if p <= 0:
        raise ValueError(f"{field_name.capitalize()} must be greater than zero. Got: {p}")

    p = round(p, 8)
    logger.debug("%s validated: %s", field_name, p)
    return p


# ── Master validator ──────────────────────────────────────────────────────────

def validate_order_params(
    symbol:     str,
    side:       str,
    order_type: str,
    quantity,
    price=None,
    stop_price=None,
) -> OrderParams:
    """
    Run all validators and return a clean OrderParams dataclass.

    Cross-field rules:
        - LIMIT orders MUST have a price
        - STOP_MARKET orders MUST have a stop_price
        - MARKET orders must NOT have price (will warn, not error)

    Returns:
        OrderParams: Fully validated, normalised order parameters.

    Raises:
        ValueError: If any field fails validation.
    """
    logger.info("Validating order parameters...")

    sym  = validate_symbol(symbol)
    sd   = validate_side(side)
    otype = validate_order_type(order_type)
    qty  = validate_quantity(quantity)

    validated_price      = None
    validated_stop_price = None

    if otype == "LIMIT":
        if price is None:
            raise ValueError("Price is REQUIRED for LIMIT orders.")
        validated_price = validate_price(price, "price")

    elif otype == "STOP":
        if stop_price is None:
            raise ValueError("Stop price is REQUIRED for STOP (Stop-Limit) orders.")
        if price is None:
            raise ValueError("Limit price is REQUIRED for STOP (Stop-Limit) orders.")
        validated_stop_price = validate_price(stop_price, "stop_price")
        validated_price      = validate_price(price, "price")

    elif otype == "MARKET" and price is not None:
        logger.warning(
            "Price '%s' was provided for a MARKET order — it will be ignored.", price
        )

    params = OrderParams(
        symbol=sym,
        side=sd,
        order_type=otype,
        quantity=qty,
        price=validated_price,
        stop_price=validated_stop_price,
    )

    logger.info(
        "Validation passed | %s %s %s qty=%s price=%s stop=%s",
        sym, sd, otype, qty, validated_price, validated_stop_price,
    )
    return params
