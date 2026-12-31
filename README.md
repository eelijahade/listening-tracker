# Listening Tracker

Tracks how much music I listen to each week, and how much of it is God-oriented. Music only: no podcasts or audiobooks.

- **Official number:** stats.fm from `link_date` in `config.json`. Before that, Spotify's extended streaming history.
- **Cross-check:** ListenBrainz, compared every week. Gaps over 10% are flagged on the page.
- **Runs:** every hour through GitHub Actions, or any time from Actions > Update listening data > Run workflow.

## Things I edit

| File | What for |
|---|---|
| `artists.txt` | Tag each artist `faith`, `secular`, `sounds` (rain, sleep, nature: shown but not counted) or `ignore` (a podcast or audiobook that slipped in). New artists appear at the top with no tag. A collaboration is `faith` if any artist on it is. |
| `data/manual_check.txt` | Backup if ListenBrainz stops answering: one line per week, such as `2027-01-04,1150`. |
| `config.json` | Usernames, link date and targets. |

Both lists open in Notepad. Pull in GitHub Desktop before editing, because the weekly run also saves to this repo.

## Spotify history

Open `import.html` on the live page, choose the `Streaming_History_Audio` files, and save the result as `data/spotify.json`. Never commit the raw Spotify files: they contain IP addresses.

No API keys are needed: both sources are read from public profiles.

## Tape

The chatbot on the page is not real AI. It is a short list of rules in `site/tape.js` that reads the same data as the page, so it needs no key and costs nothing.

## Quarterly round-up

`python3 scripts/recap.py 2027 1` prints the numbers for January to March 2027: top artists, top songs, best days, minutes against target. Leave out the last number for the whole year. It only reads saved data.
