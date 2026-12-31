"""Pulls plays from stats.fm and ListenBrainz, compares them, and writes site/data.json.
Standard library only. Weeks run Monday to Sunday in the timezone set in config.json."""
import csv, json, os, sys, time
import urllib.error, urllib.parse, urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import median
from zoneinfo import ZoneInfo

ROOT = Path(os.environ.get("TRACKER_ROOT", Path(__file__).resolve().parent.parent))
DATA = ROOT / "data"
CFG = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
TZ = ZoneInfo(CFG["timezone"])
LINK = date.fromisoformat(CFG["link_date"])
DAY = timedelta(days=1)
# Most runs re-pull the last 2 days. The early-morning ones re-pull 14, so late offline syncs are caught.
REFETCH_DAYS = 14 if datetime.now(TZ).hour in (4, 5) or os.environ.get("DEEP") else 2
KEEP_LIVE_DAYS = 16
FALLBACK_MS = 210_000      # 3m30s, used only when no track length is known at all
TAGS = {"faith", "secular", "sounds", "ignore"}
UNCOUNTED = {"sounds", "ignore"}   # sounds = rain, sleep, nature. ignore = podcast or audiobook that slipped in
SEP = " | "
warnings = []


def load(name, default):
    p = DATA / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def monday(d):
    return d - timedelta(days=d.weekday())


def epoch(d):
    return int(datetime(d.year, d.month, d.day, tzinfo=TZ).timestamp())


def get_json(url, tries=6):
    err = "no response"
    for n in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "listening-tracker (personal project)"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            err = f"HTTP {e.code}"
            if e.code in (400, 401, 403, 404):
                break
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            err = "unreadable reply" if isinstance(e, ValueError) else type(e).__name__
        time.sleep(2 ** n)
    raise RuntimeError(err)


# Both sources are saved the same way: {day: {"Artist A | Artist B": [ms, plays, estimated ms]}}.
def fetch_from(store):
    start = monday(LINK)
    return max(start, date.fromisoformat(max(store)) - timedelta(days=REFETCH_DAYS)) if store else start


def merge(store, plays, start):
    """Replaces re-fetched days. A day that comes back empty keeps what was saved before."""
    fresh = {}
    for day, artists, ms, guess in plays:
        row = fresh.setdefault(day, {}).setdefault(SEP.join(artists), [0, 0, 0])
        row[0] += ms
        row[1] += 1
        row[2] += guess
    return store | {d: v for d, v in fresh.items() if d >= start.isoformat()}


# ---------- stats.fm: the official source ----------
def live_plays(api, user, saved, names, start):
    """stats.fm can take hours to save a play, but its live feed has the last 50 straight away.
    Keep our own log of that feed, and use a play from it only until stats.fm has saved the same one."""
    log = load("live_plays.json", {})
    try:
        for s in get_json(f"{api}/users/{user}/streams/recent?limit=50", tries=3)["items"]:
            names.update({str(a["id"]): a["name"] for a in s["track"]["artists"]})
            log[s["endTime"]] = {"trackName": s["track"]["name"], "playedMs": s["durationMs"] or 0,
                                 "artistIds": [a["id"] for a in s["track"]["artists"]]}
    except (RuntimeError, KeyError, TypeError):
        print("The live feed didn't answer. Using saved plays only.")
    minute = lambda t: int(datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp()) // 60
    oldest = epoch(min(start, datetime.now(TZ).date() - timedelta(days=KEEP_LIVE_DAYS))) // 60
    log = {t: p for t, p in log.items() if minute(t) >= oldest}
    save(DATA / "live_plays.json", log)
    done = {minute(s["endTime"]) + i for s in saved.values() for i in (-1, 0, 1)}
    return {"live " + t: {"endTime": t, **p} for t, p in log.items()
            if minute(t) not in done and minute(t) >= epoch(start) // 60}


def pull_statsfm(today):
    api = "https://api.stats.fm/api/v1"
    user = urllib.parse.quote(CFG["statsfm_user"], safe="")
    store, names = load("statsfm.json", {}), load("artist_names.json", {})
    start = d = fetch_from(store)
    raw = {}
    while d <= today:                              # one day per request keeps every reply small
        window = f"after={epoch(d) * 1000}&before={epoch(d + DAY) * 1000}&limit=1000"
        for s in get_json(f"{api}/users/{user}/streams?{window}")["items"]:
            raw[s["id"]] = s
        time.sleep(0.3)
        d += DAY
    raw |= live_plays(api, user, raw, names, start)
    need = sorted({str(a) for s in raw.values() for a in s["artistIds"]} - set(names), key=int)
    for i in range(0, len(need), 25):
        for a in get_json(f"{api}/artists/list?ids={','.join(need[i:i + 25])}")["items"]:
            names[str(a["id"])] = a["name"]
        time.sleep(0.3)
    plays, songs = [], {}
    for s in raw.values():
        when = datetime.fromisoformat(s["endTime"].replace("Z", "+00:00")).astimezone(TZ)
        day = when.date().isoformat()
        artists = [names.get(str(a), f"Unknown artist {a}") for a in s["artistIds"]] or ["Unknown artist"]
        # Guests named in the title go last, so the main artist is the one flagged for tagging.
        guests = s["trackName"].casefold().partition("feat")[2]
        artists.sort(key=lambda a: bool(guests) and a.casefold().replace(" ", "") in guests.replace(" ", ""))
        ms = s["playedMs"] or 0
        plays.append((day, artists, ms, 0))
        # Songs and hours aren't on the page. scripts/recap.py uses them for the quarterly round-up.
        log = songs.setdefault(day, {"songs": {}, "hours": {}})
        row = log["songs"].setdefault(SEP.join([s["trackName"].replace(SEP, " / "), *artists]), [0, 0])
        row[0] += ms
        row[1] += 1
        log["hours"][f"{when.hour:02}"] = log["hours"].get(f"{when.hour:02}", 0) + ms
    store = merge(store, plays, start)
    save(DATA / "statsfm.json", store)
    save(DATA / "songs.json", load("songs.json", {}) | {d: v for d, v in songs.items() if d >= start.isoformat()})
    save(DATA / "artist_names.json", names)
    return store


# ---------- ListenBrainz: the cross-check ----------
def pull_listenbrainz():
    """Any failure here is a warning and never stops the run."""
    store, user = load("listenbrainz.json", {}), CFG["listenbrainz_user"].strip()
    if not user:
        warnings.append("ListenBrainz username isn't set in config.json yet, so there's no cross-check.")
        return store
    start, before, listens = fetch_from(store), int(time.time()), []
    first = epoch(start)
    try:
        while True:                                # newest first, so step backwards in time
            page = get_json(f"https://api.listenbrainz.org/1/user/{urllib.parse.quote(user, safe='')}"
                            f"/listens?count=1000&max_ts={before}")["payload"]["listens"]
            listens += [x for x in page if x["listened_at"] >= first]
            if not page or page[-1]["listened_at"] < first:
                break
            before = page[-1]["listened_at"]
            time.sleep(0.5)
    except (RuntimeError, KeyError, TypeError) as e:
        warnings.append(f"ListenBrainz didn't answer this time ({e}), so its numbers may be out of date. The next run tries again and catches up.")
        return store
    rows, seen = [], set()
    for x in listens:
        m = x["track_metadata"]
        info = m.get("additional_info") or {}
        if (x["listened_at"], m["track_name"]) in seen:
            continue
        seen.add((x["listened_at"], m["track_name"]))
        ms = int(info.get("duration_ms") or 1000 * float(info.get("duration") or 0))
        rows.append((datetime.fromtimestamp(x["listened_at"], TZ).date().isoformat(),
                     info.get("artist_names") or [m["artist_name"]], ms))
    known = [ms for _, _, ms in rows if ms]
    typical = int(median(known)) if known else FALLBACK_MS
    store = merge(store, [(d, a, ms or typical, 0 if ms else typical) for d, a, ms in rows], start)
    save(DATA / "listenbrainz.json", store)
    return store


def manual_check():
    out = {}
    p = DATA / "manual_check.txt"
    if p.exists():
        for row in csv.DictReader(p.open(encoding="utf-8-sig")):
            try:
                out[monday(date.fromisoformat(row["week_start"].strip()))] = float(row["minutes"].replace(",", ""))
            except (ValueError, AttributeError, KeyError, TypeError):
                warnings.append(f"Skipped a line in manual_check.txt I couldn't read: {row}")
    return out


# ---------- tags ----------
def load_tags():
    names, tags = {}, {}
    with (ROOT / "artists.txt").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            name, tag = (row.get("artist") or "").strip(), (row.get("tag") or "").strip().lower()
            if not name:
                continue
            if tag and tag not in TAGS:
                warnings.append(f"'{tag}' isn't a tag I know (for {name}). Use faith, secular, sounds or ignore.")
            names[name.casefold()], tags[name.casefold()] = name, tag
    return names, tags


def main():
    # These lists used to be .csv, which opens in Excel. Move any old copy across, keeping its tags.
    for old in (ROOT / "artists.csv", DATA / "manual_check.csv"):
        if old.exists():
            new = old.with_suffix(".txt")
            old.unlink() if new.exists() else old.rename(new)
    today = datetime.now(TZ).date()
    try:
        sf = pull_statsfm(today)
    except (RuntimeError, KeyError, TypeError) as e:
        sys.exit(f"stats.fm didn't answer ({e}). Saved data is unchanged. Check the profile is public, then run this again.")
    sp = load("spotify.json", {}).get("days", {})
    sp_first, sp_last = (min(sp), max(sp)) if sp else ("", "")
    link = LINK.isoformat()
    names, tags = load_tags()

    # Official number: Spotify's own history before the link date, stats.fm from it onwards.
    official = {d: {a: v[0] for a, v in rows.items()} for d, rows in sf.items() if d >= link or d > sp_last}
    official |= {d: {a: v[0] for a, v in rows.items()} for d, rows in sp.items() if d < link}

    def tag(key):
        """A collaboration is faith if any artist on it is, so guests rarely need their own tag."""
        have = {tags.get(a.casefold(), "") for a in key.split(SEP)}
        return next((t for t in ("faith", "secular", "sounds", "ignore") if t in have), "untagged")

    weight = defaultdict(int)
    for rows in official.values():
        for key, ms in rows.items():
            if tag(key) == "untagged":
                main_artist = key.split(SEP)[0]
                weight[main_artist.casefold()] += ms
                names.setdefault(main_artist.casefold(), main_artist)
    for k in names:
        tags.setdefault(k, "")
    # Untagged artists go to the top, most played first, so they're easy to find and tag.
    order = sorted(names, key=lambda k: (tags[k] in TAGS, -weight[k] if tags[k] not in TAGS else 0, k))
    with (ROOT / "artists.txt").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["artist", "tag"])
        w.writerows([names[k], tags[k]] for k in order)

    def minutes(days, a, b, estimated=False):
        """Music minutes between two dates, for any source stored as days of artists."""
        ms, d = 0, a
        while d <= b:
            for artist, v in days.get(d.isoformat(), {}).items():
                if tag(artist) not in UNCOUNTED:
                    ms += v if isinstance(v, int) else v[2 if estimated else 0]
            d += DAY
        return ms / 60000

    def split(match):
        out = {"faith": 0, "secular": 0, "untagged": 0}
        for d, rows in official.items():
            if match(d):
                for a, ms in rows.items():
                    if tag(a) not in UNCOUNTED:
                        out[tag(a)] += ms / 60000
        out["total"] = sum(out.values())
        return {k: round(v, 1) for k, v in out.items()}

    def sounds(match):
        return round(sum(ms for d, rows in official.items() if match(d)
                         for a, ms in rows.items() if tag(a) == "sounds") / 60000, 1)

    def top(match, n=10):
        t = defaultdict(int)
        for d, rows in official.items():
            if match(d):
                for a, ms in rows.items():
                    if tag(a) not in UNCOUNTED:
                        for one in a.split(SEP):       # a collaboration counts for each artist on it
                            t[one] += ms
        return [{"artist": a, "minutes": round(ms / 60000, 1), "tag": tag(a)}
                for a, ms in sorted(t.items(), key=lambda x: -x[1])[:n]]

    # Minutes for each day of the target year, for the calendar.
    daily = {}
    for d, rows in official.items():
        if d >= (date(CFG["target_year"], 1, 1) - 31 * DAY).isoformat():
            day = {"faith": 0, "secular": 0, "untagged": 0}
            for a, ms in rows.items():
                if tag(a) not in UNCOUNTED:
                    day[tag(a)] += ms / 60000
            daily[d] = {k: round(v) for k, v in day.items()}

    # Every artist's minutes, so Tape can answer about any of them: last 30 days, target year, all on record.
    since, artists = (today - timedelta(days=30)).isoformat(), {}
    for d, rows in official.items():
        for a, ms in rows.items():
            if tag(a) not in UNCOUNTED:
                for one in a.split(SEP):
                    row = artists.setdefault(one, [0, 0, 0])
                    row[2] += ms / 60000
                    row[1] += ms / 60000 if d[:4] == str(CFG["target_year"]) else 0
                    row[0] += ms / 60000 if d >= since else 0
    artists = {a: [round(v) for v in row] for a, row in artists.items()}

    this_week = monday(today)
    weekly = defaultdict(lambda: {"faith": 0.0, "secular": 0.0, "untagged": 0.0})
    for d, rows in official.items():
        for a, ms in rows.items():
            if tag(a) not in UNCOUNTED:
                weekly[monday(date.fromisoformat(d))][tag(a)] += ms / 60000
    weeks, first = [], min(weekly) if weekly else this_week
    while first < this_week:
        w = {k: round(v, 1) for k, v in weekly[first].items()}
        weeks.append({"start": first.isoformat(), **w, "total": round(sum(w.values()), 1)})
        first += 7 * DAY

    # ---------- compare the sources, one finished week at a time ----------
    periods, m = [], monday(LINK)
    while m < this_week:
        periods.append((max(m, LINK), m + 6 * DAY))      # the first week may start part way through
        m += 7 * DAY
    lb, manual, compare = pull_listenbrainz(), manual_check(), []
    limit = CFG["flag_percent"]
    for a, b in periods:
        key, main_min = a.isoformat(), minutes(sf, a, b)
        other, est, typed = None, 0, False
        if lb and min(lb) <= b.isoformat():
            other, est = minutes(lb, a, b), minutes(lb, a, b, estimated=True)
        elif monday(a) in manual:
            other, typed = manual[monday(a)], True
        spo = minutes(sp, a, b) if sp and sp_first <= key and sp_last > b.isoformat() else None
        checks = []
        for label, x, guessed in (("typed total" if typed else "ListenBrainz", other, est), ("Spotify", spo, 0)):
            if x is not None:
                big = max(main_min, x)
                pct = 100 * (main_min - x) / big if big else 0
                checks.append({"against": label, "diff": round(main_min - x), "pct": round(pct, 1), "flag": abs(pct) > limit,
                               "why": reasons(main_min, x, guessed, label) if abs(pct) > limit else ""})
        compare.append({"start": key, "end": b.isoformat(), "statsfm": round(main_min),
                        "other": None if other is None else round(other), "typed": typed,
                        "spotify": None if spo is None else round(spo), "checks": checks})

    if sp and date.fromisoformat(sp_last) + DAY < LINK:
        warnings.append(f"Your Spotify history ends on {sp_last}, before stats.fm took over on {link}. "
                        "Days in between may be missing.")
    year, last_mon = str(CFG["target_year"]), (this_week - 7 * DAY).isoformat()
    month_from = (today - timedelta(days=30)).isoformat()
    begin, end = date(int(year), 1, 1), date(int(year), 12, 31)
    elapsed = min(max((today - begin).days, 0), (end - begin).days + 1) / ((end - begin).days + 1)
    save(ROOT / "site" / "data.json", {
        "updated": datetime.now(TZ).isoformat(timespec="minutes"), "config": CFG, "weeks": weeks, "compare": compare,
        "this_week": split(lambda d: d >= this_week.isoformat()), "year": split(lambda d: d[:4] == year),
        "days": daily, "artists": artists, "first_day": min(official, default=""), "year_elapsed": round(elapsed, 5),
        "sounds_week": sounds(lambda d: last_mon <= d < this_week.isoformat()), "sounds_year": sounds(lambda d: d[:4] == year),
        "top_week": top(lambda d: last_mon <= d < this_week.isoformat()), "top_week_start": last_mon,
        "top_month": top(lambda d: d >= month_from),
        "untagged": [{"artist": names[k], "minutes": round(weight[k] / 60000)} for k in order
                     if tags[k] not in TAGS and weight[k]],
        "spotify_range": [sp_first, sp_last] if sp else None,
        "repo": os.environ.get("GITHUB_REPOSITORY", ""), "warnings": warnings})
    for w in warnings:
        print("::warning::" + w)
    print(f"Done. {len(weeks)} full weeks, {sum(1 for t in tags.values() if t not in TAGS)} artists to tag.")


def reasons(main_min, other, est, label):
    if not main_min:
        return "stats.fm logged nothing. Its Spotify link has probably dropped: open stats.fm and reconnect."
    if not other:
        return f"{label} logged nothing. Its Spotify link has probably dropped: reconnect it."
    out = []
    if main_min < other:
        out.append("stats.fm may have missed some plays, or offline plays hadn't synced yet")
        out.append("it only sees plays over 30 seconds, while Spotify's history has them all" if label == "Spotify"
                   else f"{label} may count a song's full length when you skipped it early")
    else:
        out.append(f"{label} may have missed some plays, or offline plays hadn't synced yet" if label != "Spotify"
                   else "Spotify's history has the exact time played, so skipped songs count for less")
        out.append("the same play may be logged twice on stats.fm")
    out.append("a podcast or audiobook may be counted on one side")
    if est / other > 0.15:
        out.append(f"{round(100 * est / other)}% of the {label} minutes use an estimated song length")
    return "Likely: " + "; ".join(out) + "."


if __name__ == "__main__":
    main()
