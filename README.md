# curlshot

Render HTTP requests as styled screenshots or CLI output.

## Requirements

- Python 3.10+
- Pillow (`pip install Pillow`) — only needed for PNG output
- curl in PATH

## Usage

```
curlshot google.com
curlshot http://example.com/api --title "API Call"
curlshot "curl -X POST http://example.com/login -d 'user=admin'" -o login.png
curlshot -k https://self-signed.example.com --title "TLS Test"
curlshot google.com --text
```

The `curl` prefix is optional — just pass a URL or hostname.

### Options

| Flag | Description |
|------|-------------|
| `--text` | Print as colorized CLI text instead of PNG |
| `--title`, `-t` | Screenshot title (default: auto from method + path) |
| `--output`, `-o` | Output PNG path (default: `curlshot_TIMESTAMP.png`) |
| `--body-lines`, `-b` | Number of response body lines to show (default: 0, shows truncation note) |
| `--font-size` | Font size in pixels (default: 14) |
| `--insecure`, `-k` | Allow insecure TLS connections |
| `--timeout` | Request timeout in seconds (default: 30) |
| `--truncate` | Truncate long header lines (bare=auto, or max chars) |

## Install

```
pip install Pillow
```

Then either add the directory to your PATH, or create an alias/batch file pointing to `curlshot.py`.
