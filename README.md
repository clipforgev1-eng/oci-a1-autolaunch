# OCI A1 Always Free autolaunch

Claims Oracle Cloud Always Free `VM.Standard.A1.Flex` capacity in `ap-hyderabad-1` (AD-1) without upgrading to Pay As You Go.

## Strategy
1. Launch `main-server` at **1 OCPU / 6 GB** (easier to catch scarce A1 capacity).
2. On a later 15-minute tick, stop the instance, resize in place to **2 OCPU / 12 GB**, and start it.
3. Once running at 2 OCPU / 12 GB, subsequent runs do nothing. If a resize fails, it restores 1 OCPU / 6 GB and keeps the VM running.

## Secrets (private repo)
- `OCI_TENANCY`, `OCI_USER`, `OCI_FINGERPRINT`, `OCI_API_KEY` (PEM contents)

## Manual trigger
GitHub → Actions → "OCI A1 Always Free autolaunch" → Run workflow.

## Cleanup
After the VM is running at 2 OCPU / 12 GB, delete the API key in Oracle Console → Profile → Tokens and keys, and delete this repo (or disable the workflow) to avoid leaving credentials around.
