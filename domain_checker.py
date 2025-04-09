#!/usr/bin/env python3
import time
import sys
import whois
import socket
import sqlite3
import os
from datetime import datetime, timedelta
from tabulate import tabulate
from colorama import Fore, Style, init
from itertools import combinations, permutations
from concurrent.futures import ThreadPoolExecutor
import threading
from contextlib import contextmanager
from functools import lru_cache

# Initialize colorama for cross-platform colored terminal text
init()

# Add at the top of the file
_local = threading.local()
_lock = threading.Lock()

# Domain names to try
BASE_DOMAINS = [
    # Top performing options from previous check
    "aiautomationgenius",
    "intelligentworkflowai",
    "aiworkflowpro",
    "smartaiautomation",
    
    # Shorter, brandable options
    "aiboost",
    "aihive",
    "automia",
    "automiq",
    "automazing",
    "fluxai",
    "aivantage",
    "aizenith",
    "floway",
    "proflow"
]

# TLDs to check
TLDS = [
    "com",
    "ai",
    "io"
]

# Common domain name prefixes and suffixes
PREFIXES = ["get", "try", "my", "the", "go", "use"]
SUFFIXES = ["app", "hq", "pro", "io", "ai", "hub", "lab", "tech"]

# Approximate price data based on common registrars
PRICE_DATA = {
    "com": 12.99,
    "ai": 79.99,
    "io": 39.99,
    "agency": 19.99
}

# SQLite database setup
DB_FILE = "domain_registry.db"

@contextmanager
def get_db_connection():
    """Thread-safe database connection pool."""
    if not hasattr(_local, 'connection'):
        with _lock:
            _local.connection = sqlite3.connect(DB_FILE)
    try:
        yield _local.connection
    except Exception as e:
        _local.connection.rollback()
        raise e

def init_database():
    """Initialize the SQLite database with necessary tables if they don't exist."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    # Create tables if they don't exist
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS domains (
        domain TEXT PRIMARY KEY,
        available BOOLEAN,
        last_checked TIMESTAMP,
        estimated_price REAL
    )
    ''')
    
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS domain_queue (
        domain TEXT PRIMARY KEY,
        added_on TIMESTAMP
    )
    ''')
    
    conn.commit()
    conn.close()

def is_domain_in_database(domain):
    """Check if a domain has already been queried and is in our database."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    cursor.execute("SELECT domain, available, last_checked FROM domains WHERE domain = ?", (domain,))
    result = cursor.fetchone()
    
    conn.close()
    
    if result:
        # If the check is older than 30 days, consider it stale
        last_checked = datetime.fromisoformat(result[2])
        if datetime.now() - last_checked > timedelta(days=30):
            return False
        return True
    return False

def get_domain_status_from_db(domain):
    """Get the stored availability status of a domain from the database."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    cursor.execute("SELECT available, estimated_price FROM domains WHERE domain = ?", (domain,))
    result = cursor.fetchone()
    
    conn.close()
    
    if result:
        return result[0], result[1]
    return None, None

def save_domain_status(domain, available, price):
    """Save domain status to the database."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    now = datetime.now().isoformat()
    
    cursor.execute(
        "INSERT OR REPLACE INTO domains (domain, available, last_checked, estimated_price) VALUES (?, ?, ?, ?)",
        (domain, available, now, price)
    )
    
    # If the domain was in the queue, remove it now that it's been checked
    cursor.execute("DELETE FROM domain_queue WHERE domain = ?", (domain,))
    
    conn.commit()
    conn.close()

def add_domains_to_queue(domains):
    """Add domains to the check queue in batches."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        count = 0
        
        # Process in batches of 100
        batch_size = 100
        for i in range(0, len(domains), batch_size):
            batch = domains[i:i + batch_size]
            
            # Filter out existing domains in one query
            placeholders = ','.join('?' * len(batch))
            cursor.execute(f"""
                SELECT domain FROM domains 
                WHERE domain IN ({placeholders})
                AND last_checked > ?
            """, batch + [datetime.now() - timedelta(days=30)])
            
            existing = {row[0] for row in cursor.fetchall()}
            
            # Insert new domains in batch
            new_domains = [(d, now) for d in batch if d not in existing]
            if new_domains:
                cursor.executemany(
                    "INSERT OR IGNORE INTO domain_queue (domain, added_on) VALUES (?, ?)",
                    new_domains
                )
                count += len(new_domains)
        
        conn.commit()
    return count

def get_domains_from_queue(limit=20):
    """Get domains from the queue to check."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    cursor.execute("SELECT domain FROM domain_queue ORDER BY added_on LIMIT ?", (limit,))
    domains = [row[0] for row in cursor.fetchall()]
    
    conn.close()
    return domains

def add_new_domains_to_check():
    """Generate new domain combinations and add them to the queue."""
    all_domains = []
    for base in BASE_DOMAINS:
        for tld in TLDS:
            all_domains.append(f"{base}.{tld}")
    
    added = add_domains_to_queue(all_domains)
    return added

def check_domain_availability(domain):
    """
    Checks if a domain is available by using WHOIS lookup.
    Returns True if available, False if taken.
    """
    try:
        # Add timeout to avoid hanging on certain domains
        socket.setdefaulttimeout(5)
        domain_info = whois.whois(domain)
        
        # If we get WHOIS data with a creation date, the domain is registered
        if domain_info.creation_date or domain_info.registrar:
            return False
        
        # If server not found or no data returned, domain likely available
        return True
    except whois.parser.PywhoisError:
        # This typically means the domain is available
        return True
    except Exception as e:
        # For any other error, we'll assume the domain might be available
        print(f"\nError checking {domain}: {str(e)}")
        return True  # Optimistic assumption
    finally:
        # Prevent rate limiting by sleeping between requests
        time.sleep(1)

@lru_cache(maxsize=1000)
def get_domain_price(domain):
    """Cached version of domain price calculation."""
    tld = domain.split('.')[-1]
    base_price = PRICE_DATA.get(tld, 9.99)
    
    domain_name = domain.split('.')[0]
    if len(domain_name) < 8:
        base_price *= 1.5
    
    for keyword in ["ai", "auto", "smart", "boost", "pro"]:
        if keyword in domain_name:
            base_price *= 1.1
    
    return round(base_price, 2)

def check_domains_batch(limit=10):
    """Check a batch of domains from the queue and save results to database."""
    domains_to_check = get_domains_from_queue(limit)
    
    if not domains_to_check:
        return []
    
    results = []
    results_lock = threading.Lock()  # Thread-safe results list
    
    print(f"\nChecking {len(domains_to_check)} domains from queue...")
    
    def check_single_domain(domain):
        try:
            if is_domain_in_database(domain):
                available, price = get_domain_status_from_db(domain)
            else:
                available = check_domain_availability(domain)
                price = get_domain_price(domain)
                save_domain_status(domain, available, price)
            
            if not available:
                status = f"{Fore.RED}Taken{Style.RESET_ALL}"
                price_display = f"{Fore.RED}N/A{Style.RESET_ALL}"
            else:
                status = f"{Fore.GREEN}Available{Style.RESET_ALL}"
                price_display = f"{Fore.GREEN}${price}{Style.RESET_ALL}"
            
            with results_lock:
                results.append([domain, status, price_display])
                sys.stdout.write(f"\rChecked: {len(results)}/{len(domains_to_check)} domains")
                sys.stdout.flush()
                
        except Exception as e:
            print(f"\nError checking {domain}: {str(e)}")
    
    try:
        total = len(domains_to_check)
        bar_width = 40  # Fixed width for progress bar
        
        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(check_single_domain, domain) for domain in domains_to_check]
            
            # Show progress bar
            while True:
                completed = sum(1 for f in futures if f.done())
                percentage = completed / total
                filled_length = int(bar_width * percentage)
                empty_length = bar_width - filled_length
                
                # Create the bar with colors
                bar = (f"{Fore.GREEN}{'█' * filled_length}{Style.RESET_ALL}"
                      f"{Fore.WHITE}{'░' * empty_length}{Style.RESET_ALL}")
                
                # Show progress bar with percentage and count
                sys.stdout.write(f"\rProgress: |{bar}| {percentage:.1%} ({completed}/{total} domains)")
                sys.stdout.flush()
                
                if completed == total:
                    break
                time.sleep(0.1)
            
            print()  # New line after completion
                
    except KeyboardInterrupt:
        print(f"\n\n{Fore.YELLOW}Search cancelled by user. Saving results so far...{Style.RESET_ALL}")
    
    print("\n")
    return sorted(results, key=lambda x: "Available" in x[1], reverse=True)

def get_all_available_domains(tld=None, max_price=None, sort_by='price'):
    """
    Get all available domains from the database with filtering options.
    
    Args:
        tld (str): Filter by top-level domain (e.g., 'com', 'io', 'ai')
        max_price (float): Maximum price filter
        sort_by (str): Sort by 'price' or 'name'
    """
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    query = "SELECT domain, estimated_price FROM domains WHERE available = 1"
    params = []
    
    if tld:
        query += " AND domain LIKE ?"
        params.append(f"%.{tld}")
    
    if max_price:
        query += " AND estimated_price <= ?"
        params.append(max_price)
    
    if sort_by == 'price':
        query += " ORDER BY estimated_price"
    else:  # sort by name
        query += " ORDER BY domain"
    
    cursor.execute(query, params)
    results = cursor.fetchall()
    
    conn.close()
    
    return results

def get_queue_count():
    """Get count of domains in the queue."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    cursor.execute("SELECT COUNT(*) FROM domain_queue")
    count = cursor.fetchone()[0]
    
    conn.close()
    
    return count

def get_database_stats():
    """Get statistics about the domain database."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    cursor.execute("SELECT COUNT(*) FROM domains")
    total = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM domains WHERE available = 1")
    available = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM domain_queue")
    queue = cursor.fetchone()[0]
    
    conn.close()
    
    return {
        "total_checked": total,
        "available": available,
        "in_queue": queue
    }

def generate_domain_variations(keywords):
    """Generate domain name variations from a list of keywords."""
    keywords = [kw.lower().strip() for kw in keywords]
    variations = set()
    
    # Start with shorter combinations first (1-2 keywords)
    for r in range(1, min(3, len(keywords) + 1)):
        for combo in combinations(keywords, r):
            variations.add(''.join(combo))
    
    # Add prefixes to shorter combinations only
    short_variations = {v for v in variations if len(v) <= 12}
    for variation in short_variations:
        for prefix in PREFIXES:
            if len(prefix + variation) <= 15:  # Keep total length reasonable
                variations.add(f"{prefix}{variation}")
    
    # Add suffixes to shorter combinations only
    for variation in short_variations:
        for suffix in SUFFIXES:
            if len(variation + suffix) <= 15:  # Keep total length reasonable
                variations.add(f"{variation}{suffix}")
    
    # Add longer combinations only if they make sense
    for r in range(2, min(4, len(keywords) + 1)):
        for perm in permutations(keywords, r):
            combined = ''.join(perm)
            if len(combined) <= 15:  # Only add if reasonably short
                variations.add(combined)
            
            # Add hyphenated version only for 2-word combinations that are short
            if r == 2 and len('-'.join(perm)) <= 15:
                variations.add('-'.join(perm))
    
    # Filter variations by length and remove any with multiple hyphens
    variations = {v for v in variations if 3 <= len(v) <= 20 and v.count('-') <= 1}
    
    # Sort variations by length and presence of hyphens (shorter and non-hyphenated first)
    sorted_variations = sorted(variations, key=lambda x: (len(x), x.count('-')))
    
    # Generate full domain names with TLDs, prioritizing .com for shorter names
    domain_names = []
    for variation in sorted_variations:
        # Always try .com first for shorter names
        if len(variation) <= 10:
            domain_names.append(f"{variation}.com")
        
        # Add other TLDs
        for tld in TLDS:
            if tld != "com":  # Skip .com as it's already added for short names
                domain_names.append(f"{variation}.{tld}")
    
    return domain_names

def generate_and_queue_domains():
    """Interactive function to generate and queue domain names from keywords."""
    print(f"\n{Fore.CYAN}Domain Name Generator{Style.RESET_ALL}")
    print(f"{Fore.YELLOW}Enter keywords separated by spaces (e.g., 'smart ai workflow'){Style.RESET_ALL}")
    keywords_input = input(f"{Fore.CYAN}>{Style.RESET_ALL} ").strip()
    
    if not keywords_input:
        print(f"{Fore.RED}No keywords provided.{Style.RESET_ALL}")
        return
    
    keywords = keywords_input.split()
    print(f"\n{Fore.YELLOW}Generating domain variations from keywords: {Fore.CYAN}{', '.join(keywords)}{Style.RESET_ALL}")
    
    domains = generate_domain_variations(keywords)
    print(f"\n{Fore.GREEN}Generated {len(domains)} domain variations.{Style.RESET_ALL}")
    
    # Show preview of domains
    preview_limit = 10
    print(f"\n{Fore.YELLOW}Preview of first {preview_limit} domains:{Style.RESET_ALL}")
    for domain in domains[:preview_limit]:
        print(f"  {Fore.CYAN}- {domain}{Style.RESET_ALL}")
    
    if len(domains) > preview_limit:
        print(f"  {Fore.YELLOW}... and {len(domains) - preview_limit} more{Style.RESET_ALL}")
    
    # Ask user if they want to queue these domains for checking
    choice = input(f"\n{Fore.YELLOW}Would you like to queue these domains for availability checking? (y/n):{Style.RESET_ALL} ")
    if choice.lower() == 'y':
        added = add_domains_to_queue(domains)
        print(f"\n{Fore.GREEN}Added {added} new domains to the check queue.{Style.RESET_ALL}")
        print(f"{Fore.CYAN}You can check their availability using option 2 from the main menu.{Style.RESET_ALL}")
    else:
        print(f"\n{Fore.YELLOW}Domains were not queued.{Style.RESET_ALL}")

def display_available_domains():
    """Interactive function to display available domains with filtering options."""
    print(f"\n{Fore.CYAN}Available Domains Filter Options:{Style.RESET_ALL}")
    print(f"{Fore.YELLOW}1. Show all domains")
    print("2. Show only .com domains")
    print("3. Show only .io domains")
    print("4. Show only .ai domains")
    print("5. Filter by maximum price")
    print(f"6. Back to main menu{Style.RESET_ALL}")
    
    choice = input(f"\n{Fore.YELLOW}Select an option (1-6):{Style.RESET_ALL} ")
    
    tld = None
    max_price = None
    
    if choice == '2':
        tld = 'com'
    elif choice == '3':
        tld = 'io'
    elif choice == '4':
        tld = 'ai'
    elif choice == '5':
        try:
            max_price = float(input(f"{Fore.CYAN}Enter maximum price (USD):{Style.RESET_ALL} "))
        except ValueError:
            print(f"{Fore.RED}Invalid price. Showing all domains.{Style.RESET_ALL}")
    elif choice == '6':
        return
    
    # Ask for sort preference
    print(f"\n{Fore.CYAN}Sort Options:{Style.RESET_ALL}")
    print(f"{Fore.YELLOW}1. Sort by price (lowest first)")
    print(f"2. Sort by name{Style.RESET_ALL}")
    sort_choice = input(f"\n{Fore.YELLOW}Select sorting option (1-2):{Style.RESET_ALL} ")
    sort_by = 'name' if sort_choice == '2' else 'price'
    
    results = get_all_available_domains(tld, max_price, sort_by)
    
    if results:
        formatted_results = []
        for domain, price in results:
            formatted_results.append([
                domain,
                f"{Fore.GREEN}Available{Style.RESET_ALL}",
                f"{Fore.GREEN}${price}{Style.RESET_ALL}"
            ])
        
        print(f"\n{Fore.GREEN}Available Domains:{Style.RESET_ALL}")
        if tld:
            print(f"{Fore.YELLOW}Showing only .{tld} domains{Style.RESET_ALL}")
        if max_price:
            print(f"{Fore.YELLOW}Maximum price: ${max_price}{Style.RESET_ALL}")
        print(f"{Fore.YELLOW}Sorted by: {sort_by}{Style.RESET_ALL}")
        print(f"{Fore.YELLOW}Found {len(formatted_results)} domains{Style.RESET_ALL}\n")
        
        headers = ["Domain", "Status", "Est. Price"]
        print(tabulate(formatted_results, headers=headers, tablefmt="grid"))
    else:
        print(f"\n{Fore.YELLOW}No available domains found matching your criteria.{Style.RESET_ALL}")

def interactive_menu():
    """Display and handle the interactive menu."""
    while True:
        print(f"\n{Fore.CYAN}╔═══════════════════════════════════════════════════════╗{Style.RESET_ALL}")
        print(f"{Fore.CYAN}║ {Fore.YELLOW}Domain Name Generator and Availability Checker {Fore.CYAN}      ║{Style.RESET_ALL}")
        print(f"{Fore.CYAN}╚═══════════════════════════════════════════════════════╝{Style.RESET_ALL}")
        
        stats = get_database_stats()
        queue_count = get_queue_count()
        
        print(f"\n{Fore.YELLOW}Database Statistics:{Style.RESET_ALL}")
        print(f"Total domains checked: {stats['total_checked']}")
        print(f"Available domains: {Fore.GREEN}{stats['available']}{Style.RESET_ALL}")
        print(f"Domains in queue: {Fore.CYAN}{queue_count}{Style.RESET_ALL}")
        
        print(f"\n{Fore.CYAN}Menu Options:{Style.RESET_ALL}")
        print(f"{Fore.WHITE}1. Generate domain names from keywords")
        print("2. Check domains in queue")
        print("3. View all available domains")
        print("4. Add default domains to queue")
        print(f"5. View database stats")
        print(f"6. Exit{Style.RESET_ALL}")
        
        choice = input(f"\n{Fore.YELLOW}Select an option (1-6):{Style.RESET_ALL} ")
        
        if choice == '1':
            generate_and_queue_domains()
        elif choice == '2':
            if queue_count == 0:
                print(f"\n{Fore.YELLOW}No domains in queue. Use option 1 or 4 to add domains.{Style.RESET_ALL}")
                continue
            
            limit = int(input(f"\n{Fore.CYAN}How many domains to check? (default: 10):{Style.RESET_ALL} ") or "10")
            results = check_domains_batch(limit)
            
            if results:
                print(f"\n{Fore.GREEN}Results:{Style.RESET_ALL}")
                headers = ["Domain", "Status", "Est. Price"]
                print(tabulate(results, headers=headers, tablefmt="grid"))
            else:
                print(f"\n{Fore.YELLOW}No domains were checked.{Style.RESET_ALL}")
        elif choice == '3':
            display_available_domains()
        elif choice == '4':
            added = add_new_domains_to_check()
            print(f"\n{Fore.GREEN}Added {added} new domains to queue.{Style.RESET_ALL}")
        elif choice == '5':
            stats = get_database_stats()
            print(f"\n{Fore.YELLOW}Database Statistics:{Style.RESET_ALL}")
            print(f"Total Domains Checked: {stats['total_checked']}")
            print(f"Available Domains: {Fore.GREEN}{stats['available']}{Style.RESET_ALL}")
            print(f"Domains in queue: {Fore.CYAN}{stats['in_queue']}{Style.RESET_ALL}")
        elif choice == '6':
            print(f"\n{Fore.GREEN}Goodbye!{Style.RESET_ALL}")
            break
        else:
            print(f"\n{Fore.RED}Invalid choice. Please try again.{Style.RESET_ALL}")

def main():
    # Make sure database exists
    init_database()
    
    # Add initial set of domains to the queue if the queue is empty
    if get_queue_count() == 0:
        add_new_domains_to_check()
    
    # Start interactive menu
    interactive_menu()

if __name__ == "__main__":
    main() 