# Domain Name Generator and Availability Checker

A powerful Python command-line tool for generating domain name variations and checking their availability. Features a colorful interactive interface, multi-threaded domain checking, and smart domain name generation from keywords.

## Features

### 🎯 Smart Domain Generation
- Generate domain variations from keywords
- Intelligent combination algorithms prioritizing shorter names
- Smart prefix/suffix additions (get-, try-, -app, -hub, etc.)
- Automatic filtering of impractical lengths
- Priority for memorable combinations

### 🔍 Domain Availability Checking
- Multi-threaded WHOIS lookups
- Support for multiple TLDs (.com, .io, .ai)
- Built-in rate limiting protection
- Real-time progress bar
- Colorized status output

### 💰 Price Estimation
- TLD-based pricing (.com: $12.99, .ai: $79.99, .io: $39.99)
- Premium pricing for shorter domains
- Value adjustments for premium keywords
- Cached calculations for performance

### 📊 Database Features
- SQLite-based persistent storage
- Domain availability caching
- Queue system for batch processing
- Comprehensive statistics tracking
- Filter and sort available domains

## Installation

1. Clone the repository:
```bash
git clone <repository-url>
cd domain-checker
```

2. Create a virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install required packages:
```bash
pip install -r requirements.txt
```

## Dependencies

- `python-whois`: Domain availability checking
- `tabulate`: Formatted table output
- `colorama`: Colored terminal interface
- `sqlite3`: Database storage (included with Python)

## Usage

Run the tool:
```bash
python domain_checker.py
```

### Main Menu Options

1. **Generate domain names from keywords**
   - Enter space-separated keywords
   - View generated variations
   - Queue domains for availability checking

2. **Check domains in queue**
   - Multi-threaded availability checking
   - Real-time progress bar
   - Price estimates for available domains

3. **View all available domains**
   - Filter by TLD (.com, .io, .ai)
   - Filter by maximum price
   - Sort by price or name
   - Colorized availability status

4. **Add default domains to queue**
   - Queue pre-configured domain list
   - Includes AI/automation focused domains

5. **View database stats**
   - Total domains checked
   - Available domains count
   - Current queue size

### Example Usage

Generate domains from keywords:
```
> Select an option (1-6): 1
> Enter keywords separated by spaces: smart ai workflow

Generating domain variations from keywords: smart, ai, workflow
Generated 45 domain variations.

Preview of first 10 domains:
  - smartai.com
  - aiflow.com
  - smartaiflow.io
  - getsmartai.com
  ...
```

## Technical Details

### Domain Generation Algorithm
- Prioritizes combinations of 1-2 keywords
- Limits domain length (3-20 characters)
- Adds prefixes/suffixes to shorter names only
- Intelligent hyphenation for readability
- Sorts by length and simplicity

### Database Schema
```sql
CREATE TABLE domains (
    domain TEXT PRIMARY KEY,
    available BOOLEAN,
    last_checked TIMESTAMP,
    estimated_price REAL
);

CREATE TABLE domain_queue (
    domain TEXT PRIMARY KEY,
    added_on TIMESTAMP
);
```

### Performance Features
- Multi-threaded domain checking (5 workers)
- Connection pooling for database operations
- LRU cache for price calculations
- Batch database operations
- 30-day availability cache

## Best Practices

1. **Domain Generation**
   - Use 2-3 relevant keywords
   - Keep keywords short and memorable
   - Consider brand-friendly combinations

2. **Availability Checking**
   - Check in batches of 10-20 domains
   - Allow for rate limiting delays
   - Review results before purchasing

3. **Price Considerations**
   - .com domains are typically cheapest
   - Short domains command premium prices
   - Consider TLD reputation for your use case

## Contributing

1. Fork the repository
2. Create your feature branch
3. Commit your changes
4. Push to the branch
5. Create a Pull Request

## License

MIT License - See LICENSE file for details

## Acknowledgments

- Uses python-whois for domain checking
- Colorful CLI with colorama
- Efficient database operations with SQLite
- Multi-threaded processing for performance 