import os
import hashlib
import sqlite3
import requests
from bs4 import BeautifulSoup

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

TARGET_COUNTRIES = {
    "Korea, Republic of", "South Korea", "Korea", "Japan", 
    "Taiwan", "Hong Kong", "Singapore"
}

# ==============================================================================
# 아티스트 설정 목록 (언제든 여기에 이름/영문명을 추가하시면 됩니다)
# ==============================================================================

# [1] 최우선 선호 아티스트 (VIP: 텔레그램 메시지 상단에 강력한 볼드체 강조)
VIP_ARTISTS = {
    "pop": [
        "Aimyon",              # 아이묭
        "Mrs. GREEN APPLE"     # 미세스 그린 애플
    ],
    "classic": [
        {"name": "조성진", "slug": "seong-jin-cho"},
        {"name": "손열음", "slug": "yeol-eum-son"},
        {"name": "마르타 아르게리히", "slug": "martha-argerich"},
        {"name": "랑랑", "slug": "lang-lang"},
        {"name": "힐러리 한", "slug": "hilary-hahn"},
        {"name": "안네 소피 무터", "slug": "anne-sophie-mutter"},
        {"name": "크리스티안 지메르만", "slug": "krystian-zimerman"},
        {"name": "다니엘 바렌보임", "slug": "daniel-barenboim"}
    ]
}

# [2] 일반 관심 아티스트 (추가 정보 모니터링용)
GENERAL_ARTISTS = {
    "pop": [
        "YOASOBI",
        "King Gnu",
        "Kenshi Yonezu"
    ],
    "classic": [
        {"name": "유자 왕", "slug": "yuja-wang"},
        {"name": "임윤찬", "slug": "yunchan-lim"},
        {"name": "클라우스 메켈레", "slug": "klaus-makela"}
    ]
}

# ==============================================================================
# 데이터베이스 및 텔레그램 발송 엔진
# ==============================================================================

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

def send_telegram(text):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        print("Telegram secrets missing.")
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": False
    }
    try:
        res = requests.post(url, json=payload, timeout=10)
        res.raise_for_status()
    except Exception as e:
        print(f"Telegram send error: {e}")

# ==============================================================================
# 수집기 (Bandsintown & Bachtrack)
# ==============================================================================

def fetch_bandsintown(artist_name, is_vip=False):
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
                            "url": item.get("url", ""),
                            "is_vip": is_vip
                        })
    except Exception as e:
        print(f"Bandsintown error for {artist_name}: {e}")
    return events

def fetch_bachtrack(artist_info, is_vip=False):
    events = []
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    # 최신 Bachtrack 규격인 /performer/ 엔드포인트 파싱
    url = f"https://bachtrack.com/performer/{artist_info['slug']}"
    try:
        r = requests.get(url, headers=headers, timeout=10)
        if r.status_code == 200:
            soup = BeautifulSoup(r.text, "html.parser")
            items = soup.select(".listing-item, .listing-row, .event-details")
            for item in items:
                text_content = item.get_text()
                matched_country = None
                for c in ["South Korea", "Korea", "Japan", "Taiwan", "Hong Kong", "Singapore"]:
                    if c in text_content:
                        matched_country = c
                        break
                
                if matched_country:
                    date_elem = item.select_one(".listing-date, .date")
                    venue_elem = item.select_one(".listing-venue, .venue")
                    link_elem = item.select_one("a[href]")
                    
                    event_date = date_elem.get_text(strip=True) if date_elem else "일정 미정"
                    venue_name = venue_elem.get_text(strip=True) if venue_elem else "공연장 미정"
                    link = f"https://bachtrack.com{link_elem['href']}" if link_elem else url
                    
                    events.append({
                        "artist": artist_info["name"],
                        "date": event_date,
                        "city": "",
                        "country": matched_country,
                        "venue": venue_name,
                        "url": link,
                        "is_vip": is_vip
                    })
    except Exception as e:
        print(f"Bachtrack error for {artist_info['name']}: {e}")
    return events

# ==============================================================================
# 메인 제어 루프
# ==============================================================================

def main():
    conn = init_db()
    c = conn.cursor()
    collected = []
    
    # 1. VIP 아티스트 수집
    for artist in VIP_ARTISTS["pop"]:
        collected.extend(fetch_bandsintown(artist, is_vip=True))
    for artist in VIP_ARTISTS["classic"]:
        collected.extend(fetch_bachtrack(artist, is_vip=True))
        
    # 2. 일반 아티스트 수집
    for artist in GENERAL_ARTISTS["pop"]:
        collected.extend(fetch_bandsintown(artist, is_vip=False))
    for artist in GENERAL_ARTISTS["classic"]:
        collected.extend(fetch_bachtrack(artist, is_vip=False))
        
    new_count = 0
    for ev in collected:
        unique_str = f"{ev['artist']}_{ev['date']}_{ev['venue']}"
        event_hash = hashlib.sha256(unique_str.encode("utf-8")).hexdigest()
        
        c.execute("SELECT event_id FROM sent_events WHERE event_id = ?", (event_hash,))
        if c.fetchone() is None:
            # VIP 아티스트 여부에 따른 볼드체 강조 메시지 생성
            if ev["is_vip"]:
                msg = (
                    f"🚨 <b>[최우선 관심 아티스트 공연 알림]</b>\n"
                    f"━━━━━━━━━━━━━━━━━━━\n"
                    f"🎤 <b>아티스트: {ev['artist']}</b>\n"
                    f"📅 <b>일시: {ev['date']}</b>\n"
                    f"📍 <b>장소: {ev['venue']} ({ev['country']})</b>\n"
                    f"🔗 <a href='{ev['url']}'>예매 및 세부정보 바로가기</a>\n"
                    f"━━━━━━━━━━━━━━━━━━━"
                )
            else:
                msg = (
                    f"🎫 [공연 알림] {ev['artist']}\n"
                    f"📅 일시: {ev['date']}\n"
                    f"📍 장소: {ev['venue']} ({ev['country']})\n"
                    f"🔗 <a href='{ev['url']}'>세부정보 바로가기</a>"
                )
            
            send_telegram(msg)
            c.execute(
                "INSERT INTO sent_events (event_id, artist, event_date, venue) VALUES (?, ?, ?, ?)",
                (event_hash, ev["artist"], ev["date"], ev["venue"])
            )
            conn.commit()
            new_count += 1
            
    # 신규 등록 건이 0건일 때도 정기 모니터링 보고 전송
    if new_count == 0:
        total_monitored = (
            len(VIP_ARTISTS["pop"]) + len(VIP_ARTISTS["classic"]) + 
            len(GENERAL_ARTISTS["pop"]) + len(GENERAL_ARTISTS["classic"])
        )
        report_msg = (
            f"ℹ️ <b>[정기 공연 스케줄 모니터링 완료]</b>\n"
            f"━━━━━━━━━━━━━━━━━━━\n"
            f"총 {total_monitored}명의 아티스트를 모니터링했습니다.\n"
            f"현재 한국 및 주변국에 새롭게 등록된 투어/리사이틀 일정이 없습니다."
        )
        send_telegram(report_msg)
        
    print(f"Total Found: {len(collected)}, New Sent: {new_count}")
    conn.close()

if __name__ == "__main__":
    main()
