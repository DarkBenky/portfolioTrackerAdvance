#!/usr/bin/env python3

import argparse
from db_manager import archive_old_news

def main():
    parser = argparse.ArgumentParser(description='Archive old news data to backup database')
    parser.add_argument('--days', type=int, default=7, 
                       help='Number of days of news to keep in main database (default: 7)')
    parser.add_argument('--source', type=str, default='portfolio.db',
                       help='Path to source database (default: portfolio.db)')
    parser.add_argument('--backup', type=str, default='backup/portfolio.db',
                       help='Path to backup database (default: backup/portfolio.db)')
    
    args = parser.parse_args()
    
    print(f"Archiving news older than {args.days} days...")
    print(f"Source: {args.source}")
    print(f"Backup: {args.backup}")
    
    try:
        count = archive_old_news(
            days_to_keep=args.days,
            source_db=args.source,
            backup_db=args.backup
        )
        print(f"\nArchiving complete!")
    except Exception as e:
        print(f"\nError during archiving: {e}")
        return 1
    
    return 0

if __name__ == "__main__":
    exit(main())
