### Configuration

Modify `NEWS_RETENTION_DAYS` in `main.py` to change how many days of news to keep (default: 7 days)

### Manual Archiving

Run archiving manually:

```bash
python archive_news.py --days 7
```

Options:

- `--days`: Days of news to keep in main database (default: 7)
- `--source`: Source database path (default: portfolio.db)
- `--backup`: Backup database path (default: backup/portfolio.db)

## TODO

- [ ] add small model that will predict next prices
- [ ] different accounts
