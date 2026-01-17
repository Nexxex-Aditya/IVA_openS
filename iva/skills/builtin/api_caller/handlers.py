from __future__ import annotations

import base64
import json
import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)

try:
    import httpx
    HTTPX_AVAILABLE = True
except ImportError:
    HTTPX_AVAILABLE = False
    logger.warning("httpx not available - install with: pip install httpx")

DEFAULT_HEADERS = {
    "User-Agent": "IVA/1.0",
    "Accept": "application/json",
}

def prepare_auth_header(
    auth_type: Optional[str],
    auth_value: Optional[str]
) -> dict[str, str]:
    if not auth_type or not auth_value:
        return {}
    
    auth_type = auth_type.lower()
    
    if auth_type == "bearer":
        return {"Authorization": f"Bearer {auth_value}"}
    elif auth_type == "basic":
        encoded = base64.b64encode(auth_value.encode()).decode()
        return {"Authorization": f"Basic {encoded}"}
    elif auth_type == "api_key":
        return {"X-API-Key": auth_value}
    
    return {}

async def api_request(
    url: str,
    method: str = "GET",
    headers: Optional[dict[str, str]] = None,
    body: Optional[dict[str, Any]] = None,
    params: Optional[dict[str, str]] = None,
    auth_type: Optional[str] = None,
    auth_value: Optional[str] = None,
    timeout: int = 30,
    **kwargs
) -> dict[str, Any]:
    if not HTTPX_AVAILABLE:
        return {
            "success": False,
            "error": "httpx is required. Install with: pip install httpx"
        }
    
    if not url:
        return {
            "success": False,
            "error": "No URL provided"
        }
    
    request_headers = DEFAULT_HEADERS.copy()
    
    auth_headers = prepare_auth_header(auth_type, auth_value)
    request_headers.update(auth_headers)
    
    if headers:
        request_headers.update(headers)
    
    if body:
        request_headers["Content-Type"] = "application/json"
    
    method = method.upper()
    
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.request(
                method=method,
                url=url,
                headers=request_headers,
                params=params,
                json=body if body else None
            )
            
            try:
                data = response.json()
            except json.JSONDecodeError:
                data = response.text
            
            return {
                "success": 200 <= response.status_code < 300,
                "status_code": response.status_code,
                "data": data,
                "headers": dict(response.headers),
                "url": str(response.url)
            }
            
    except httpx.TimeoutException:
        return {
            "success": False,
            "error": f"Request timed out after {timeout} seconds"
        }
    except httpx.ConnectError:
        return {
            "success": False,
            "error": f"Failed to connect to {url}"
        }
    except Exception as e:
        return {
            "success": False,
            "error": f"Request failed: {str(e)}"
        }

async def get(url: str, **kwargs) -> dict[str, Any]:
    return await api_request(url=url, method="GET", **kwargs)

async def post(url: str, body: dict, **kwargs) -> dict[str, Any]:
    return await api_request(url=url, method="POST", body=body, **kwargs)

async def put(url: str, body: dict, **kwargs) -> dict[str, Any]:
    return await api_request(url=url, method="PUT", body=body, **kwargs)

async def delete(url: str, **kwargs) -> dict[str, Any]:
    return await api_request(url=url, method="DELETE", **kwargs)

async def call_webhook(url: str, data: dict) -> dict[str, Any]:
    return await api_request(
        url=url,
        method="POST",
        body=data
    )

async def fetch_json(url: str, headers: Optional[dict] = None) -> dict[str, Any]:
    result = await api_request(url=url, method="GET", headers=headers)
    
    if result["success"] and isinstance(result.get("data"), dict):
        return result
    
    return result