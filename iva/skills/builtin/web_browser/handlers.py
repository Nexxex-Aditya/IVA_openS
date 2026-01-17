from __future__ import annotations

import logging
import re
from typing import Any, Optional
from urllib.parse import urljoin, urlparse, quote_plus

logger = logging.getLogger(__name__)

try:
    import httpx
    HTTPX_AVAILABLE = True
except ImportError:
    HTTPX_AVAILABLE = False
    logger.warning("httpx not available - install with: pip install httpx")

try:
    from bs4 import BeautifulSoup
    BS4_AVAILABLE = True
except ImportError:
    BS4_AVAILABLE = False
    logger.warning("beautifulsoup4 not available - install with: pip install beautifulsoup4")

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Accept-Encoding": "gzip, deflate",
    "DNT": "1",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
}

async def fetch_page(url: str, timeout: int = 30) -> tuple[str, int, dict]:
    if not HTTPX_AVAILABLE:
        raise ImportError("httpx is required for web browsing")
    
    async with httpx.AsyncClient(
        headers=DEFAULT_HEADERS,
        follow_redirects=True,
        timeout=timeout
    ) as client:
        response = await client.get(url)
        return response.text, response.status_code, dict(response.headers)

def parse_html(html: str) -> BeautifulSoup:
    if not BS4_AVAILABLE:
        raise ImportError("beautifulsoup4 is required for HTML parsing")
    return BeautifulSoup(html, 'html.parser')

def clean_text(text: str) -> str:
    text = re.sub(r'\s+', ' ', text)
    text = text.strip()
    return text

async def browser_action(
    action: str,
    url: Optional[str] = None,
    search_query: Optional[str] = None,
    selector: Optional[str] = None,
    wait_seconds: int = 3,
    **kwargs
) -> dict[str, Any]:
    try:
        if action == "search":
            return await web_search(search_query)
        elif action == "navigate":
            return await navigate_to(url)
        elif action == "extract_text":
            return await extract_text(url, selector)
        elif action == "extract_links":
            return await extract_links(url)
        elif action == "get_title":
            return await get_page_title(url)
        elif action == "screenshot":
            return await take_screenshot(url)
        else:
            return {
                "success": False,
                "error": f"Unknown action: {action}"
            }
    except Exception as e:
        logger.exception(f"Browser action failed: {action}")
        return {
            "success": False,
            "error": str(e)
        }

async def web_search(query: str) -> dict[str, Any]:
    if not query:
        return {"success": False, "error": "No search query provided"}
    
    search_url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
    
    try:
        html, status, _ = await fetch_page(search_url)
        
        if status != 200:
            return {"success": False, "error": f"Search failed with status {status}"}
        
        soup = parse_html(html)
        
        results = []
        for result in soup.select(".result"):
            title_elem = result.select_one(".result__title")
            link_elem = result.select_one(".result__url")
            snippet_elem = result.select_one(".result__snippet")
            
            if title_elem:
                title = clean_text(title_elem.get_text())
                link = ""
                if link_elem:
                    link = clean_text(link_elem.get_text())
                snippet = ""
                if snippet_elem:
                    snippet = clean_text(snippet_elem.get_text())
                
                results.append({
                    "title": title,
                    "url": link,
                    "snippet": snippet
                })
        
        return {
            "success": True,
            "query": query,
            "result_count": len(results),
            "results": results[:10],
            "summary": f"Found {len(results)} results for '{query}'"
        }
        
    except Exception as e:
        return {"success": False, "error": f"Search failed: {str(e)}"}

async def navigate_to(url: str) -> dict[str, Any]:
    if not url:
        return {"success": False, "error": "No URL provided"}
    
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url
    
    try:
        html, status, headers = await fetch_page(url)
        
        if status != 200:
            return {
                "success": False,
                "error": f"Failed to load page: HTTP {status}",
                "status_code": status
            }
        
        soup = parse_html(html)
        
        title = ""
        title_tag = soup.find('title')
        if title_tag:
            title = clean_text(title_tag.get_text())
        
        description = ""
        meta_desc = soup.find('meta', attrs={'name': 'description'})
        if meta_desc:
            description = meta_desc.get('content', '')
        
        for element in soup(['script', 'style', 'nav', 'footer', 'header']):
            element.decompose()
        
        text = clean_text(soup.get_text())
        
        if len(text) > 5000:
            text = text[:5000] + "..."
        
        return {
            "success": True,
            "url": url,
            "title": title,
            "description": description,
            "content": text,
            "content_length": len(text)
        }
        
    except Exception as e:
        return {"success": False, "error": f"Navigation failed: {str(e)}"}

async def extract_text(url: str, selector: Optional[str] = None) -> dict[str, Any]:
    if not url:
        return {"success": False, "error": "No URL provided"}
    
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url
    
    try:
        html, status, _ = await fetch_page(url)
        
        if status != 200:
            return {"success": False, "error": f"Failed to load page: HTTP {status}"}
        
        soup = parse_html(html)
        
        if selector:
            elements = soup.select(selector)
            texts = [clean_text(el.get_text()) for el in elements]
            return {
                "success": True,
                "url": url,
                "selector": selector,
                "matches": len(texts),
                "content": texts
            }
        else:
            content_selectors = ['article', 'main', '.content', '#content', '.post', '.article']
            
            for sel in content_selectors:
                element = soup.select_one(sel)
                if element:
                    text = clean_text(element.get_text())
                    if len(text) > 100:
                        return {
                            "success": True,
                            "url": url,
                            "selector": sel,
                            "content": text[:5000] if len(text) > 5000 else text
                        }
            
            for element in soup(['script', 'style', 'nav', 'footer', 'header']):
                element.decompose()
            
            text = clean_text(soup.get_text())
            return {
                "success": True,
                "url": url,
                "content": text[:5000] if len(text) > 5000 else text
            }
            
    except Exception as e:
        return {"success": False, "error": f"Extraction failed: {str(e)}"}

async def extract_links(url: str) -> dict[str, Any]:
    if not url:
        return {"success": False, "error": "No URL provided"}
    
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url
    
    try:
        html, status, _ = await fetch_page(url)
        
        if status != 200:
            return {"success": False, "error": f"Failed to load page: HTTP {status}"}
        
        soup = parse_html(html)
        
        links = []
        seen_urls = set()
        
        for a_tag in soup.find_all('a', href=True):
            href = a_tag['href']
            text = clean_text(a_tag.get_text())
            
            absolute_url = urljoin(url, href)
            
            if absolute_url in seen_urls:
                continue
            if not absolute_url.startswith(('http://', 'https://')):
                continue
            
            seen_urls.add(absolute_url)
            links.append({
                "text": text[:100] if text else "(no text)",
                "url": absolute_url
            })
        
        return {
            "success": True,
            "url": url,
            "link_count": len(links),
            "links": links[:50]
        }
        
    except Exception as e:
        return {"success": False, "error": f"Link extraction failed: {str(e)}"}

async def get_page_title(url: str) -> dict[str, Any]:
    if not url:
        return {"success": False, "error": "No URL provided"}
    
    if not url.startswith(('http://', 'https://')):
        url = 'https://' + url
    
    try:
        html, status, _ = await fetch_page(url)
        
        if status != 200:
            return {"success": False, "error": f"Failed to load page: HTTP {status}"}
        
        soup = parse_html(html)
        
        title = ""
        title_tag = soup.find('title')
        if title_tag:
            title = clean_text(title_tag.get_text())
        
        return {
            "success": True,
            "url": url,
            "title": title
        }
        
    except Exception as e:
        return {"success": False, "error": f"Failed to get title: {str(e)}"}

async def take_screenshot(url: str) -> dict[str, Any]:
    return {
        "success": False,
        "error": "Screenshot requires Playwright. Install with: pip install playwright && playwright install",
        "suggestion": "Use 'extract_text' or 'navigate' actions instead"
    }

async def search(query: str) -> dict[str, Any]:
    return await web_search(query)

async def read_webpage(url: str) -> dict[str, Any]:
    return await navigate_to(url)

async def find_links(url: str) -> dict[str, Any]:
    return await extract_links(url)