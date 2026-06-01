"""
orders.py
=========
Order placement orchestration layer.

Translates validated OrderParams into the exact API payload that
Binance expects, calls the client, and returns a clean OrderResult.

Supported order types:
    MARKET  - Execute immediately at the best available price
    LIMIT   - Execute at a specific price (or better)
    STOP    - Stop-Limit: triggers at stopPrice, fills as limit at price (Bonus)
              Uses Binance Futures Algo Order endpoint which testnet requires
              for all conditional order types.
"""

from dataclasses import dataclass, field
from typing import Optional

from .client    import BinanceClient, BinanceAPIError
from .validators import OrderParams
from .logging_config import get_logger

logger = get_logger("orders")


@dataclass
class OrderResult:
    """
    Clean representation of a Binance order response.
    Only the fields that matter for display are captured here.
    """
    success:       bool
    order_id:      Optional[int]  = None
    symbol:        Optional[str]  = None
    side:          Optional[str]  = None
    order_type:    Optional[str]  = None
    status:        Optional[str]  = None
    orig_qty:      Optional[str]  = None
    executed_qty:  Optional[str]  = None
    avg_price:     Optional[str]  = None
    price:         Optional[str]  = None
    stop_price:    Optional[str]  = None
    time_in_force: Optional[str]  = None
    raw:           dict           = field(default_factory=dict)
    error_code:    Optional[int]  = None
    error_msg:     Optional[str]  = None


def _build_regular_payload(params: OrderParams) -> dict:
    """
    Build payload for MARKET or LIMIT orders (/fapi/v1/order endpoint).
    """
    payload: dict = {
        "symbol":   params.symbol,
        "side":     params.side,
        "type":     params.order_type,
        "quantity": str(params.quantity),
    }
    if params.order_type == "LIMIT":
        payload["price"]       = str(params.price)
        payload["timeInForce"] = "GTC"
    logger.debug("Built regular payload: %s", payload)
    return payload


def _build_stop_payload(params: OrderParams) -> dict:
    """
    Build payload for STOP (Stop-Limit) orders.
    Uses the Binance Futures Algo Conditional endpoint field names:
        strategyType instead of type
        totalQty     instead of quantity
    """
    payload: dict = {
        "symbol":       params.symbol,
        "side":         params.side,
        "strategyType": "STOP",
        "totalQty":     str(params.quantity),
        "stopPrice":    str(params.stop_price),
        "price":        str(params.price),
        "timeInForce":  "GTC",
    }
    logger.debug("Built STOP algo payload: %s", payload)
    return payload


def _parse_response(raw: dict) -> OrderResult:
    """
    Parse the raw Binance response dict into a clean OrderResult.
    Handles both regular order and algo order response shapes.
    """
    # Algo order responses use strategyId instead of orderId
    order_id = raw.get("orderId") or raw.get("strategyId")
    status   = raw.get("status")  or raw.get("opCode") or "SUBMITTED"
    otype    = raw.get("type")    or raw.get("strategyType")

    return OrderResult(
        success      = True,
        order_id     = order_id,
        symbol       = raw.get("symbol"),
        side         = raw.get("side"),
        order_type   = otype,
        status       = status,
        orig_qty     = raw.get("origQty")     or raw.get("totalQty"),
        executed_qty = raw.get("executedQty") or "0",
        avg_price    = raw.get("avgPrice"),
        price        = raw.get("price"),
        stop_price   = raw.get("stopPrice"),
        time_in_force= raw.get("timeInForce"),
        raw          = raw,
    )


def place_order(client: BinanceClient, params: OrderParams) -> OrderResult:
    """
    Main entry point for placing any order type.

    Routes:
        MARKET / LIMIT  -> client.place_order()      (/fapi/v1/order)
        STOP            -> client.place_stop_order()  (/fapi/v1/order/algo/conditional)

    Args:
        client : Authenticated BinanceClient instance.
        params : Validated OrderParams from the validator layer.

    Returns:
        OrderResult: Structured result (success=True or success=False with error info).
    """
    logger.info(
        "Sending %s %s order | symbol=%s qty=%s price=%s stop=%s",
        params.side, params.order_type,
        params.symbol, params.quantity,
        params.price, params.stop_price,
    )

    try:
        if params.order_type == "STOP":
            payload = _build_stop_payload(params)
            raw     = client.place_stop_order(payload)
        else:
            payload = _build_regular_payload(params)
            raw     = client.place_order(payload)

        result = _parse_response(raw)
        logger.info(
            "Order SUCCESS | orderId=%s status=%s executedQty=%s avgPrice=%s",
            result.order_id, result.status,
            result.executed_qty, result.avg_price,
        )
        return result

    except BinanceAPIError as exc:
        logger.error(
            "Order FAILED (BinanceAPIError) | code=%s msg=%s",
            exc.code, exc.message,
        )
        return OrderResult(
            success    = False,
            error_code = exc.code,
            error_msg  = exc.message,
        )

    except (ConnectionError, TimeoutError) as exc:
        logger.error("Order FAILED (Network) | %s", exc)
        return OrderResult(
            success    = False,
            error_code = -9999,
            error_msg  = str(exc),
        )

    except Exception as exc:
        logger.exception("Order FAILED (Unexpected) | %s", exc)
        return OrderResult(
            success    = False,
            error_code = -1,
            error_msg  = f"Unexpected error: {exc}",
        )
