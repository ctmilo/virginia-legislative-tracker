"""Conservative limits and triage for the optional paid document review."""
from datetime import datetime
from zoneinfo import ZoneInfo

DEFAULT_MODEL = "gpt-5.4-mini-2026-03-17"
DEFAULT_DAY_CAP = 30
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

# Only copy documented, nonsecret diagnostic labels. Never read or print
# error.message, request headers, or arbitrary strings from the API.
_SAFE_CODES = frozenset({
    "invalid_api_key","insufficient_quota","rate_limit_exceeded",
    "model_not_found","unsupported_parameter","unsupported_value",
    "invalid_request_error","invalid_json","invalid_value",
    "context_length_exceeded","billing_hard_limit_reached",
    "account_deactivated","organization_deactivated","project_not_found",
    "permission_denied","authentication_error","access_terminated",
    "invalid_model","invalid_parameter","missing_required_parameter",
    "billing_not_active","credit_balance_exhausted","api_key_spend_limit_exceeded",
    "project_spend_limit_exceeded","organization_spend_limit_exceeded",
    "organization_usage_limit_exceeded","slow_down","flex_unavailable",
})
_SAFE_TYPES = frozenset({
    "invalid_request_error","insufficient_quota","authentication_error",
    "permission_error","rate_limit_error","server_error","invalid_api_key",
})
_SAFE_PARAMS = frozenset({
    "model","reasoning_effort","max_completion_tokens","response_format",
    "store","messages","temperature","max_tokens",
})

def http_diagnostic(error):
    """Return only HTTP status and known non-sensitive API labels."""
    import json
    parts=[f"HTTP {int(error.code)}"]
    try:
        obj=json.loads(error.read(65536))
        item=obj.get("error",{})
        for label,allowed in (("code",_SAFE_CODES),("type",_SAFE_TYPES),("param",_SAFE_PARAMS)):
            value=item.get(label)
            if isinstance(value,str) and value in allowed:
                parts.append(f"{label}={value}")
    except (ValueError,TypeError,AttributeError,OSError):
        pass
    return " · ".join(parts)
