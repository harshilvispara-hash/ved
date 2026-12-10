import requests
import feedparser

# Change these to your city's coordinates (search "your city latitude longitude").
# I set them near Ahmedabad based on your approximate location.
LAT, LON = 23.03, 72.58

NEWS_FEEDS = [
    "https://www.thehindu.com/news/national/feeder/default.rss",
    "http://feeds.bbci.co.uk/news/world/rss.xml",
]

WEATHER_CODES = {
    0: "clear sky", 1: "mostly clear", 2: "partly cloudy", 3: "overcast",
    45: "foggy", 48: "foggy", 51: "light drizzle", 53: "drizzle",
    55: "heavy drizzle", 61: "light rain", 63: "rain", 65: "heavy rain",
    71: "light snow", 73: "snow", 75: "heavy snow", 80: "rain showers",
    81: "rain showers", 82: "heavy rain showers", 95: "a thunderstorm",
    96: "a thunderstorm with hail", 99: "a thunderstorm with hail",
}


def get_news(count=5):
    for url in NEWS_FEEDS:
        try:
            feed = feedparser.parse(url)
            titles = [e.title for e in feed.entries[:count]]
            if titles:
                return "Here are the top headlines. " + ". ".join(titles) + "."
        except Exception as e:
            print("News error:", e)
    return "I couldn't get the news right now."


def get_weather():
    try:
        r = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": LAT,
                "longitude": LON,
                "current": "temperature_2m,weather_code",
            },
            timeout=10,
        )
        current = r.json()["current"]
        temp = round(current["temperature_2m"])
        sky = WEATHER_CODES.get(current["weather_code"], "unclear skies")
        return f"It is {temp} degrees Celsius with {sky}."
    except Exception as e:
        print("Weather error:", e)
        return "I couldn't get the weather right now."  