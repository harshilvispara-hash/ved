import math
import queue
import threading
import time

import feedparser
import requests

from tools import LAT, LON

SACHET_URL = "https://sachet.ndma.gov.in/cap_public_website/rss/rss_india.xml"
QUAKE_URL = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_day.geojson"

# An official alert is spoken if it mentions any of these words
MY_PLACES = ["gujarat", "ahmedabad"]

QUAKE_RADIUS_KM = 500
CHECK_EVERY = 300  # seconds between checks

alert_queue = queue.Queue()


def distance_km(lat1, lon1, lat2, lon2):
    r = 6371
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def check_quakes(seen, first):
    data = requests.get(QUAKE_URL, timeout=15).json()
    for f in data["features"]:
        if f["id"] in seen:
            continue
        seen.add(f["id"])
        if first:
            continue  # ignore old quakes on startup
        lon, lat = f["geometry"]["coordinates"][:2]
        dist = distance_km(LAT, LON, lat, lon)
        if dist <= QUAKE_RADIUS_KM:
            mag = f["properties"]["mag"]
            place = f["properties"]["place"]
            alert_queue.put(
                f"Earthquake alert. Magnitude {mag}, {place}, "
                f"about {round(dist)} kilometres from you."
            )


def check_sachet(seen, first):
    feed = feedparser.parse(SACHET_URL, agent="Mozilla/5.0")
    for e in feed.entries:
        key = e.get("id") or e.get("link") or e.get("title")
        if key in seen:
            continue
        seen.add(key)
        if first:
            continue
        text = (e.get("title", "") + " " + e.get("summary", "")).lower()
        if any(p in text for p in MY_PLACES):
            alert_queue.put("Official alert. " + e.get("title", "Check SACHET."))


def _watch():
    seen = set()
    first = True
    while True:
        for check in (check_quakes, check_sachet):
            try:
                check(seen, first)
            except Exception as e:
                print("Alert check error:", e)
        first = False
        time.sleep(CHECK_EVERY)


def start_watcher():
    threading.Thread(target=_watch, daemon=True).start()


if __name__ == "__main__":
    # Quick test: shows what the feeds would alert you about right now
    print("Checking feeds...")
    for check in (check_quakes, check_sachet):
        try:
            check(set(), False)
        except Exception as e:
            print("Error:", check.__name__, e)
    if alert_queue.empty():
        print("No alerts near you right now. That's normal.")
    while not alert_queue.empty():
        print(alert_queue.get())