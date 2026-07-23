# -*- coding: utf-8 -*-
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional

import requests

logger = logging.getLogger(__name__)


class RscriptsAPIError(Exception):
    pass


@dataclass
class RscriptsScript:
    script_id: str
    title: str
    game_name: str
    game_id: Optional[int]
    slug: str
    script: str
    verified: bool
    key_required: bool
    views: int
    like_count: int
    dislike_count: int
    script_type: str
    is_universal: bool
    is_patched: bool
    created_at: str
    last_bump: str
    source_url: str
    game_url: str
    image_url: str
    game_image_url: str
    matched: List[str]
    score: float
    raw: Dict[str, Any]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "script_id": self.script_id,
            "title": self.title,
            "game_name": self.game_name,
            "game_id": self.game_id,
            "slug": self.slug,
            "script": self.script,
            "verified": self.verified,
            "key_required": self.key_required,
            "views": self.views,
            "like_count": self.like_count,
            "dislike_count": self.dislike_count,
            "script_type": self.script_type,
            "is_universal": self.is_universal,
            "is_patched": self.is_patched,
            "created_at": self.created_at,
            "last_bump": self.last_bump,
            "source_url": self.source_url,
            "game_url": self.game_url,
            "image_url": self.image_url,
            "game_image_url": self.game_image_url,
            "matched": list(self.matched),
            "score": self.score,
            "raw": dict(self.raw),
        }


class RscriptsClient:
    def __init__(self, base_url: str = "https://rscripts.net", timeout: int = 20):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Accept": "application/json,text/plain;q=0.9,*/*;q=0.8",
                "User-Agent": "Bot/1.0 RscriptsIntegration",
            }
        )

    def _request(self, method: str, path: str, **kwargs) -> Any:
        url = path if str(path).startswith("http") else f"{self.base_url}{path}"
        kwargs.setdefault("timeout", self.timeout)
        try:
            response = self.session.request(method, url, **kwargs)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise RscriptsAPIError(str(exc)) from exc
        try:
            return response.json()
        except ValueError as exc:
            raise RscriptsAPIError("Rscripts API returned invalid JSON") from exc

    def _request_text(self, method: str, path: str, **kwargs) -> str:
        url = path if str(path).startswith("http") else f"{self.base_url}{path}"
        kwargs.setdefault("timeout", self.timeout)
        try:
            response = self.session.request(method, url, **kwargs)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise RscriptsAPIError(str(exc)) from exc
        return response.text

    def fetch_scripts(
        self,
        *,
        page: int = 1,
        order_by: str = "date",
        sort: str = "desc",
        query: str = "",
        username: str = "",
    ) -> Dict[str, Any]:
        params: Dict[str, Any] = {
            "page": max(1, int(page or 1)),
            "orderBy": str(order_by or "date").strip(),
            "sort": str(sort or "desc").strip(),
        }
        if str(query or "").strip():
            params["q"] = str(query).strip()
        headers: Dict[str, str] = {}
        if str(username or "").strip():
            headers["Username"] = str(username).strip()
        return self._request("GET", "/api/v2/scripts", params=params, headers=headers or None)

    def search_scripts(self, query: str, **kwargs) -> Dict[str, Any]:
        if not str(query or "").strip():
            raise RscriptsAPIError("Search query is required")
        return self.fetch_scripts(query=query, **kwargs)

    def get_trending_scripts(self) -> Dict[str, Any]:
        return self._request("GET", "/api/v2/trending")

    def get_script_details(self, script_id: str) -> Dict[str, Any]:
        clean_id = str(script_id or "").strip()
        if not clean_id:
            raise RscriptsAPIError("script_id is required")
        return self._request("GET", "/api/v2/script", params={"id": clean_id})

    def fetch_raw_script(self, raw_url: str) -> str:
        url = str(raw_url or "").strip()
        if not url:
            return ""
        return self._request_text("GET", url)


class RscriptsSearchService:
    def __init__(self, client: Optional[RscriptsClient] = None):
        self.client = client or RscriptsClient()

    @staticmethod
    def _safe_int(value: Any) -> Optional[int]:
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _parse_iso_ts(value: str) -> float:
        text = str(value or "").strip()
        if not text:
            return 0.0
        try:
            return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return 0.0

    @staticmethod
    def _slugify_game_name(value: str) -> str:
        text = str(value or "").strip().lower()
        if not text:
            return ""
        text = text.replace("+", " ")
        text = re.sub(r"[^a-z0-9]+", "-", text)
        return text.strip("-")

    @staticmethod
    def _score_script(
        *,
        verified: bool,
        views: int,
        like_count: int,
        dislike_count: int,
        is_universal: bool,
        is_paid: bool,
        key_required: bool,
    ) -> float:
        score = 0.0
        score += min(views / 1000.0, 35.0)
        score += like_count * 3.0
        score -= dislike_count * 2.0
        if verified:
            score += 14.0
        if is_universal:
            score += 4.0
        if key_required:
            score -= 2.5
        if is_paid:
            score -= 1.0
        return round(score, 2)

    @staticmethod
    def _extract_script_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
        script = payload.get("script")
        if isinstance(script, dict):
            return script
        return payload

    @staticmethod
    def _extract_game(payload: Dict[str, Any], script_payload: Dict[str, Any]) -> Dict[str, Any]:
        game = payload.get("game")
        if isinstance(game, dict):
            return game
        place_id = script_payload.get("placeId")
        title = script_payload.get("title")
        return {
            "placeId": place_id,
            "title": title,
            "gameLink": f"https://www.roblox.com/games/{place_id}" if place_id else "",
            "imgurl": "",
            "gameLogo": "",
        }

    @staticmethod
    def _infer_matches(script_payload: Dict[str, Any], query: str, categories: Optional[List[str]]) -> List[str]:
        haystack = " ".join(
            [
                str(script_payload.get("title") or ""),
                str(script_payload.get("description") or ""),
                str((script_payload.get("game") or {}).get("title") or ""),
            ]
        ).lower()
        matched: List[str] = []
        for token in [query] + list(categories or []):
            clean = str(token or "").strip()
            if clean and clean.lower() in haystack and clean not in matched:
                matched.append(clean)
        return matched

    def _normalize_script(
        self,
        payload: Dict[str, Any],
        *,
        query: str = "",
        categories: Optional[List[str]] = None,
        include_script_text: bool = False,
    ) -> RscriptsScript:
        script_payload = self._extract_script_payload(payload)
        game = self._extract_game(payload, script_payload)
        user = payload.get("user") or {}
        script_id = str(script_payload.get("_id") or payload.get("_id") or "").strip()
        title = str(script_payload.get("title") or game.get("title") or "Unknown Script").strip()
        slug = str(script_payload.get("slug") or "").strip()
        raw_url = str(script_payload.get("rawScript") or "").strip()
        script_text = ""
        if include_script_text and raw_url:
            try:
                script_text = self.client.fetch_raw_script(raw_url)
            except RscriptsAPIError as exc:
                logger.warning("Не удалось скачать rawScript %s: %s", raw_url, exc)
        game_name = str(game.get("title") or title or "Unknown Game").strip()
        game_id = self._safe_int(game.get("placeId") or script_payload.get("placeId"))
        verified = bool(user.get("verified"))
        key_required = bool(script_payload.get("keySystem"))
        views = int(script_payload.get("views") or payload.get("views") or 0)
        like_count = int(script_payload.get("likes") or 0)
        dislike_count = int(script_payload.get("dislikes") or 0)
        is_paid = bool(script_payload.get("paid"))
        image_url = str(script_payload.get("image") or "").strip()
        game_image_url = str(game.get("imgurl") or game.get("gameLogo") or "").strip()
        matched = self._infer_matches(script_payload, query, categories)
        is_universal = "universal" in f"{title} {script_payload.get('description') or ''}".lower()
        score = self._score_script(
            verified=verified,
            views=views,
            like_count=like_count,
            dislike_count=dislike_count,
            is_universal=is_universal,
            is_paid=is_paid,
            key_required=key_required,
        )
        source_url = f"{self.client.base_url}/script/{slug}" if slug else f"{self.client.base_url}/script/{script_id}"
        game_slug = self._slugify_game_name(game_name)
        raw_game_url = str(
            game.get("gameUrl")
            or game.get("gameURL")
            or game.get("url")
            or payload.get("gameUrl")
            or payload.get("gameURL")
            or ""
        ).strip()
        if raw_game_url and "/game/" in raw_game_url:
            game_url = raw_game_url
        elif game_slug:
            game_url = f"{self.client.base_url}/game/{game_slug}"
        else:
            game_url = str(game.get("gameLink") or "").strip()
        return RscriptsScript(
            script_id=script_id,
            title=title,
            game_name=game_name,
            game_id=game_id,
            slug=slug,
            script=script_text,
            verified=verified,
            key_required=key_required,
            views=views,
            like_count=like_count,
            dislike_count=dislike_count,
            script_type="paid" if is_paid else "free",
            is_universal=is_universal,
            is_patched=False,
            created_at=str(script_payload.get("createdAt") or "").strip(),
            last_bump=str(script_payload.get("lastUpdated") or "").strip(),
            source_url=source_url,
            game_url=game_url,
            image_url=image_url,
            game_image_url=game_image_url,
            matched=matched,
            score=score,
            raw=payload,
        )

    @staticmethod
    def _matches_categories(script: RscriptsScript, categories: List[str]) -> bool:
        if not categories:
            return True
        haystack = " ".join(
            [
                script.title.lower(),
                script.game_name.lower(),
                script.script.lower(),
                " ".join(str(item).lower() for item in script.matched),
            ]
        )
        return any(category.lower() in haystack for category in categories)

    def _should_keep_script(
        self,
        script: RscriptsScript,
        *,
        mode: str,
        min_views: int,
        include_key: bool,
        key_preference: str,
        categories: List[str],
        include_patched: bool,
    ) -> bool:
        if script.views < min_views:
            return False
        if not include_key and script.key_required:
            return False
        if key_preference == "required" and not script.key_required:
            return False
        if key_preference == "avoid" and script.key_required:
            return False
        if mode == "free" and script.script_type != "free":
            return False
        if mode == "paid" and script.script_type != "paid":
            return False
        if not include_patched and script.is_patched:
            return False
        if not self._matches_categories(script, categories):
            return False
        return True

    def find_scripts(
        self,
        *,
        query: str = "",
        categories: Optional[List[str]] = None,
        mode: str = "free",
        limit: int = 5,
        min_views: int = 0,
        include_key: bool = True,
        key_preference: str = "any",
        include_patched: bool = False,
        hydrate_scripts: bool = True,
    ) -> Dict[str, Any]:
        categories = [str(cat).strip() for cat in (categories or []) if str(cat).strip()]
        clean_query = str(query or "").strip()
        if not clean_query and not categories:
            raise RscriptsAPIError("Query or categories are required")

        collected: Dict[str, RscriptsScript] = {}
        max_target = max(1, int(limit or 1))
        pages_to_scan = max(2, min(8, max_target + 1))

        for page in range(1, pages_to_scan + 1):
            payload = self.client.fetch_scripts(
                page=page,
                order_by="date",
                sort="desc",
                query=clean_query or " ".join(categories),
            )
            scripts_payload = payload.get("scripts") or []
            if not isinstance(scripts_payload, list) or not scripts_payload:
                if page == 1:
                    break
                continue
            for item in scripts_payload:
                if not isinstance(item, dict):
                    continue
                normalized = self._normalize_script(
                    item,
                    query=clean_query,
                    categories=categories,
                    include_script_text=False,
                )
                if not normalized.script_id:
                    continue
                if not self._should_keep_script(
                    normalized,
                    mode=mode,
                    min_views=min_views,
                    include_key=include_key,
                    key_preference=key_preference,
                    categories=categories,
                    include_patched=include_patched,
                ):
                    continue
                existing = collected.get(normalized.script_id)
                if existing is None or normalized.score > existing.score:
                    collected[normalized.script_id] = normalized
            if len(collected) >= max_target * 3:
                break

        scripts = sorted(
            collected.values(),
            key=lambda item: (
                item.score,
                self._parse_iso_ts(item.last_bump),
                self._parse_iso_ts(item.created_at),
            ),
            reverse=True,
        )[:max_target]

        if hydrate_scripts:
            hydrated_scripts: List[RscriptsScript] = []
            for item in scripts:
                try:
                    details = self.client.get_script_details(item.script_id)
                    hydrated_scripts.append(
                        self._normalize_script(
                            details,
                            query=clean_query,
                            categories=categories,
                            include_script_text=True,
                        )
                    )
                except RscriptsAPIError as exc:
                    logger.warning("Не удалось гидрировать скрипт %s: %s", item.script_id, exc)
                    hydrated_scripts.append(item)
            scripts = hydrated_scripts

        return {
            "query": clean_query,
            "categories": categories,
            "mode": mode,
            "scripts": [item.to_dict() for item in scripts],
            "source": "rscripts",
            "powered_by": "Rscripts.net",
            "total_candidates": len(collected),
        }

    def get_trending_scripts(self, limit: int = 12, hydrate_scripts: bool = True) -> Dict[str, Any]:
        payload = self.client.get_trending_scripts()
        rows = payload.get("success") or []
        if not isinstance(rows, list):
            raise RscriptsAPIError("Invalid trending response format")
        scripts: List[RscriptsScript] = []
        for item in rows[: max(1, int(limit or 12))]:
            if not isinstance(item, dict):
                continue
            normalized = self._normalize_script(item, include_script_text=False)
            if hydrate_scripts:
                try:
                    details = self.client.get_script_details(normalized.script_id)
                    normalized = self._normalize_script(details, include_script_text=True)
                except RscriptsAPIError as exc:
                    logger.warning("Не удалось гидрировать trending-скрипт %s: %s", normalized.script_id, exc)
            scripts.append(normalized)
        return {
            "scripts": [item.to_dict() for item in scripts],
            "source": "rscripts",
            "powered_by": "Rscripts.net",
        }
