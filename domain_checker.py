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

# Initialize colorama for cross-platform colored terminal text
init()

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
    """Add domains to the check queue if they aren't already in the database."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    now = datetime.now().isoformat()
    count = 0
    
    for domain in domains:
        # Check if the domain is already in our database and recently checked
        if not is_domain_in_database(domain):
            # Check if it's already in the queue
            cursor.execute("SELECT domain FROM domain_queue WHERE domain = ?", (domain,))
            if not cursor.fetchone():
                cursor.execute(
                    "INSERT INTO domain_queue (domain, added_on) VALUES (?, ?)",
                    (domain, now)
                )
                count += 1
    
    conn.commit()
    conn.close()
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

def get_domain_price(domain):
    """
    Returns an estimated price for the domain.
    """
    tld = domain.split('.')[-1]
    base_price = PRICE_DATA.get(tld, 9.99)
    
    # Premium domains cost more
    domain_name = domain.split('.')[0]
    if len(domain_name) < 8:
        # Shorter names are more valuable
        base_price *= 1.5
    
    # Add premium for certain valuable keywords
    premium_keywords = ["ai", "auto", "smart", "boost", "pro"]
    for keyword in premium_keywords:
        if keyword in domain_name:
            base_price *= 1.1
    
    return round(base_price, 2)

def check_domains_batch(limit=10):
    """Check a batch of domains from the queue and save results to database."""
    # Get domains from queue
    domains_to_check = get_domains_from_queue(limit)
    
    if not domains_to_check:
        return []
    
    results = []
    
    print(f"\nChecking {len(domains_to_check)} domains from queue...")
    
    try:
        # Check each domain
        for i, domain in enumerate(domains_to_check):
            sys.stdout.write(f"\rChecking: {domain} [{i+1}/{len(domains_to_check)}]")
            sys.stdout.flush()
            
            # Check if already in database first (shouldn't be, but just in case)
            if is_domain_in_database(domain):
                available, price = get_domain_status_from_db(domain)
            else:
                available = check_domain_availability(domain)
                price = get_domain_price(domain)
                save_domain_status(domain, available, price)
            
            # For display
            if not available:
                status = f"{Fore.RED}Taken{Style.RESET_ALL}"
                price_display = f"{Fore.RED}N/A{Style.RESET_ALL}"
            else:
                status = f"{Fore.GREEN}Available{Style.RESET_ALL}"
                price_display = f"{Fore.GREEN}${price}{Style.RESET_ALL}"
            
            results.append([domain, status, price_display])
    except KeyboardInterrupt:
        print(f"\n\n{Fore.YELLOW}Search cancelled by user. Saving results so far...{Style.RESET_ALL}")
    
    return results

def get_all_available_domains():
    """Get all available domains from the database."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    cursor.execute("SELECT domain, estimated_price FROM domains WHERE available = 1 ORDER BY estimated_price")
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
    
    # Direct combinations of keywords
    for r in range(1, len(keywords) + 1):
        for combo in combinations(keywords, r):
            variations.add(''.join(combo))
    
    # Add prefixes
    for variation in list(variations):
        for prefix in PREFIXES:
            variations.add(f"{prefix}{variation}")
    
    # Add suffixes
    for variation in list(variations):
        for suffix in SUFFIXES:
            variations.add(f"{variation}{suffix}")
    
    # Prioritize shorter combinations first
    for r in range(2, min(4, len(keywords) + 1)):
        for perm in permutations(keywords, r):
            # Add without separator as primary option
            variations.add(''.join(perm))
            # Add hyphenated version as lower priority (may be filtered out later)
            if len('-'.join(perm)) <= 15:  # Only add hyphenated if reasonably short
                variations.add('-'.join(perm))
    
    # Filter out variations that are too long or too short
    variations = {v for v in variations if 3 <= len(v) <= 63}
    
    # Generate full domain names with TLDs
    domain_names = set()
    for variation in variations:
        for tld in TLDS:
            domain_names.add(f"{variation}.{tld}")
    
    return sorted(list(domain_names))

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
            results = get_all_available_domains()
            if results:
                formatted_results = []
                for domain, price in results:
                    formatted_results.append([
                        domain,
                        f"{Fore.GREEN}Available{Style.RESET_ALL}",
                        f"{Fore.GREEN}${price}{Style.RESET_ALL}"
                    ])
                print(f"\n{Fore.GREEN}Available Domains:{Style.RESET_ALL}")
                headers = ["Domain", "Status", "Est. Price"]
                print(tabulate(formatted_results, headers=headers, tablefmt="grid"))
            else:
                print(f"\n{Fore.YELLOW}No available domains found in database.{Style.RESET_ALL}")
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