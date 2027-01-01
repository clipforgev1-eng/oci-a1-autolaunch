# OCI A1 Always Free autolaunch

Claims Oracle Cloud Always Free `VM.Standard.A1.Flex` capacity for `main-server` at **1 OCPU / 6 GB** in `ap-hyderabad-1` (AD-1), without upgrading to Pay As You Go.

## How it runs
- GitHub Actions schedule: hourly (`0 * * * *`).
- Each run retries every ~90 seconds for ~45 minutes (~30 launch attempts per run).
- Monthly GitHub minutes stay around 1,080–1,400, inside the free 2,000 minutes for a private repo.
- Once `main-server` exists, runs exit immediately with `ALREADY EXISTS`.

## Secrets (private repo)
- `OCI_TENANCY`, `OCI_USER`, `OCI_FINGERPRINT`, `OCI_API_KEY` (PEM contents)

## Manual trigger
GitHub → Actions → "OCI A1 Always Free autolaunch" → Run workflow.

## Cleanup
Once the VM is claimed, delete the API key in Oracle Console → Profile → Tokens and keys, and disable or delete this repo (and its secrets).
