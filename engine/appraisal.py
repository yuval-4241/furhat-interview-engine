"""
appraisal.py -- one structured LLM call per candidate answer that EXTRACTS the
content evidence the interviewer's rules need (prompts/appraisal_prompt.py).
Never judges delivery (decision C1). Fails closed to an empty appraisal (no
evidence, so no state change) and says so, rather than inventing evidence.
"""

import json
import re

from connectors import llm_client
from prompts.appraisal_prompt import APPRAISAL_SYSTEM_PROMPT, SHARED_INTEREST_OFF, SHARED_INTEREST_ON

FORMS = ("story", "pseudo_story", "exemplification", "value_opinion", "self_description")


def empty(paraphrase: str = "") -> dict:
    return {"paraphrase": paraphrase, "response_form": "", "sar": {"situation": False, "action": False, "result": False},
            "concrete_example": True,  # no evidence must not trigger a probe or a penalty
            "specific_details": False, "admitted_mistake": False, "vague_all_success": False,
            "belittles_others": False, "off_topic": False,
            "values": [], "capabilities": [], "interest_in_company": False, "shared_interest": ""}


def system_prompt(cfg: dict) -> str:
    values = "\n".join(f'  - "{k}": {v}' for k, v in cfg["company_values"].items())
    shared = (SHARED_INTEREST_ON.format(interviewer_interests=", ".join(cfg.get("interviewer_interests") or []) or "none")
              if cfg.get("similarity_bias") else SHARED_INTEREST_OFF)
    return APPRAISAL_SYSTEM_PROMPT.format(company_values=values, shared_interest_rule=shared)


def _normalise(data: dict, cfg: dict) -> dict:
    out = empty(str(data.get("paraphrase", "")))
    form = data.get("response_form")
    out["response_form"] = form if form in FORMS else ""
    sar = data.get("sar") if isinstance(data.get("sar"), dict) else {}
    out["sar"] = {k: bool(sar.get(k)) for k in ("situation", "action", "result")}
    for k in ("concrete_example", "specific_details", "admitted_mistake", "vague_all_success", "interest_in_company",
              "belittles_others", "off_topic"):
        out[k] = bool(data.get(k))
    out["values"] = [v for v in data.get("values") or [] if isinstance(v, dict) and v.get("value") in cfg["company_values"]
                     and v.get("direction") in ("shown", "violated")]
    out["capabilities"] = [c for c in data.get("capabilities") or []
                           if isinstance(c, dict) and c.get("direction") in ("shown", "gap")]
    out["shared_interest"] = str(data.get("shared_interest") or "") if cfg.get("similarity_bias") else ""
    return out


def appraise(question: str, conversation: str, cfg: dict) -> dict:
    """conversation: the question's exchange so far (question, answers, follow-ups). Returns the
    appraisal; on an LLM or parse failure, an empty one with "error" set."""
    try:
        raw = llm_client.call_llm(system=system_prompt(cfg),
                                  user_message=f"Interview question: {question}\n\nThe exchange so far:\n{conversation}",
                                  max_tokens=900, temperature=0.2, role="appraisal")
        text = re.sub(r"^```(json)?|```$", "", raw.strip()).strip()
        return _normalise(json.loads(text), cfg)
    except Exception as e:  # never stop the interview: no evidence this turn
        out = empty()
        out["error"] = f"{type(e).__name__}: {e}"[:200]
        return out
