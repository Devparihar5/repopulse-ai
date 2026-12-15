# RepoPulse AI

A daily leaderboard of newly created, highly starred AI repositories on GitHub. Browse the latest ranking and permanent dated editions.

## Ranking

At 02:30 UTC, GitHub Actions searches for public, non-fork, unarchived projects with at least one star created during the latest 30 UTC calendar dates, including the edition date. For each configured AI topic it requests the 100 highest-starred matches, merges overlapping results by repository ID, excludes projects featured in the previous edition, and lists up to 20 by total stars. Ties among retrieved projects use repository ID. Once the edition exists in MongoDB, later runs reuse it. Each dated edition freezes its counts and links.

## Run locally

Requires Python 3.10+.

    python -m unittest discover -s tests
    MONGODB_URI='mongodb+srv://...' python scripts/collect.py
    MONGODB_URI='mongodb+srv://...' python scripts/build.py
    python -m http.server 8000 --directory dist

Open http://localhost:8000 after building from MongoDB.

## MongoDB scheduler

Configure these GitHub Actions repository secrets and variables:

- Secret: `MONGODB_URI`
- Variable: `MONGODB_DATABASE` (optional, defaults to `repopulse_ai`)
- Variable: `MONGODB_COLLECTION` (optional, defaults to `editions`)

The daily workflow and manual dispatch run the collector and upsert the edition by date. It does not commit generated data or deploy a website. Existing editions remain unchanged. The website is built from MongoDB only.

## GitHub Pages

The Pages workflow deploys only after a push to `main` or a manual dispatch. It builds the static website from MongoDB and never runs during the daily MongoDB update.
