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

def interactive_menu():
    """Display an interactive menu for the domain checker."""
    while True:
        print(f"\n{Fore.CYAN}╔═══════════════════════════════════════════════════════╗{Style.RESET_ALL}")
        print(f"{Fore.CYAN}║ {Fore.YELLOW}AI Automation Agency Domain Availability Checker {Fore.CYAN}      ║{Style.RESET_ALL}")
        print(f"{Fore.CYAN}╚═══════════════════════════════════════════════════════╝{Style.RESET_ALL}")
        
        stats = get_database_stats()
        
        print(f"\n{Fore.YELLOW}Database Statistics:{Style.RESET_ALL}")
        print(f"Total domains checked: {stats['total_checked']}")
        print(f"Available domains: {stats['available']}")
        print(f"Domains in queue: {stats['in_queue']}")
        
        print(f"\n{Fore.CYAN}Menu Options:{Style.RESET_ALL}")
        print("1. Check a batch of domains from queue")
        print("2. Add new domains to the queue")
        print("3. Show all available domains")
        print("4. Add custom domains to check")
        print("5. Exit")
        
        choice = input("\nEnter your choice (1-5): ")
        
        if choice == '1':
            limit = input("How many domains to check? [10]: ") or "10"
            results = check_domains_batch(int(limit))
            
            if results:
                # Sort results - available domains first
                results.sort(key=lambda x: "0" if "Available" in x[1] else "1")
                print("\n")
                print(tabulate(results, headers=["Domain", "Status", "Est. Price (USD/year)"], tablefmt="grid"))
            else:
                print(f"\n{Fore.YELLOW}No domains in queue to check. Add some with option 2 or 4.{Style.RESET_ALL}")
        
        elif choice == '2':
            added = add_new_domains_to_check()
            print(f"\n{Fore.GREEN}Added {added} new domains to the check queue.{Style.RESET_ALL}")
        
        elif choice == '3':
            available_domains = get_all_available_domains()
            
            if available_domains:
                formatted_results = []
                for domain, price in available_domains:
                    formatted_results.append([
                        domain, 
                        f"{Fore.GREEN}Available{Style.RESET_ALL}", 
                        f"{Fore.GREEN}${price}{Style.RESET_ALL}"
                    ])
                
                print("\n")
                print(tabulate(formatted_results, headers=["Domain", "Status", "Est. Price (USD/year)"], tablefmt="grid"))
                print(f"\n{Fore.YELLOW}Found {len(available_domains)} available domains.{Style.RESET_ALL}")
            else:
                print(f"\n{Fore.YELLOW}No available domains found in the database.{Style.RESET_ALL}")
        
        elif choice == '4':
            print("\nEnter domain names to check, one per line.")
            print("Format: just the domain name without TLD (e.g., 'mydomain')")
            print("Type 'done' on a new line when finished.")
            
            custom_domains = []
            while True:
                domain_input = input("> ")
                if domain_input.lower() == 'done':
                    break
                
                if domain_input and '.' not in domain_input:
                    for tld in TLDS:
                        custom_domains.append(f"{domain_input}.{tld}")
            
            if custom_domains:
                added = add_domains_to_queue(custom_domains)
                print(f"\n{Fore.GREEN}Added {added} custom domains to the check queue.{Style.RESET_ALL}")
            else:
                print(f"\n{Fore.YELLOW}No valid domains entered.{Style.RESET_ALL}")
        
        elif choice == '5':
            print(f"\n{Fore.GREEN}Goodbye!{Style.RESET_ALL}")
            break
        
        else:
            print(f"\n{Fore.RED}Invalid choice. Please select 1-5.{Style.RESET_ALL}")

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