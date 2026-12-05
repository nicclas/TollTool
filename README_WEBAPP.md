# MapNet Web App — Localhost & Ubuntu Production Deployment Guide

## Run Locally (Windows / macOS / Linux)

```bash
python app.py output2026
```

Then open **http://127.0.0.1:5050** in your browser.

Environment variables (optional):
- `MAPNET_DATA_DIR` — path to extracted CSV folder (default: `./output`, or pass folder as CLI arg `python app.py output2026`)
- `MAPNET_HOST` — bind address (default: `127.0.0.1`)
- `MAPNET_PORT` — port (default: `5050`)
- `MAPNET_DEBUG` — `1` or `0` (default: `1`)
- `CARTO_API_KEY` — optional Carto raster basemap API key (leave unset to use public Carto basemap tiles without a key, or set via environment variable)

---

## 1. Files to Upload to Your Production Server

Upload the following to e.g. `/opt/mapnet`:

```text
/opt/mapnet/
├── app.py
├── ue_solver.py
├── requirements.txt
├── templates/
│   └── index.html
├── static/
│   ├── app.js
│   └── style.css
└── output2026/                  # Active model data folder (or also output/ if needed)
    ├── metadata.csv
    ├── nodes.csv
    ├── zones.csv
    ├── link_types.csv
    ├── links.csv
    ├── link_geometry.csv
    ├── connectors.csv
    ├── turns.csv
    ├── truck_link_penalties.csv
    ├── vdf_parameters.csv
    ├── zone_polygons.geojson
    ├── matrices_index.csv
    ├── matrices/                # All matrix_*_wide.csv and matrix_*_long.csv files
    ├── bookmarks.json           # (optional, if you want to keep saved bookmarks)
    └── _backups/                # (optional; created automatically on first edit/apply)
```

**Not needed on the production server:**
- `.ver` binary files, PDF/XML documentation
- `extract_ver.py`, `extract_ver24.py`, `build_timeperiod_matrices.py`, `verify_extraction.py`
- `output2026/zone_polygons copy.geojson` (your local backup)
- `output2026/_ue_last_result.json` (temporary UE cache)

*(If you want the server to start from clean original `.ver` volumes rather than a previous UE run, either click **Restore Backups** before uploading or exclude `_ue_state.json` and copy fresh CSVs from `_backups/`.)*

---

## 2. Install Dependencies on Ubuntu

```bash
sudo apt update && sudo apt install -y python3-venv nginx
cd /opt/mapnet
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
```

`requirements.txt` installs: `flask`, `pyproj`, `numpy`, `scipy`, `gunicorn`.

---

## 3. Create & Start the systemd Service

Create `/etc/systemd/system/mapnet.service`:

```ini
[Unit]
Description=MapNet PTV Visum Web App
After=network.target

[Service]
User=www-data
Group=www-data
WorkingDirectory=/opt/mapnet
Environment="MAPNET_DATA_DIR=/opt/mapnet/output2026"
Environment="MAPNET_DEBUG=0"
ExecStart=/opt/mapnet/.venv/bin/gunicorn --workers 1 --threads 4 --timeout 300 --bind 127.0.0.1:8000 app:app
Restart=always

[Install]
WantedBy=multi-user.target
```

> **Why these Gunicorn flags matter:**
> - `--workers 1 --threads 4` serves concurrent browser requests while preventing multi-process CSV write races.
> - `--timeout 300` prevents Gunicorn's default 30-second timeout from killing long Frank–Wolfe User Equilibrium runs.

Set write permissions on the data folder and start the service:

```bash
sudo chown -R www-data:www-data /opt/mapnet/output2026
sudo systemctl daemon-reload
sudo systemctl enable --now mapnet
sudo systemctl status mapnet
```

---

## 4. Configure Nginx Reverse Proxy (with Live UE Streaming)

Create `/etc/nginx/sites-available/mapnet`:

```nginx
server {
    listen 80;
    server_name your-domain-or-ip;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # Required so Frank-Wolfe UE iterations stream live without buffering/timeouts
        proxy_buffering off;
        proxy_read_timeout 300s;
    }
}
```

Enable and reload Nginx:

```bash
sudo ln -sf /etc/nginx/sites-available/mapnet /etc/nginx/sites-enabled/mapnet
sudo nginx -t && sudo systemctl reload nginx
```

*(Optional HTTPS: `sudo certbot --nginx -d your-domain` once DNS points to the server.)*
