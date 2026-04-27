import json
import logging
import random
import time
import os
from requests.exceptions import Timeout, ConnectionError
import wikipediaapi as wiki

# logging setup
os.makedirs('data/human', exist_ok=True)
os.makedirs('logs', exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('logs/scraper.log'),
        logging.StreamHandler()
    ]           
)

# Wikipedia Client setup
WIKIPEDIA = wiki.Wikipedia(
    user_agent="AI_Detector_Project/1.0",
    language='en',
    extract_format=wiki.ExtractFormat.WIKI
)

# Config
N_DATA_TARGET = 2000
MAX_DATA_PER_PAGE = 3
MAX_LINKS_PER_PAGE = 5
MIN_PARA_LENGTH = 150
SCRAPE_FILE=f"data/human/human_{time.strftime('%Y%m%d_%H%M%S')}.jsonl"

# Diverse topics for a balanced dataset
SEED_PAGES = [# Science & Tech
    "Artificial intelligence", "Quantum computing", "CRISPR",
    "Black hole", "Photosynthesis", "Internet",
    # History & Politics
    "World War II", "French Revolution", "Roman Empire", "Democracy",
    # Culture & Society
    "Climate change", "Philosophy of mind", "Renaissance",
    "Human evolution", "Vaccine",
    # Countries & Cities
    "United States", "China", "Paris", "Tokyo", "New York City" , "London", "Berlin", "Sydney", "Moscow", "Rio de Janeiro"
]

# Section to stop scraping at
END_SECTIONS = {"See also", "References", "External links", "Further reading", "Notes", "Bibliography", "Sources","Filmography", "Discography", "Works", "Publications", "Awards", "Honors", "Legacy", "Impact", "Reception", "Criticism", "Controversies","Recognition", "Obituaries", "Selected works","Honours"}

# Paragraph quality filter
def get_paragraphs(page: wiki.WikipediaPage) -> list[str]:
    paragraphs = page.text.split('\n\n')
    result = []
    for p in paragraphs:
        p = p.strip()
        
        # stop at the end sections
        if p in END_SECTIONS:
            logging.info(f"Reached end section in page '{page.title}'")
            break
        
        # Too short
        if len(p)< MIN_PARA_LENGTH:
            continue
        
        # Starts with lowercase (likely a continuation of previous paragraph)
        if p and p[0].islower():
            continue
        
        # Doesn't end with a period (likely a list item or heading)
        if len(p) >=3 and not p.endswith('.'):
            continue
        
        # Likely a citation or reference
        if any(tag in p for tag in ['[', ']', '(', ')', 'doi', 'ISBN', 'PMID', 'arXiv', 'Bibcode', 'ISSN']):
            continue
        
        result.append(p)
        
    return result

# Link crawler
def get_article_links(page: wiki.WikipediaPage) -> list[str]:
    return [title for title, linked_page in page.links.items() if linked_page.namespace == 0]


def enqueue_links(page: wiki.WikipediaPage, crawl_stack: list[str],seen: set[str]):
    all_links = get_article_links(page)
    random.shuffle(all_links)  # Randomize link order for diversity
    count = 0
    for link in all_links:
        if count >= MAX_LINKS_PER_PAGE:
                break
        if link not in seen:
            crawl_stack.append(link)
            seen.add(link)
            count += 1
            logging.info(f"Enqueued link: {link}")
            
# Paragraph sampler
def sample_paragraphs(page_title: str,page: wiki.WikipediaPage) -> list[dict]:
    paragraphs = get_paragraphs(page)
    if not paragraphs:
        logging.warning(f"No valid paragraphs found in page '{page_title}'")
        return []
    
    sampled = random.sample(paragraphs, min(MAX_DATA_PER_PAGE, len(paragraphs)))
    return [{"text": p, "source": page_title, "label":0} for p in sampled]

# File writer
def append_to_jsonl(data: list[dict]):
    with open(SCRAPE_FILE, 'a', encoding='utf-8') as f:
        for item in data:
            json.dump(item, ensure_ascii=False, fp=f)
            f.write('\n')
            
# Progess Display
def print_progress(n_data: int, stack_size: int) ->None:
    bar_len = 30
    filled = int(bar_len * n_data / N_DATA_TARGET)
    bar = "█" * filled + "░" * (bar_len - filled)
    pct = (n_data / N_DATA_TARGET) * 100
    print(f"\rProgress: [{bar}] {n_data}/{N_DATA_TARGET} paragraphs - ({pct:.2f}%) - Stack: {stack_size}", end='', flush=True)
    
# Main crawler loop
def main():
    crawl_stack = SEED_PAGES.copy()
    random.shuffle(crawl_stack)
    seen = set(crawl_stack)
    n_data = 0
    n_pages = 0
    consecutive_errors = 0
    
    logging.info(f"Starting scraper with Target: {N_DATA_TARGET} paragraphs")
    logging.info(f"Output file: {SCRAPE_FILE}")
    print(f"Starting scraper with target: {N_DATA_TARGET} paragraphs")
    
    while crawl_stack and n_data < N_DATA_TARGET:
        page_title = crawl_stack.pop(random.randint(0, len(crawl_stack)-1))  # Randomly pop for diversity
        try:
            logging.info(f"Processing page: {page_title}")
            page = WIKIPEDIA.page(page_title)
            if not page.exists():
                logging.warning(f"Page '{page_title}' does not exist")
                continue
            
            enqueue_links(page, crawl_stack, seen)
            
            paragraphs = sample_paragraphs(page_title,page)
            if paragraphs:
                append_to_jsonl(paragraphs)
                n_data += len(paragraphs)
                n_pages += 1
                consecutive_errors = 0  # Reset error count on successful page processing
                
                logging.info(f"Added {len(paragraphs)} paragraphs from '{page_title}' (Total: {n_data})")
            
            
            print_progress(n_data, len(crawl_stack))
            
        except (Timeout, ConnectionError) as e:
            logging.error(f"Network error while processing '{page_title}': {e}")
            crawl_stack.append(page_title)  # Re-enqueue for retry
            consecutive_errors += 1
            time.sleep(2 ** consecutive_errors ) 
            
        except ConnectionError:
            logging.error(f"Connection error while processing '{page_title}'")
            crawl_stack.append(page_title)  # Re-enqueue for retry
            consecutive_errors += 1
            time.sleep(2 ** consecutive_errors )
                
        except Exception as e:
            logging.error(f"Error processing '{page_title}': {e}")
            continue
    
    print("\nScraping complete!")  
    
if __name__ == "__main__":
    main()      
                