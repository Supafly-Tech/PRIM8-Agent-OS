#!/usr/bin/env python3
"""Honest social analytics analyzer — blank != zero, never fabricate missing retention."""
import json
import math

def analyze_posts(posts: list[dict]) -> dict:
    invalid = {"status": "INVALID", "posts_analyzed": 0}
    if not isinstance(posts, list):
        return invalid
    for i, post in enumerate(posts):
        if not isinstance(post, dict):
            return {**invalid, "index": i}
        for key in ("views", "likes", "avg_watch_sec", "completion_rate"):
            value = post.get(key)
            if value is None:
                continue
            if (type(value) not in (int, float) or not 0 <= value <= 2**63 - 1
                    or not math.isfinite(value)
                    or (key in ("views", "likes") and int(value) != value)
                    or (key == "completion_rate" and value > 100)):
                return {**invalid, "index": i, "field": key}
    if not posts:
        return {"status": "NO_DATA", "posts_analyzed": 0}
    all_views = []
    all_likes = []
    paired = []  # (views, likes) for posts that have both
    missing_retention = 0
    items = []
    for p in posts:
        views = p.get("views")
        likes = p.get("likes")
        if views is not None:
            all_views.append(views)
        if likes is not None:
            all_likes.append(likes)
        if views is not None and likes is not None:
            paired.append((views, likes))
        if p.get("avg_watch_sec") is None or p.get("completion_rate") is None:
            missing_retention += 1
        like_rate = round((likes / views) * 100, 2) if (views and likes is not None) else None
        items.append({
            "title": p.get("title"),
            "platform": p.get("platform"),
            "views": views,
            "likes": likes,
            "like_rate_pct": like_rate,
            "retention_status": "UNAVAILABLE" if p.get("avg_watch_sec") is None or p.get("completion_rate") is None else "MEASURED",
        })
    paired_views = sum(views for views, _ in paired)
    paired_likes = sum(likes for _, likes in paired)
    return {
        "status": "OK",
        "posts_analyzed": len(posts),
        "total_views": sum(all_views) if all_views else None,
        "total_likes": sum(all_likes) if all_likes else None,
        "overall_like_rate_pct": round((paired_likes / paired_views) * 100, 2) if paired_views else None,
        "posts_missing_retention": missing_retention,
        "items": items,
    }

if __name__ == "__main__":
    print(json.dumps({"tool": "shakir_perf_analyzer", "status": "ready"}))
