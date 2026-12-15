# USDA Wholesale Pork Demand Index

An interactive page that tracks wholesale pork demand at the primal level (belly, ham, loin and
other pork) using data from USDA's mandatory price reports. It applies a quantity-based demand
index (Bekkerman et al., 2019; McKendree et al., 2020; Butcher & Schulz, 2025) calculated with inverse demand flexibilities (Luke et al., 2024).

> This is an independent project built on publicly available data. It is not
> affiliated with or endorsed by the U.S. Department of Agriculture.

![Pork demand index screenshot: monthly composite and primal indexes, 2022 = 100](docs/screenshot.png)

## Credits

Claude Opus 5.5 was used in the development of this tool.

## Data Sources

USDA AMS Livestock Mandatory Reporting
([LMR datamart](https://mpr.datamart.ams.usda.gov/), no API key needed), FOB plant:

| Source in the page | Report | Datamart slug | History | Primal values | Primal pounds |
|---|---|---|---|---|---|
| Comprehensive sales | LM_PK680, weekly | 2680 | May 2019 – | published | published |
| Negotiated sales | LM_PK610, weekly | 2500 | Sep 2013 – | published | published |
| Daily negotiated, afternoon | LM_PK602, daily | 2498 | Jan 2013 – | published | summed from cut detail |

The daily report publishes no pounds by primal, so a day's primal volume is the sum of
`total_pounds` over the cuts in that primal's section (Loin, Butt, Picnic, Ham, Belly,
Sparerib Cuts). Over a week this comes to about 95% of the weekly report's primal volume.
Days with no trades for some primal are dropped.

Not included:
- **LM_PK601** (daily, morning) is not on the datamart or the MyMarketNews API; it is a
  partial-day snapshot of the trades LM_PK602 covers.
- **Formula, forward and export sales** (LM_PK620, LM_PK630, LM_PK640) report pounds by
  primal and prices by cut, but no primal values. Their pounds are part of the
  comprehensive report.

USDA publishes no monthly or annual pork primal reports. Weekly, monthly, quarterly
and annual values are built from the weekly or daily reports: prices are
volume-weighted averages, quantities are period means.

Deflation and per-capita adjustments use FRED `CPIAUCSL` (CPI-U) and `POPTHM`
(U.S. resident population).

## Method

For primal $i$ in period $t$, with base period $b$:

$$
I_{it} = \frac{Q_{it}}{Q_{ib} + \left[Q_{ib} \times \left(\frac{P_{it} − P_{ib}}{P_{ib}}\right) \times η_i \right]} \times 100
$$

where $P$ is the primal value, $Q$ is the quantity and $\eta = \frac{1}{f}$ is the elasticity implied by the own-quantity inverse demand
flexibility (Luke et al. 2024, Table 3: belly −0.881, ham −0.966, loin −1.023, other pork
−0.923). By Houck (1965), the implied elasticity $\eta = \frac{1}{f}$ is the least elastic own-price response consistent with
the flexibility. The page also offers a constant-elasticity form, also quantity-based and not from
either paper, which is more consistent over long horizons because a different base
year only rescales each primal's index,
and a composite weighted by base-year expenditure shares. The Notes section of the page
gives the equations, data notes and references in full.

## Files

| File | Purpose |
|---|---|
| `index.html` | The page: all computation runs in the browser |
| `build_data.py` | Fetches the USDA and FRED data and writes `data/data.json` (stdlib only; uses `curl`) |
| `serve.py` | Serves `index.html` and `data/data.json` only, optionally under a URL prefix |
| `refresh_data.sh` | Daily cron job: rebuild, check, and atomically replace `data/data.json` |
| `Dockerfile`, `pork-demand-viz.service` | Container image and systemd unit |

## Usage

```bash
python3 build_data.py        # writes data/data.json (a few minutes)
python3 serve.py             # http://127.0.0.1:8054/
```

`serve.py` reads `PORT`, `BIND`, `URL_PREFIX` and `DATA_DIR` from the environment.
`data.json` is read on every request, so a refresh needs no restart.

## Deployment (Docker + systemd + Tailscale)

The included `Dockerfile` and `pork-demand-viz.service` are set up for self-hosting on a
home server with public access via [Tailscale Funnel](https://tailscale.com/kb/1223/funnel).

### Build and run with Docker

```bash
docker build -t pork-demand-viz .

# One-time: fetch data into ./data (a few minutes; no API key needed)
mkdir -p data
docker run --rm -v "$(pwd)/data:/app/data" pork-demand-viz python build_data.py

# Run the page: serves index.html and data/data.json, read-only
docker run -d \
  --name pork-demand-viz \
  -p 127.0.0.1:8054:8054 \
  -v "$(pwd)/data:/app/data:ro" \
  pork-demand-viz
```

To serve under a sub-path (for example several dashboards sharing one Funnel port),
add `-e URL_PREFIX=/pork-demand/` and point the Funnel mount at
`http://127.0.0.1:8054/pork-demand/`.

> **Podman users:** local images are fully qualified — reference the image as
> `localhost/pork-demand-viz:latest` and pass `--pull=never`.

### systemd service

The unit file hardcodes the repo path (`/home/user/pork-demand-viz`)
and `User=user` — edit both to match your machine, then:

```bash
sudo cp pork-demand-viz.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now pork-demand-viz
```

### Data refresh

LM_PK602 is published every trading day and the weekly reports once a week, so a cron
job runs daily:

```bash
# Example crontab entry — 5:30am every day
30 5 * * * /path/to/pork-demand-viz/refresh_data.sh
```

Each run re-fetches the full history (a few minutes) and replaces `data/data.json`
only if the new file passes basic checks (every source present, no fewer rows than
before); otherwise the old file stays. `serve.py` reads `data.json` on every request,
so no service restart, and no sudo, is needed. Output is logged to `~/logs/`.

### Embedding in Google Sites

1. Expose the page publicly via Tailscale Funnel
2. In Google Sites: **Insert → Embed → By URL** → paste the Funnel URL
3. All filter state is kept in the browser's local storage (not URL query params), which is required for Google Sites embedding

## Requirements

Python 3.9+ and `curl`. The container image uses Python 3.12.

## References

- Bekkerman, A., Brester, G.W. & Tonsor, G.T. (2019). An alternative approach to
  measuring demand changes in meat markets. *Food Policy* 83: 217–226.
- Butcher, E., & Schulz, L.L. (2025). Production dynamics and disruption responses in the pork supply chain: A structural model of hog and pig markets. *Journal of Agricultural and Applied Economics* 57(4): 633-655.
- Houck, J.P. (1965). The relationship of direct price flexibilities to direct price
  elasticities. *Journal of Farm Economics* 47(3): 789–792.
- Luke, J.R., Tonsor, G.T. & Brown, D.S. (2024). Wholesale pork demand: Understanding
  primal-level heterogeneity. *Journal of Commodity Markets* 34: 100402.
- McKendree, M.G.S., Tonsor, G.T., Schroeder, T.C. & Hendricks, N.P. (2020). Impacts of
  retail and export demand on United States cattle producers. *American Journal of
  Agricultural Economics* 102(3): 866–883.

## License

MIT
