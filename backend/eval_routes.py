"""Routing check against your real model. Run with: python eval_routes.py"""
from app.router import choose_route

CASES = [
    ("hi there", "chat"), ("tell me a joke", "chat"), ("what do you think about cats", "chat"),
    ("good night", "chat"), ("why is my laptop so slow?", "pc"), ("how much disk space is left", "pc"),
    ("something keeps crashing on this machine", "pc"), ("teach me some japanese", "japanese"),
    ("how do you read 水", "japanese"), ("in my documents, how do I join paths?", "research"),
    ("scrape https://example.com", "research"), ("what do the saved pages say about ports", "research"),
    ("fix the bug in calc.py", "think"), ("design a plugin system for this project", "think"),
    ("run the tests", "fast"), ("list the files", "fast"), ("create hello.txt", "fast"),
    ("what changed in git?", "fast"), ("spin around", "fast"), ("read notes.txt", "fast"),
]

wrong = [(text, want, got) for text, want in CASES if (got := choose_route(text)[0]) != want]
for text, want, got in wrong:
    print(f"MISS {text!r}: expected {want}, got {got}")
print(f"{len(CASES) - len(wrong)}/{len(CASES)} routed as expected")
