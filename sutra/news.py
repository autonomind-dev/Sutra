"""News judge. Week 1: free keyword rules. Week 2: swap in Claude Haiku 5.5 behind the same interface.

Headlines come from data/headlines.json, filled each morning (by you, or by the agent's news brief):
{"BEL": [{"title": "BEL wins ₹500 crore defence order", "source": "https://...", "date": "2026-12-19"}], ...}

Every judge returns the same verdict:
  direction:   "positive" | "negative" | "neutral"
  material:    True when the news is big enough to move the stock
  same_company: False when the headline is about a different listed company (group firm, subsidiary)
  pending_risk: True when something risky is pending (results today, OFS, block deal, regulator action)
  reasons:     the matched words, for the journal
"""
import json
import os
import re

from . import config

# Plain phrases match as written; entries starting with "re:" are regular expressions (words may sit between).
POSITIVE = [
    r"re:\b(wins?|won|bags?|bagged|secures?|secured|receives?|received|gets?|bags)\b.{0,60}\b(order|contract|deal)s?\b",
    "order win", "order inflow", "lowest bidder", "l1 bidder",
    "upgrade", "upgraded", "target raised", "raises target", "buy rating", "beats estimates", "profit rises",
    "profit jumps", "record profit", "revenue growth", "margin expansion", "approval", "usfda approval",
    "acquisition", "acquires", "stake buy", "buyback", "bonus", "dividend", "capacity expansion",
    "volume growth", "partnership", "mou", "fundraise", "fund raise", "rating upgrade",
]
NEGATIVE = [
    "downgrade", "downgraded", "target cut", "cuts target", "sell rating", "misses estimates", "profit falls",
    "loss widens", "net loss", "margin pressure", "penalty", "fine", "sebi order", "raid", "probe",
    "fraud", "default", "auditor resigns", "pledge", "ofs", "offer for sale", "stake sale",
    "block deal", "promoter sells", "warning letter", "import alert", "recall", "strike", "shutdown",
]
PENDING_RISK = [
    "results today", "earnings today", "board meeting today", "ofs", "offer for sale", "stake sale",
    "block deal", "sebi", "court verdict", "hearing today",
]


def _matches(patterns, text):
    hits = []
    for p in patterns:
        if p.startswith("re:"):
            m = re.search(p[3:], text)
            if m:
                hits.append(m.group(0).strip())
        elif re.search(r"(?<![a-z])" + re.escape(p) + r"(?![a-z])", text):
            hits.append(p)
    return hits
MATERIAL = ["crore", "₹", "rs ", "%", "order", "approval", "results", "upgrade", "downgrade", "sebi", "ofs"]


def _words(text):
    return " " + re.sub(r"\s+", " ", text.lower()) + " "


def _company_names(symbol):
    """Words that identify the listed company: its symbol plus its registered name from the instrument file."""
    names = {symbol.lower()}
    try:
        from . import data
        n = data._instruments()[symbol.upper()].get("name", "")
        first = n.lower().replace("limited", "").replace("ltd", "").strip()
        if first:
            names.add(first)
            names.add(first.split()[0])
    except Exception:
        pass
    return names


class KeywordJudge:
    """Free, rule-based news judge."""

    # Group firms with their own listing (headlines about these do NOT count for the parent)
    SEPARATE_LISTINGS = {
        "VEDL": ["vedanta aluminium"],
        "TATAMOTORS": ["tata motors passenger", "tmpv"],
    }

    def judge(self, symbol, headlines):
        if not headlines:
            return {"direction": "neutral", "material": False, "same_company": False,
                    "pending_risk": False, "reasons": ["no headlines in the last 24 h"]}
        pos, neg, risk, reasons, same, material = 0, 0, False, [], False, False
        names = _company_names(symbol)
        others = self.SEPARATE_LISTINGS.get(symbol.upper(), [])
        for h in headlines:
            t = _words(h.get("title", ""))
            mentions_us = any(f" {n}" in t or t.strip().startswith(n) for n in names)
            about_other = any(o in t for o in others)
            if about_other:
                reasons.append(f"about a separately listed company: {h.get('title')}")
                continue
            if not mentions_us:
                continue
            same = True
            p = _matches(POSITIVE, t)
            n = _matches(NEGATIVE, t)
            r = _matches(PENDING_RISK, t)
            pos += len(p)
            neg += len(n)
            risk = risk or bool(r)
            material = material or any(m in t for m in MATERIAL)
            reasons += [f"+{k}" for k in p] + [f"-{k}" for k in n] + [f"risk:{k}" for k in r]
        if pos > neg:
            direction = "positive"
        elif neg > pos:
            direction = "negative"
        else:
            direction = "neutral"
        return {"direction": direction, "material": material, "same_company": same,
                "pending_risk": risk, "reasons": reasons or ["no keyword matched"]}


def load_headlines(path=None):
    path = path or os.path.join(config.DATA_DIR, "headlines.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return {k.upper(): v for k, v in json.load(f).items()}


def get_judge():
    """Week 2: return a ClaudeJudge here when NEWS_JUDGE=claude (not built yet)."""
    if os.environ.get("NEWS_JUDGE", "keyword") == "claude":
        raise NotImplementedError("Claude news judge arrives in week 2; use NEWS_JUDGE=keyword for now.")
    return KeywordJudge()
