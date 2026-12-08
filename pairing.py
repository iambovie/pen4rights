"""Finds English <-> Dhivehi translation pairs among articles that aren't linked yet.

The two versions share almost no words, so the score uses what survives translation:
publication date, the numbers in the text (years, resolution and article numbers, figures),
the shape of the article (headings, notes, paragraphs, images) and the external links it cites.

Tested against the 39 reviewed pairs: with AUTO_SCORE/AUTO_MARGIN below it found 23 of them when
each was held out, and linked nothing wrongly. A pair is only linked when both articles are each
other's clear best match; weaker candidates are only suggested, for a person to check.
"""
import collections
import datetime as dt
import re

AUTO_SCORE, AUTO_MARGIN = 2.5, 0.5  # link automatically
SUGGEST_SCORE = 1.2                 # list as a suggestion
MAX_DAYS = 30                       # translations are published within a month of each other

_INTERNAL = ("maldivians4chagos", "pen4rights")


def features(date, body):
    """date: datetime or ISO string; body: article HTML."""
    text = re.sub(r"<[^>]+>", " ", body)
    notes = set(re.findall(r"\[(\d{1,3})\]", text)) | set(re.findall(r"<sup[^>]*>\s*(\d{1,3})\s*</sup>", body))
    if isinstance(date, str):
        date = dt.datetime.fromisoformat(date[:19])
    return {
        "date": date.replace(tzinfo=None),
        "nums": collections.Counter(n.lstrip("0") for n in re.findall(r"\d{2,}", text)),
        "h": len(re.findall(r"<h[2-4]", body)),
        "p": len(re.findall(r"<p[ >]", body)),
        "fn": len(notes),
        "img": len(re.findall(r"<img", body)),
        "links": {u for u in re.findall(r'href="(https?://[^"#]+)', body) if not any(s in u for s in _INTERNAL)},
    }


def _ratio(x, y):
    return 1.0 if x == y else min(x, y) / max(x, y)


def score(e, d):
    days = abs((e["date"] - d["date"]).total_seconds()) / 86400
    if days > MAX_DAYS:
        return None
    s = -0.15 * min(days, 14)
    ne, nd = e["nums"], d["nums"]
    if sum(ne.values()) >= 2 and sum(nd.values()) >= 2:
        s += 3 * sum((ne & nd).values()) / sum((ne | nd).values())
    else:
        s += 0.3  # too few numbers to compare: neutral
    s += 0.6 * _ratio(e["h"], d["h"]) + 0.6 * _ratio(e["fn"], d["fn"])
    s += 0.4 * _ratio(e["p"], d["p"]) + 0.3 * _ratio(e["img"], d["img"])
    if e["links"] or d["links"]:
        s += 1.5 * len(e["links"] & d["links"]) / len(e["links"] | d["links"])
    return s


def find_pairs(en, dv, rejected=frozenset()):
    """en, dv: {slug: features} of articles without a translation.
    Returns (auto, suggested): lists of (en_slug, dv_slug, score)."""
    S = {}
    for e, fe in en.items():
        for d, fd in dv.items():
            if (e, d) not in rejected:
                s = score(fe, fd)
                if s is not None:
                    S[e, d] = s
    by_en, by_dv = collections.defaultdict(list), collections.defaultdict(list)
    for (e, d), s in S.items():
        by_en[e].append(s)
        by_dv[d].append(s)
    auto, suggested = [], []
    for (e, d), s in sorted(S.items(), key=lambda kv: -kv[1]):
        if s < SUGGEST_SCORE:
            continue
        best_e, best_d = max(by_en[e]), max(by_dv[d])
        runner_up = max([x for x in by_en[e] if x != s] + [x for x in by_dv[d] if x != s] + [-9])
        if by_en[e].count(s) > 1 or by_dv[d].count(s) > 1:
            runner_up = s  # a tie is never clear
        if s >= AUTO_SCORE and s == best_e == best_d and s - runner_up >= AUTO_MARGIN:
            auto.append((e, d, round(s, 2)))
        elif s == best_e or s == best_d:
            suggested.append((e, d, round(s, 2)))
    return auto, suggested
