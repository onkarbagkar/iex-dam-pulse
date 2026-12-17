import json
import os
from datetime import datetime, timedelta, timezone
import requests
from bs4 import BeautifulSoup

IST = timezone(timedelta(hours=5, minutes=30))
now_ist = datetime.now(IST)
# IEX DAM clears at ~2:30 PM IST for the NEXT day's delivery
target_date = (now_ist + timedelta(days=1)).strftime("%d-%m-%Y")
iso_date = (now_ist + timedelta(days=1)).strftime("%Y-%m-%d")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Referer": "https://www.iexindia.com/",
}

def fetch_dam_blocks():
    url = "https://www.iexindia.com/market-data/day-ahead-market/market-snapshot"
    resp = requests.get(url, headers=HEADERS, timeout=25)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    blocks = []
    # IEX renders a 96-row table (15-min intervals). Extract numeric MCP column.
    for tr in soup.select("table tr"):
        cols = [td.get_text(strip=True).replace(",", "") for td in tr.find_all("td")]
        if len(cols) >= 5:
            # Typical time block looks like '00:00 - 00:15'
            if "-" in cols[0] and ":" in cols[0]:
                try:
                    mcp = float(cols[-1])  # Adjust index if IEX adds/reorders columns
                    blocks.append({"time": cols[0], "mcp": mcp})
                except ValueError:
                    continue
    return blocks

def main():
    blocks = fetch_dam_blocks()
    if len(blocks) < 90:
        print(f"Only found {len(blocks)} blocks (IEX may use JS rendering or changed table layout). Skipping overwrite.")
        return

    mcps = [b["mcp"] for b in blocks]
    simple_avg = round(sum(mcps) / len(mcps), 2)
    cap_blocks = sum(1 for x in mcps if x >= 9995)
    # Blocks 44 to 59 correspond to 11:00 - 15:00 IST
    solar_slice = mcps[44:60] if len(mcps) >= 60 else mcps
    solar_floor = round(sum(solar_slice) / len(solar_slice), 2)

    data_path = "data.json"
    history = []
    if os.path.exists(data_path):
        with open(data_path, "r") as f:
            existing = json.load(f)
            history = existing.get("history", [])

    # Update or append today's summary
    history = [h for h in history if h["date"] != iso_date]
    history.append({
        "date": iso_date,
        "simple_avg": simple_avg,
        "cap_blocks": cap_blocks,
        "solar_floor": solar_floor,
    })
    history.sort(key=lambda x: x["date"])

    payload = {
        "updated_at_ist": now_ist.strftime("%Y-%m-%d %H:%M IST"),
        "delivery_date": target_date,
        "simple_avg_mcp": simple_avg,
        "cap_blocks": cap_blocks,
        "solar_floor_avg": solar_floor,
        "blocks": blocks,
        "history": history,
    }

    with open(data_path, "w") as f:
        json.dump(payload, f, indent=2)
    print(f"Updated data.json for {target_date}: Simple Avg = ₹{simple_avg}/MWh ({len(blocks)} blocks)")

if __name__ == "__main__":
    main()
