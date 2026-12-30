"""Conservative limits and triage for the optional paid document review."""
from datetime import datetime
from zoneinfo import ZoneInfo

DEFAULT_MODEL = "gpt-5.4-mini-2026-03-17"
DEFAULT_DAY_CAP = 12
DEFAULT_MONTH_CAP = 200
MAX_DOCUMENT_CHARS = 160000
MAX_COMPLETION_TOKENS = 6500

def budget(prior, daily_limit, monthly_limit, key_present, now=None):
    day = (now or datetime.now(ZoneInfo("America/New_York"))).astimezone(ZoneInfo("America/New_York")).date().isoformat()
    month = day[:7]
    saved = prior.get("scoring", {})
    day_used = max(0, int(saved.get("semantic_day_calls",0))) if saved.get("semantic_day")==day else 0
    month_used = max(0, int(saved.get("semantic_month_calls",0))) if saved.get("semantic_month")==month else 0
    remaining = max(0,min(daily_limit-day_used,monthly_limit-month_used)) if key_present else 0
    status = ("Disabled" if not daily_limit or not monthly_limit else
              "Awaiting OpenAI API key" if not key_present else
              "Daily or monthly assessment allowance reached" if not remaining else
              "Ready")
    return {"semantic_day":day,"semantic_month":month,
            "semantic_day_calls":day_used,"semantic_month_calls":month_used,
            "semantic_daily_cap":daily_limit,"semantic_monthly_cap":monthly_limit,
            "semantic_remaining":remaining,"semantic_status":status}

def candidate(scores, opposition_priority=False, status=""):
    """Triage on any plausible subject anchor, not only high-confidence matches."""
    return status != "Failed" and (opposition_priority or any(s.get("score",0)>=20 for s in scores))

def pending(scores, opposition_priority=False, status=""):
    return candidate(scores,opposition_priority,status) and not (
        scores and all(s.get("method")=="Semantic full-text assessment" for s in scores))
