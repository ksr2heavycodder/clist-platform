"""
integrations/base.py – Base Integration Client
===============================================
Saari platform integrations ek common base class se inherit karti hain.

Yeh file define karta hai:
  1. PlatformResult – typed return type (success ya error)
  2. BaseIntegration – shared HTTP client, rate limiter, timeout config
  3. RateLimiter – token-bucket style rate limiting

Kyun base class banate hain?
  - Code DRY rehta hai: timeout, retry, error handling ek jagah.
  - Naya platform add karna easy hota hai.
  - Testing mein mock banana easy hota hai.
"""

import time
import logging
from dataclasses import dataclass, field
from typing import Any, Optional
from datetime import datetime

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────
# TYPED RESULT – every integration method returns this
# ─────────────────────────────────────────────────────────────
@dataclass
class PlatformResult:
    """
    Har platform call ka result.
    
    success=True  → data field mein actual data hai
    success=False → error field mein error message hai
    
    Caller always check kare: if result.success: ...
    """
    success: bool
    data: Optional[dict] = None
    error: Optional[str] = None
    status_code: Optional[int] = None
    source: str = "api"          # "api" | "manual" | "csv"
    fetched_at: datetime = field(default_factory=datetime.utcnow)

    @classmethod
    def ok(cls, data: dict, source: str = "api") -> "PlatformResult":
        return cls(success=True, data=data, source=source)

    @classmethod
    def fail(cls, error: str, status_code: Optional[int] = None) -> "PlatformResult":
        return cls(success=False, error=error, status_code=status_code)


# ─────────────────────────────────────────────────────────────
# RATE LIMITER – token bucket
# ─────────────────────────────────────────────────────────────
class RateLimiter:
    """
    Simple rate limiter using time.sleep().
    
    Codeforces API rate limit ~1 request/2 seconds.
    min_interval_seconds=2.0 → ensure we wait at least 2s between calls.
    
    Token bucket algorithm kya hai?
      - Ek bucket hai tokens ka.
      - Har request ek token consume karta hai.
      - Tokens refill hote hain ek fixed rate pe.
      - Bucket empty → wait karo jab tak token available ho.
    
    Simplified version: sirf time-based wait.
    """
    def __init__(self, min_interval_seconds: float = 2.0):
        self.min_interval = min_interval_seconds
        self._last_call: float = 0.0

    def wait(self) -> None:
        """Call se pehle agar zaroorat ho toh wait karo."""
        now = time.monotonic()
        elapsed = now - self._last_call
        if elapsed < self.min_interval:
            sleep_time = self.min_interval - elapsed
            logger.debug(f"Rate limiter: sleeping {sleep_time:.2f}s")
            time.sleep(sleep_time)
        self._last_call = time.monotonic()


# ─────────────────────────────────────────────────────────────
# BASE INTEGRATION CLIENT
# ─────────────────────────────────────────────────────────────
class BaseIntegration:
    """
    Shared base for all platform API clients.
    
    Features:
      - Automatic retry on network errors (3 retries, exponential backoff)
      - Configurable timeout (default 10s)
      - Rate limiting
      - Structured logging
    
    Subclasses sirf API-specific logic likhein.
    HTTP plumbing yahan handle hota hai.
    """

    PLATFORM_SLUG: str = "unknown"
    BASE_URL: str = ""
    TIMEOUT: int = 10          # seconds
    RATE_LIMIT_INTERVAL: float = 2.0

    def __init__(self):
        self.rate_limiter = RateLimiter(self.RATE_LIMIT_INTERVAL)
        self.session = self._build_session()

    def _build_session(self) -> requests.Session:
        """
        Requests session banao with retry logic.
        
        Retry strategy:
          - 3 retries on connection/server errors
          - Exponential backoff: 1s, 2s, 4s
          - Retry on 429 (Too Many Requests), 500, 502, 503, 504
        """
        session = requests.Session()
        retry = Retry(
            total=3,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET", "POST"],
        )
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        session.headers.update({
            "User-Agent": "CList-Platform/1.0 (Academic Project)",
            "Accept": "application/json",
        })
        return session

    def _get(self, url: str, params: Optional[dict] = None) -> PlatformResult:
        """
        Rate-limited, timeout-aware GET request.
        
        Always returns PlatformResult – never raises exceptions to caller.
        """
        self.rate_limiter.wait()
        try:
            logger.debug(f"[{self.PLATFORM_SLUG}] GET {url} params={params}")
            response = self.session.get(url, params=params, timeout=self.TIMEOUT)

            if response.status_code == 404:
                return PlatformResult.fail("User not found", status_code=404)
            if response.status_code == 429:
                return PlatformResult.fail("Rate limit exceeded", status_code=429)
            if response.status_code >= 500:
                return PlatformResult.fail(
                    f"Platform server error ({response.status_code})",
                    status_code=response.status_code,
                )

            response.raise_for_status()
            return PlatformResult.ok({"_raw_response": response, "_json": response.json()})

        except requests.Timeout:
            logger.warning(f"[{self.PLATFORM_SLUG}] Timeout: {url}")
            return PlatformResult.fail("Request timed out. Please try again.")
        except requests.ConnectionError:
            logger.warning(f"[{self.PLATFORM_SLUG}] Connection error: {url}")
            return PlatformResult.fail("Could not connect to platform API.")
        except requests.RequestException as e:
            logger.error(f"[{self.PLATFORM_SLUG}] Request error: {e}")
            return PlatformResult.fail(f"Request failed: {str(e)}")
        except Exception as e:
            logger.error(f"[{self.PLATFORM_SLUG}] Unexpected error: {e}", exc_info=True)
            return PlatformResult.fail(f"Unexpected error: {str(e)}")
