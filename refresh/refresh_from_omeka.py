name: Refresh pages from Omeka

on:
  schedule:
    - cron: "17 9 * * 1"   # every Monday, about 4:17 am Eastern
  workflow_dispatch:        # lets you run it by hand from the Actions tab

permissions:
  contents: write

jobs:
  refresh:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      - run: pip install requests

      - name: Rebuild the map and chart from Omeka
        env:
          OMEKA_API_KEY: ${{ secrets.OMEKA_API_KEY }}
          OUT_DIR: ${{ github.workspace }}
        run: python refresh/refresh_from_omeka.py

      - name: Publish changes
        run: |
          git config user.name "refresh-bot"
          git config user.email "refresh-bot@users.noreply.github.com"
          git add adaptations-explorer.html adaptations-over-time-map.html kepler_adaptations.csv
          if git diff --cached --quiet; then
            echo "No changes to publish."
          else
            git commit -m "Refresh data from Omeka"
            git push
          fi
