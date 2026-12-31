"""The numbers behind the quarterly round-up. Reads saved data only, changes nothing.
Run:  python3 scripts/recap.py 2027 1      (January to March 2027)
      python3 scripts/recap.py 2027        (the whole year)"""
import calendar
import json
import sys
from collections import Counter
from datetime import date

from update import CFG, DAY, SEP, load, load_tags

year = int(sys.argv[1])
quarter = int(sys.argv[2]) if len(sys.argv) > 2 else None
first = date(year, 3 * (quarter or 1) - 2, 1)
last_month = 3 * (quarter or 4)
last = date(year, last_month, calendar.monthrange(year, last_month)[1])
saved, songs = load("statsfm.json", {}), load("songs.json", {})
_, tags = load_tags()
targets = {"total": CFG["target_total_minutes"], "about_god": CFG["target_faith_minutes"]}
year_days = 366 if calendar.isleap(year) else 365


def tag(artists):                       # same rule as update.py
    have = {tags.get(a.casefold(), "") for a in artists}
    return next((t for t in ("faith", "secular", "sounds", "ignore") if t in have), "untagged")


def mins(ms):
    return round(ms / 60000)


def totals(a, b):
    kinds, days, artists, plays = Counter(), Counter(), Counter(), 0
    for d, rows in saved.items():
        if a.isoformat() <= d <= b.isoformat():
            for key, (ms, n, _guess) in rows.items():
                names = key.split(SEP)
                kind = tag(names)
                kinds[kind] += ms
                if kind not in ("sounds", "ignore"):
                    days[d] += ms
                    plays += n
                    artists.update({x: ms for x in names})
    return kinds, days, artists, plays


kinds, days, artists, plays = totals(first, last)
counted = sum(days.values())
pace = targets["total"] / year_days * 60000
span = (last - first).days + 1
streak = best = 0
for i in range(span):
    streak = streak + 1 if days[(first + DAY * i).isoformat()] >= pace else 0
    best = max(best, streak)

top_songs, song_plays, hours = Counter(), Counter(), Counter()
for d, log in songs.items():
    if first.isoformat() <= d <= last.isoformat():
        hours.update(log["hours"])      # includes rain and sleep sounds
        for key, (ms, n) in log["songs"].items():
            if tag(key.split(SEP)[1:]) not in ("sounds", "ignore"):
                top_songs[key] += ms
                song_plays[key] += n

before = {a for d, rows in saved.items() if d < first.isoformat() for key in rows for a in key.split(SEP)}
prev = sum(totals(date(year, first.month - 3, 1), first - DAY)[1].values()) if quarter and quarter > 1 else None
months = Counter()
for d, ms in days.items():
    months[d[:7]] += ms

print(json.dumps({
    "period": [first.isoformat(), last.isoformat()],
    "days_in_period": span,
    "last_day_saved": max(saved, default=None),
    "minutes": {"total": mins(counted), "about_god": mins(kinds["faith"]), "secular": mins(kinds["secular"]),
                "untagged": mins(kinds["untagged"]), "sounds_not_counted": mins(kinds["sounds"])},
    "target_for_period": {k: round(v * span / year_days) for k, v in targets.items()},
    "target_for_year": targets,
    "previous_quarter_total": None if prev is None else mins(prev),
    "by_month": {m: mins(v) for m, v in sorted(months.items())},
    "plays": plays, "different_songs": len(top_songs), "different_artists": len(artists),
    "days_with_music": len(days), "days_on_pace": sum(v >= pace for v in days.values()), "longest_run_on_pace": best,
    "best_days": [[d, mins(v)] for d, v in days.most_common(3)],
    "top_artists": [[a, mins(v)] for a, v in artists.most_common(10)],
    "new_artists": [[a, mins(v)] for a, v in artists.most_common() if a not in before][:10],
    "top_songs_by_plays": [[k, n, mins(top_songs[k])] for k, n in song_plays.most_common(10)],
    "busiest_hours": [[h, mins(v)] for h, v in hours.most_common(3)],
}, ensure_ascii=False, indent=1))
