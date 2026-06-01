"""
client.py
=========
Binance Futures Testnet REST API Client.

Handles:
    - HMAC-SHA256 request signing (Binance SIGNED endpoint security)
    - Server-time synchronisation (avoids timestamp window errors)
    - HTTP request execution with full error handling
    - Clean request/response logging (secrets automatically masked)

Base URL: https://testnet.binancefuture.com
Docs    : https://binance-docs.github.io/apidocs/futures/en/
"""

import hashlib
import hmac
import os
import time
import urllib.parse
from typing import Any, Optional

import requests
from dotenv import load_dotenv

from .logging_config import get_logger

# Load .env file if present (so users can store keys there)
load_dotenv()

logger = get_logger("client")

# ── Constants ─────────────────────────────────────────────────────────────────
DEFAULT_BASE_URL  = "https://testnet.binancefuture.com"
RECV_WINDOW       = 5000          # milliseconds — how long Binance accepts the request
REQUEST_TIMEOUT   = 10            # seconds for HTTP connect + read


class BinanceAPIError(Exception):
    """
    Raised when Binance returns an API-level error response.

    Attributes:
        code    : Binance error code (int), e.g. -1121
        message : Human-readable error from Binance
        status  : HTTP status code
    """
    def __init__(self, code: int, message: str, status: int = 400):
        self.code    = code
        self.message = message
        self.status  = status
        super().__init__(f"[BinanceAPIError {code}] {message}")


class BinanceClient:
    """
    Lightweight signed REST client for the Binance Futures Testnet (USDT-M).

    Usage:
        client = BinanceClient()                 # reads keys from env / .env
        client = BinanceClient(api_key, secret)  # explicit keys

    All signed requests:
        1. Build parameter dict
        2. Append timestamp + recvWindow
        3. Create HMAC-SHA256 signature from the query string
        4. Append signature to params
        5. Send with X-MBX-APIKEY header
    """

    def __init__(
        self,
        api_key:    Optional[str] = None,
        api_secret: Optional[str] = None,
        base_url:   Optional[str] = None,
    ):
        self.api_key    = api_key    or os.getenv("BINANCE_API_KEY",    "")
        self.api_secret = api_secret or os.getenv("BINANCE_API_SECRET", "")
        self.base_url   = (base_url  or os.getenv("BINANCE_BASE_URL", DEFAULT_BASE_URL)).rstrip("/")

        if not self.api_key or not self.api_secret:
            raise ValueError(
                "API key and secret are required.\n"
                "Set BINANCE_API_KEY and BINANCE_API_SECRET in your .env file\n"
                "or export them as environment variables."
            )

        self._session      = requests.Session()
        self._time_offset  = 0          # ms offset between local clock and Binance server
        self._sync_time()               # synchronise clocks on startup

        logger.info("BinanceClient initialised | base_url=%s", self.base_url)

    # ── Clock synchronisation ────────────────────────────────────────────────

    def _sync_time(self) -> None:
        """
        Fetch Binance server time and compute the offset between
        local system clock and the server. Stored in self._time_offset (ms).

        This prevents the dreaded:
            -1021: Timestamp for this request is outside of the recvWindow.
        """
        try:
            url  = f"{self.base_url}/fapi/v1/time"
            resp = self._session.get(url, timeout=REQUEST_TIMEOUT)
            resp.raise_for_status()
            server_time    = resp.json()["serverTime"]   # ms
            local_time     = int(time.time() * 1000)     # ms
            self._time_offset = server_time - local_time
            logger.debug("Clock sync | server=%s local=%s offset=%s ms",
                         server_time, local_time, self._time_offset)
        except Exception as exc:
            logger.warning("Clock sync failed (%s) — using local time.", exc)
            self._time_offset = 0

    def _get_timestamp(self) -> int:
        """Return current time in milliseconds, adjusted for server offset."""
        return int(time.time() * 1000) + self._time_offset

    # ── Signing ──────────────────────────────────────────────────────────────

    def _sign(self, params: dict) -> str:
        """
        Create HMAC-SHA256 signature from URL-encoded parameter string.

        Args:
            params: Dictionary of request parameters (without signature)

        Returns:
            Hex-encoded HMAC-SHA256 signature string
        """
        query_string = urllib.parse.urlencode(params)
        signature    = hmac.new(
            self.api_secret.encode("utf-8"),
            query_string.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        logger.debug("Signing query string (length=%d)", len(query_string))
        return signature

    # ── HTTP helpers ──────────────────────────────────────────────────────────

    def _headers(self) -> dict:
        """Return request headers with the API key."""
        return {"X-MBX-APIKEY": self.api_key}

    def _handle_response(self, response: requests.Response) -> dict:
        """
        Parse response JSON and raise BinanceAPIError for API-level errors.

        Args:
            response: requests.Response object

        Returns:
            Parsed JSON body as a dict

        Raises:
            BinanceAPIError: If Binance returns an error code in the body
        """
        logger.debug("HTTP %s  %s", response.status_code, response.url)

        try:
            data = response.json()
        except ValueError:
            logger.error("Non-JSON response body: %s", response.text[:500])
            response.raise_for_status()
            return {}

        if isinstance(data, dict) and "code" in data and data["code"] != 200:
            # Binance error bodies look like: {"code": -1121, "msg": "Invalid symbol"}
            raise BinanceAPIError(
                code=data.get("code", -1),
                message=data.get("msg", "Unknown error"),
                status=response.status_code,
            )

        logger.debug("Response body: %s", data)
        return data

    def _get(self, endpoint: str, params: Optional[dict] = None) -> dict:
        """
        Execute an unsigned GET request.

        Used for public endpoints like /fapi/v1/time and /fapi/v1/ticker/price.
        """
        url = f"{self.base_url}{endpoint}"
        logger.info("GET %s | params=%s", endpoint, params)
        try:
            resp = self._session.get(url, params=params, timeout=REQUEST_TIMEOUT)
            return self._handle_response(resp)
        except BinanceAPIError:
            raise
        except requests.exceptions.ConnectionError as exc:
            logger.error("Connection error: %s", exc)
            raise ConnectionError(
                f"Cannot reach Binance Testnet ({self.base_url}). "
                "Check your internet connection."
            ) from exc
        except requests.exceptions.Timeout:
            logger.error("Request timed out: GET %s", endpoint)
            raise TimeoutError(f"Request to {endpoint} timed out after {REQUEST_TIMEOUT}s.")
        except requests.exceptions.RequestException as exc:
            logger.error("Request failed: %s", exc)
            raise

    def _post_signed(self, endpoint: str, params: dict) -> dict:
        """
        Execute a signed POST request.

        Used for trading endpoints like /fapi/v1/order that require:
            - timestamp
            - recvWindow
            - HMAC-SHA256 signature
            - X-MBX-APIKEY header
        """
        # Attach timestamp + recvWindow, then sign
        params["timestamp"]  = self._get_timestamp()
        params["recvWindow"] = RECV_WINDOW
        params["signature"]  = self._sign(params)

        url = f"{self.base_url}{endpoint}"
        logger.info("POST (signed) %s | params=%s", endpoint, params)

        try:
            resp = self._session.post(
                url,
                params=params,          # Binance prefers query-string params for futures
                headers=self._headers(),
                timeout=REQUEST_TIMEOUT,
            )
            return self._handle_response(resp)
        except BinanceAPIError:
            raise
        except requests.exceptions.ConnectionError as exc:
            logger.error("Connection error: %s", exc)
            raise ConnectionError(
                f"Cannot reach Binance Testnet ({self.base_url}). "
                "Check your internet connection."
            ) from exc
        except requests.exceptions.Timeout:
            logger.error("Request timed out: POST %s", endpoint)
            raise TimeoutError(f"Request to {endpoint} timed out after {REQUEST_TIMEOUT}s.")
        except requests.exceptions.RequestException as exc:
            logger.error("Request failed: %s", exc)
            raise

    # ── Public API methods ────────────────────────────────────────────────────

    def get_server_time(self) -> int:
        """
        Fetch the current Binance server time.

        Returns:
            Server timestamp in milliseconds.
        """
        data = self._get("/fapi/v1/time")
        return data["serverTime"]

    def get_ticker_price(self, symbol: str) -> float:
        """
        Fetch the latest mark/last price for a symbol.

        Args:
            symbol: Trading pair, e.g. 'BTCUSDT'

        Returns:
            Current price as a float.
        """
        data = self._get("/fapi/v1/ticker/price", params={"symbol": symbol})
        price = float(data["price"])
        logger.info("Ticker price | %s = %s", symbol, price)
        return price

    def place_order(self, params: dict) -> dict:
        """
        Place a MARKET or LIMIT order on Binance Futures Testnet.

        Args:
            params: Order parameter dict (symbol, side, type, quantity, etc.)
                    Do NOT include timestamp/signature — those are added automatically.

        Returns:
            Raw Binance API response dict.

        Raises:
            BinanceAPIError: For API-level rejections.
            ConnectionError: For network failures.
        """
        logger.info("Placing order | %s", params)
        response = self._post_signed("/fapi/v1/order", params)
        logger.info("Order placed successfully | orderId=%s status=%s",
                    response.get("orderId"), response.get("status"))
        return response

    def place_stop_order(self, params: dict) -> dict:
        """
        Place a STOP (Stop-Limit) conditional order via the Binance Futures
        Algo Order endpoint (/fapi/v1/order/algo/conditional).

        The Binance Futures Testnet routes all conditional order types
        (STOP, STOP_MARKET, TAKE_PROFIT etc.) through this algo endpoint.

        Expected params keys:
            symbol, side, strategyType, totalQty, stopPrice, price, timeInForce
        """
        logger.info("Placing STOP algo order | %s", params)
        response = self._post_signed("/fapi/v1/order/algo/conditional", params)
        logger.info("STOP order response | %s", response)
        return response

    def ping(self) -> bool:
        """
        Test connectivity to Binance Testnet.

        Returns:
            True if server responded, False otherwise.
        """
        try:
            self._get("/fapi/v1/ping")
            logger.info("Ping successful | %s", self.base_url)
            return True
        except Exception as exc:
            logger.error("Ping failed: %s", exc)
            return False
