import json
import glob
import os
import time
import logging
import random
from google import genai
from dotenv import load_dotenv

load_dotenv()

os.makedirs('data/ai', exist_ok=True)
os.makedirs('logs', exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler('logs/generator.log'),
        logging.StreamHandler()
    ]    
    
)

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
#Config
MODEL = 'gemini-2.0-flash'
MAX_TOKENS = 200
REQUEST_DELAY = 8
TARGET = 2000
OUTPUT_FILE = f"data/ai/ai_{time.strftime('%Y%m%d_%H%M%S')}.jsonl"





PROMPT_TEMPLATE = [
    "Write an informative paragraph about {topic} as if for an encyclopedia.",
    "Explain {topic} in a clear and educational paragraph.",
    "Write a detailed paragraph summarizing key facts about {topic}.",
    "Provide a well-structured paragraph about {topic} suitable for a knowledge base.",
    "Write an objective, factual paragraph about {topic}.",
    ]

def build_prompt(topic: str) -> str:
    return random.choice(PROMPT_TEMPLATE).format(topic=topic)

def load_topics() -> list[str]:
    files = sorted(glob.glob('data/human/*.jsonl'))
    if not files:
        raise FileNotFoundError("No human data files found in data/human/")
    
    topics=set()
    for file in files:
        for line in open(file, encoding='utf-8'):
            record = json.loads(line)
            topics.add(record['source'])
    logging.info(f"Found {len(topics)} unique topics")
    return list(topics)    

def generate_paragraph(topic:str, retries: int =2)-> str | None :
    for attempt in range(retries):
        try:
            response = client.models.generate_content(
                model=MODEL,
                contents=build_prompt(topic),
                config={
                    "max_output_tokens": MAX_TOKENS,
                    "temperature": 0.9,
                }
            )
            return response.text.strip()
        except Exception as e:
            err=str(e).lower()
            if 'rate' in err or 'quota' in err:
                wait= 2 ** (attempt + 2)
                logging.warning(f"Rate limit hit. Waiting {wait} seconds before retrying...")
                time.sleep(wait + random.uniform(1, 3))
            if attempt == retries - 1:
                logging.warning("Cooling down for 30 seconds...")
                time.sleep(30)    
            elif 'blocked' in err or 'safety' in err:
                logging.error(f"Content blocked by safety filters for topic '{topic}'. Skipping.")
                return None
            else:
                logging.error(f"Error on '{topic}' attempt {attempt+1}: {e}")
                time.sleep(2)
                
    return None                  
        
def save_record(record: dict):
    with open(OUTPUT_FILE, 'a', encoding='utf-8') as f:
        f.write(json.dumps(record, ensure_ascii=False) + '\n')
            
    
def print_progress(done: int, total: int, topic: str, errors: int) -> None:
    bar_len = 28
    filled = int(bar_len * done / total)
    bar = '█' * filled + '░' * (bar_len - filled)
    pct = 100 * done / total
    eta_s = int((total - done) * REQUEST_DELAY)
    eta_m = eta_s // 60
    print(f"\r[{bar}] {pct:.1f}% ({done}/{total}) - ETA: {eta_m}m {eta_s%60}s - Errors: {errors} - Last topic: {topic[:30]}...", end='\r')

def main():
    topics= load_topics()
    topics = random.sample(topics, min(TARGET, len(topics)))
    total = len(topics)
    
    est_mins = int(total * REQUEST_DELAY / 60)
    logging.info(f"Generating AI text for {total} topics using model {MODEL}.")
    print(f"\n🤖 Model          : {MODEL}")
    print(f"📝 Target         : {total} paragraphs")
    print(f"⏱️  Estimated time : ~{est_mins} mins\n")
    
    done = 0
    errors = 0
    
    for topic in topics:
        print_progress(done, total, topic, errors)
        text = generate_paragraph(topic)
        if text:
            save_record({'source': topic, 'text': text, 'label': 1, 'model': MODEL})
            done += 1
        else:
            errors += 1
            logging.warning(f"Failed to generate text for topic '{topic}'. Total errors: {errors}")
        
        time.sleep(REQUEST_DELAY)
    
    print(f"\n\n✅ Done!")
    print(f"   🤖 AI paragraphs  : {done}")
    print(f"   ❌ Errors         : {errors}")
    print(f"   💾 Saved to       : {OUTPUT_FILE}")
    print(f"   📋 Log            : logs/generator.log")
    
if __name__ == "__main__":
    main()         
              
