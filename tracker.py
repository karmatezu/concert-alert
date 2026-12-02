import os
import hashlib
import sqlite3
import requests
from bs4 import BeautifulSoup

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

TARGET_COUNTRIES = {
    "Korea, Republic of", "South Korea", "Japan", 
    "Taiwan", "Hong Kong", "Singapore"
}

POP_ARTISTS = [
    "Aimyon",
    "Mrs. GREEN APPLE"
]

CLASSIC_ARTISTS = [
    {"name": "Martha Argerich", "slug": "martha-argerich"},
    {"name": "Seong-Jin Cho", "slug": "seong-jin-cho"},
    {"name": "Yeol Eum Son", "slug": "yeol-eum-son"},
    {"name": "Lang Lang", "slug": "lang-lang"},
    {"name": "Hilary Hahn", "slug": "hilary-hahn"},
    {"name": "Anne-Sophie Mutter", "slug": "anne-sophie-mutter"},
    {"name": "Krystian Zimerman", "slug": "krystian-zimerman"}
]

def init_db():
    conn = sqlite3.connect("events_cache.db")
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS sent_events (
            event_id TEXT PRIMARY KEY,
            artist TEXT,
            event_date TEXT,
            venue TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    return conn

def send_telegram(event):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        print("Telegram secrets missing.")
        return
    text = (
        f"🎫 [공연 알림] {event['artist']}\n"
        f"📅 일시: {event['date']}\n"
        f"📍 장소: {event['venue']} ({event['city']}, {event['country']})\n"
        f"🔗 링크: {event['url']}"
    )
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": text}
    try:
        res = requests.post(url, json=payload, timeout=10)
        res.raise_for_status()
    except Exception as e:
        print(f"Telegram send error: {e}")

def fetch_bandsintown(artist_name):
    events = []
    url = f"https://rest.bandsintown.com/artists/{artist_name}/events?app_id=github_actions_alert"
    try:
        r = requests.get(url, timeout=10)
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, list):
                for item in data:
                    country = item.get("venue", {}).get("country", "")
                    if country in TARGET_COUNTRIES:
                        events.append({
                            "artist": artist_name,
                            "date": item.get("datetime", "").split("T")[0],
                            "city": item.get("venue", {}).get("city", ""),
                            "country": country,
                            "venue": item.get("venue", {}).get("name", ""),
                            "url": item.get("url", "")
                        })
    except Exception as e:
        print(f"Bandsintown error for {artist_name}: {e}")
    return events

def fetch_bachtrack(artist_info):
    events = []
    headers = {"User-Agent": "Mozilla/5.0"}
    url = f"https://bachtrack.com/artist/{artist_info['slug']}"
    try:
        r = requests.get(url, headers=headers, timeout=10)
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            rows = soup.select(".listing-item")
            for row in rows:
                text_content = row.get_text()
                matched_country = None
                for c in ["South Korea", "Korea", "Japan", "Taiwan", "Hong Kong", "Singapore"]:
                    if c in text_content:
                        matched_country = c
                        break
                
                if matched_country:
                    date_elem = row.select_one(".listing-date")
                    venue_elem = row.select_one(".listing-venue")
                    link_elem = row.select_one("a[href]")
                    
                    event_date = date_elem.get_text(strip=True) if date_elem else "미정"
                    venue_name = venue_elem.get_text(strip=True) if venue_elem else "미정"
                    link = f"https://bachtrack.com{link_elem['href']}" if link_elem else url
                    
                    events.append({
                        "artist": artist_info["name"],
                        "date": event_date,
                        "city": "",
                        "country": matched_country,
                        "venue": venue_name,
                        "url": link
                    })
    except Exception as e:
        print(f"Bachtrack error for {artist_info['name']}: {e}")
    return events

def main():
    conn = init_db()
    c = conn.cursor()
    collected = []
    
    for artist in POP_ARTISTS:
        collected.extend(fetch_bandsintown(artist))
    for artist in CLASSIC_ARTISTS:
        collected.extend(fetch_bachtrack(artist))
        
    new_count = 0
    for ev in collected:
        unique_str = f"{ev['artist']}_{ev['date']}_{ev['venue']}"
        event_hash = hashlib.sha256(unique_str.encode("utf-8")).hexdigest()
        
        c.execute("SELECT event_id FROM sent_events WHERE event_id = ?", (event_hash,))
        if c.fetchone() is None:
            send_telegram(ev)
            c.execute(
                "INSERT INTO sent_events (event_id, artist, event_date, venue) VALUES (?, ?, ?, ?)",
                (event_hash, ev["artist"], ev["date"], ev["venue"])
            )
            conn.commit()
            new_count += 1
            
    print(f"Total: {len(collected)}, Sent: {new_count}")
    conn.close()

if __name__ == "__main__":
    main()
