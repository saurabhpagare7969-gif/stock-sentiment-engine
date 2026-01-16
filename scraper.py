import feedparser
import requests
import time
import urllib3
from supabase import create_client, Client
from datetime import datetime
from huggingface_hub import InferenceClient
import os

# Disable SSL Warnings
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# --- CONFIGURATION (Reads from Render Environment) ---
SUPABASE_URL = os.environ.get("SUPABASE_URL")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY")
HF_TOKEN = os.environ.get("HF_TOKEN")

# --- SOURCES ---
RSS_FEEDS = [
    {"name": "Economic_Times", "url": "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms"},
    {"name": "Yahoo_Tesla", "url": "https://finance.yahoo.com/rss/headline?s=TSLA"},
    {"name": "Moneycontrol_Direct", "url": "https://www.moneycontrol.com/rss/MCtopnews.xml"} 
]

# --- ENGINE ---
def get_sentiment(text):
    client = InferenceClient(token=HF_TOKEN)
    try:
        response = client.text_classification(text, model="ProsusAI/finbert")
        score = 0
        for item in response:
            if item.label == 'positive': score += item.score
            elif item.label == 'negative': score -= item.score
        return round(score, 4)
    except:
        return 0.0

def fetch_rss(url):
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    try:
        response = requests.get(url, headers=headers, timeout=15, verify=False)
        return feedparser.parse(response.content)
    except:
        return None

def url_exists(supabase, link):
    try:
        # Check if URL is already in DB
        res = supabase.table('stock_sentiment').select('id').eq('url', link).execute()
        return len(res.data) > 0
    except:
        return False

# --- THE INFINITE LOOP ---
def start_watchdog():
    print("--- 🟢 WATCHDOG STARTED (24/7 MODE) ---")
    
    # Connect DB
    try:
        supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
    except Exception as e:
        print(f"[FATAL] DB Connection failed: {e}")
        return

    while True: # <--- THIS RUNS FOREVER
        print(f"\n[{datetime.now().strftime('%H:%M:%S')}] Waking up...")
        
        for feed_config in RSS_FEEDS:
            feed = fetch_rss(feed_config['url'])
            if not feed: continue

            # Check only the newest 3 articles
            for entry in feed.entries[:3]:
                title = entry.title
                link = entry.link
                
                # DEDUPLICATION: If we have seen it, skip it
                if url_exists(supabase, link):
                    continue

                print(f"  🔥 NEW NEWS: {title[:40]}...")
                
                # Analyze & Save
                sentiment = get_sentiment(title)
                row = {
                    "ticker": "MIXED",
                    "headline": title,
                    "sentiment_score": sentiment,
                    "source": feed_config['name'],
                    "url": link,
                    "created_at": datetime.now().isoformat()
                }
                
                try:
                    supabase.table('stock_sentiment').insert(row).execute()
                    print(f"     [Saved] Score: {sentiment}")
                except Exception as e:
                    print(f"     [Error] {e}")

        print("💤 Sleeping for 60 seconds...")
        time.sleep(60) # Wait 1 minute before checking again

if __name__ == "__main__":
    start_watchdog()
