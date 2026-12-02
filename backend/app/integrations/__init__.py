"""
integrations/__init__.py – Platform Integration Registry
=========================================================
Central registry of all platform clients.
Dispatching karna easy ho jaata hai:
  client = get_client("codeforces")
  result = client.get_user_info("tourist")
"""

from app.integrations.codeforces import cf_client, CodeforcesClient
from app.integrations.leetcode import lc_client, LeetCodeClient
from app.integrations.codechef import cc_client, CodeChefClient
from app.integrations.base import PlatformResult

# Slug → client instance mapping
_REGISTRY = {
    "codeforces": cf_client,
    "leetcode": lc_client,
    "codechef": cc_client,
}

SUPPORTED_PLATFORMS = list(_REGISTRY.keys())


def get_client(platform_slug: str):
    """
    Platform slug se client instance lo.
    
    Usage:
      client = get_client("codeforces")
      result = client.get_user_info("tourist")
    
    Returns None if platform not supported.
    """
    return _REGISTRY.get(platform_slug.lower())


__all__ = [
    "cf_client", "CodeforcesClient",
    "lc_client", "LeetCodeClient",
    "cc_client", "CodeChefClient",
    "PlatformResult",
    "get_client",
    "SUPPORTED_PLATFORMS",
]
