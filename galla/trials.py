"""Private, read-only README summary. Report runs, not unique people."""
from collections import Counter
from html import escape
from statistics import median
from string import punctuation

from .store.shop import Row


def report(rows: list[Row]) -> str:
    runs = [r for r in rows if r["task"] == 1]
    if not runs:
        return "No one has tried it yet"
    finished = sum(r["finished_at"] is not None for r in runs)
    lines = [
        f"{len(runs)} participant runs started. {finished} reached the end and submitted feedback.",
        "", "| Task | Started | Done | Skipped | Unfinished | Median time when done | Stuck screens (runs) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for task, label in enumerate(("Ramesh credit", "Tomorrow’s shortfall", "Sunita repayment"), 1):
        attempts = [r for r in rows if r["task"] == task]
        times = [r["seconds"] for r in attempts if r["done"]]
        skipped = sum(r["done"] is False for r in attempts)
        unfinished = len(attempts) - len(times) - skipped
        stuck = Counter(screen for r in attempts for screen in r["stuck"])
        places = ", ".join(f"{screen} ({count})" for screen, count in stuck.most_common()) or "—"
        duration = f"{median(times):g}s" if times else "—"
        lines.append(f"| {label} | {len(attempts)} | {len(times)} | {skipped} | {unfinished} | {duration} | {places} |")
    for key, title in (("role", "Who tried it"), ("daily", "Would use daily")):
        counts = Counter(r[key] for r in runs if r[key])
        if counts:
            lines.extend(["", title + " — " + ", ".join(f"{k} ({v})" for k, v in counts.most_common())])
    for r in runs:
        if r["feedback"]:
            comment = escape(" ".join(r["feedback"].split()))
            safe = "".join("\\" + c if c in punctuation and c not in "&;" else c for c in comment if c.isprintable())
            lines.extend(["", "> " + safe])
    return "\n".join(lines)
