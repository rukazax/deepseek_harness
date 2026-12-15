#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Тип источника и уровень доверия для Android/DSH-темы.

  from evidence import classify
  classify("Foreground services", "https://developer.android.com/...", "api reference")

Возвращает (kind, rank, flags):
  kind  — standard | reference | official | release | policy | issue | benchmark | review | experiment
  rank  — 0 (лучший: официальный стандарт/документ) … 9 (прочее); revoked/deprecated → 99/98
  flags — deprecated, removed, revoked, cve
"""
import re

KINDS = [
    ("standard",   r"(source\.android\.com|/docs/security|/docs/core/architecture|w3c|whatwg|ietf)"),
    ("policy",     r"(support\.google\.com/googleplay|play\.google\.com/about|developer-policy|policy)"),
    ("reference",  r"(/reference/|/reference$|api reference|javadoc)"),
    ("official",   r"(developer\.android\.com/(guide|develop|about|media|training)|developer\.android\.com/jetpack/)"),
    ("release",    r"(releases?|changelog|release-notes|blog|chromereleases)"),
    ("issue",      r"(issuetracker|bugs\.chromium|github\.com/.*/issues|stackoverflow|stackexchange)"),
    ("benchmark",  r"(benchmark|antutu|geekbench|dxomark|performance test|latency test)"),
    ("experiment", r"(experiment|reproduc|probe|measurement|test run)"),
    ("review",     r"(review|overview|comparison|hands-on|guide\b|how-to|explained)"),
]
RANK = {"standard": 0, "reference": 1, "official": 1, "policy": 1, "release": 2,
        "issue": 4, "benchmark": 3, "experiment": 5, "review": 6, "other": 9,
        "revoked": 99, "deprecated": 98}

FLAG_PATTERNS = [
    ("deprecated", r"\b(deprecated|no longer supported|is obsolete)\b"),
    ("removed", r"\b(removed in|has been removed|no longer available)\b"),
    ("revoked", r"\b(revoked|revocation|CVE-\d{4}-\d+|security bulletin|vulnerability)\b"),
]


def classify(title: str = "", url: str = "", kind_hint: str = "", text: str = "") -> tuple:
    """kind — явная подсказка сборщика, иначе по URL и тексту."""
    k = (kind_hint or "").strip().lower()
    if k in RANK:
        kind = k
    else:
        probe = f"{url} {title} {text[:400]}".lower()
        kind = "other"
        for name, pat in KINDS:
            if re.search(pat, probe):
                kind = name
                break
        # official только если URL действительно developer.android.com
        if kind == "official" and "developer.android.com" not in url:
            kind = "review"
    flags = []
    low = f"{title} {text[:1500]}".lower()
    for name, pat in FLAG_PATTERNS:
        if re.search(pat, low):
            flags.append(name)
    if "deprecated" in flags:
        return "deprecated", RANK["deprecated"], flags
    if "revoked" in flags:
        return kind, RANK.get(kind, 9), flags
    return kind, RANK.get(kind, 9), flags


if __name__ == "__main__":
    print(classify(" ".join(__import__("sys").argv[1:]), "", ""))
