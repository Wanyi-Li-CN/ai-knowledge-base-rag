from collections import Counter
from datetime import datetime
from typing import Any, Dict, List, Optional

_events: List[Dict[str, Any]] = []
_MAX_EVENTS = 200


def record_chat(
    latency_ms: int,
    status: str,
    retrieved_count: int = 0,
    hallucination_action: Optional[str] = None,
    hybrid_hits: Optional[Dict[str, int]] = None,
) -> None:
    _events.append({
        "at": datetime.now().isoformat(timespec="seconds"),
        "latency_ms": latency_ms,
        "status": status,
        "retrieved_count": retrieved_count,
        "hallucination_action": hallucination_action or "none",
        "hybrid_hits": hybrid_hits or {},
    })
    if len(_events) > _MAX_EVENTS:
        del _events[:-_MAX_EVENTS]


def get_metrics() -> Dict[str, Any]:
    total = len(_events)
    if total == 0:
        return {
            "total_queries": 0,
            "avg_latency_ms": 0,
            "success_rate": 0,
            "avg_retrieved": 0,
            "actions": {"pass": 0, "correct": 0, "reject": 0, "none": 0},
            "recent": [],
        }

    success = sum(1 for item in _events if item["status"] == "success")
    actions = Counter(item.get("hallucination_action") or "none" for item in _events)
    return {
        "total_queries": total,
        "avg_latency_ms": round(sum(item["latency_ms"] for item in _events) / total),
        "success_rate": round(success / total, 3),
        "avg_retrieved": round(sum(item.get("retrieved_count") or 0 for item in _events) / total, 2),
        "actions": {
            "pass": actions.get("pass", 0),
            "correct": actions.get("correct", 0),
            "reject": actions.get("reject", 0),
            "none": actions.get("none", 0),
        },
        "recent": list(reversed(_events[-8:])),
    }
