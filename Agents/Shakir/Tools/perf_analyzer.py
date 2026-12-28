#!/usr/bin/env python3
"""Honest social analytics analyzer — blank != zero, never fabricate missing retention."""
import json

def analyze_posts(posts: list[dict]) -> dict:
    if not posts:
        return {"status": "NO_DATA", "posts_analyzed": 0}
    total_views = 0
    total_likes = 0
    missing_retention = 0
    items = []
    for p in posts:
        views = p.get("views")
        likes = p.get("likes")
        if views is not None:
            total_views += views
        if likes is not None:
            total_likes += likes
        if p.get("avg_watch_sec") is None or p.get("completion_rate") is None:
            missing_retention += 1
        like_rate = round((likes / views) * 100, 2) if (views and likes is not None) else None
        items.append({
            "title": p.get("title"),
            "platform": p.get("platform"),
            "views": views,
            "likes": likes,
            "like_rate_pct": like_rate,
            "retention_status": "UNAVAILABLE" if p.get("avg_watch_sec") is None else "MEASURED",
        })
    return {
        "status": "OK",
        "posts_analyzed": len(posts),
        "total_views": total_views,
        "total_likes": total_likes,
        "overall_like_rate_pct": round((total_likes / total_views) * 100, 2) if total_views else None,
        "posts_missing_retention": missing_retention,
        "items": items,
    }

if __name__ == "__main__":
    print(json.dumps({"tool": "shakir_perf_analyzer", "status": "ready"}))
