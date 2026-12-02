def send_telegram(text):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        print(f"❌ [Secrets 오류] TOKEN: {bool(TELEGRAM_TOKEN)}, CHAT_ID: {bool(TELEGRAM_CHAT_ID)}")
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
        print(f"📡 텔레그램 응답 상태코드: {res.status_code}")
        if res.status_code != 200:
            print(f"❌ 텔레그램 API 거부 상세: {res.text}")
        res.raise_for_status()
    except Exception as e:
        print(f"❌ Telegram send error: {e}")
