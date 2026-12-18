"""Stable JSON and fingerprints shared by revisions, scans and reports."""
import hashlib
import json


def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def signature(case):
    return hashlib.sha256(dump(case).encode()).hexdigest()
