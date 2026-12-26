# LAN Watchdog tests

Run the complete suite from the project root with:

```bash
python -m unittest discover -s tests -v
```

The tests use `unittest` and `unittest.mock`. Each test database is created in a
temporary directory; the API test redirects the app's import-time database to
a temporary path before importing it. The suite does not start the monitor or
Waitress and does not require network access.
