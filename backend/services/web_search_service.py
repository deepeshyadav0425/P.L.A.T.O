"""100% Free live web, Wikipedia, and arXiv academic paper search service."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any, Dict, List
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup

USER_AGENT = "PLATOStudentAssistant/1.0 (+https://github.com/plato-assistant)"


def should_trigger_web_search(query: str, explicit_web: bool = False) -> bool:
    """Detect whether a query needs real-time web or academic paper lookup."""
    if explicit_web:
        return True
    q = query.lower()
    patterns = (
        r"\blatest\b",
        r"\brecent\b",
        r"\bcurrent(?:ly)?\b",
        r"\btoday\b",
        r"\b202[5-9]\b",
        r"\bnews\b",
        r"\barxiv\b",
        r"\bresearch paper\b",
        r"\bwho won\b",
        r"\bprice of\b",
        r"\blatest version\b",
        r"\brelease date\b",
        r"\bamendment\b",
        r"\bweb search\b",
        r"\bfind papers?\b",
    )
    return any(re.search(pat, q) for pat in patterns)


def _search_duckduckgo(query: str, limit: int = 3) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    # Prefer duckduckgo_search library if installed
    try:
        from duckduckgo_search import DDGS  # type: ignore

        with DDGS() as ddgs:
            for item in ddgs.text(query, max_results=limit):
                results.append(
                    {
                        "type": "web",
                        "title": item.get("title") or "Web Result",
                        "snippet": item.get("body") or "",
                        "url": item.get("href") or "",
                        "confidence_pct": 82,
                    }
                )
        if results:
            return results
    except Exception:
        pass

    # Lightweight zero-key fallback via DuckDuckGo HTML lite endpoint
    try:
        resp = requests.get(
            f"https://html.duckduckgo.com/html/?q={quote_plus(query)}",
            headers={"User-Agent": USER_AGENT},
            timeout=6,
        )
        if resp.ok:
            soup = BeautifulSoup(resp.text, "html.parser")
            for block in soup.select(".result")[:limit]:
                a_tag = block.select_one(".result__a")
                snip_tag = block.select_one(".result__snippet")
                if not a_tag:
                    continue
                results.append(
                    {
                        "type": "web",
                        "title": a_tag.get_text(strip=True),
                        "snippet": snip_tag.get_text(strip=True) if snip_tag else "",
                        "url": a_tag.get("href", ""),
                        "confidence_pct": 78,
                    }
                )
    except Exception:
        pass

    return results


def _search_wikipedia(query: str, limit: int = 2) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    try:
        resp = requests.get(
            "https://en.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "list": "search",
                "srsearch": query,
                "srlimit": limit,
                "format": "json",
                "utf8": 1,
            },
            headers={"User-Agent": USER_AGENT},
            timeout=5,
        )
        if not resp.ok:
            return results
        items = resp.json().get("query", {}).get("search", [])
        for item in items:
            title = item.get("title", "")
            snippet = re.sub(r"<[^>]+>", "", item.get("snippet", ""))
            url = f"https://en.wikipedia.org/wiki/{quote_plus(title.replace(' ', '_'))}"
            results.append(
                {
                    "type": "wikipedia",
                    "title": f"Wikipedia: {title}",
                    "snippet": snippet,
                    "url": url,
                    "confidence_pct": 86,
                }
            )
    except Exception:
        pass
    return results


def _search_arxiv(query: str, limit: int = 2) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    try:
        resp = requests.get(
            "https://export.arxiv.org/api/query",
            params={
                "search_query": f"all:{query}",
                "start": 0,
                "max_results": limit,
            },
            headers={"User-Agent": USER_AGENT},
            timeout=6,
        )
        if not resp.ok:
            return results
        root = ET.fromstring(resp.text)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        for entry in root.findall("atom:entry", ns):
            title_el = entry.find("atom:title", ns)
            summary_el = entry.find("atom:summary", ns)
            id_el = entry.find("atom:id", ns)
            title = re.sub(r"\s+", " ", (title_el.text or "").strip()) if title_el is not None else "arXiv Paper"
            summary = re.sub(r"\s+", " ", (summary_el.text or "").strip()) if summary_el is not None else ""
            results.append(
                {
                    "type": "arxiv",
                    "title": f"arXiv: {title}",
                    "snippet": summary[:420],
                    "url": (id_el.text or "").strip() if id_el is not None else "",
                    "confidence_pct": 90,
                }
            )
    except Exception:
        pass
    return results


def search_live_sources(query: str, include_arxiv: bool = True) -> List[Dict[str, Any]]:
    """Aggregate free live web, Wikipedia, and arXiv results with deduplication."""
    aggregated: List[Dict[str, Any]] = []
    aggregated.extend(_search_duckduckgo(query, limit=3))
    aggregated.extend(_search_wikipedia(query, limit=2))
    if include_arxiv and any(
        kw in query.lower()
        for kw in ("paper", "arxiv", "research", "algorithm", "model", "neural", "quantum", "survey", "theorem")
    ):
        aggregated.extend(_search_arxiv(query, limit=2))

    seen_urls: set[str] = set()
    clean: List[Dict[str, Any]] = []
    for item in aggregated:
        url = item.get("url") or ""
        if url and url in seen_urls:
            continue
        if url:
            seen_urls.add(url)
        clean.append(item)
    return clean[:5]
