# OCI A1 Always Free autolaunch

Claims Oracle Cloud Always Free `VM.Standard.A1.Flex` capacity for `main-server` at **1 OCPU / 6 GB** in `ap-hyderabad-1` (AD-1), without upgrading to Pay As You Go.

Runs every 15 minutes on GitHub Actions. Once `main-server` exists, it does nothing further — resizing or adding more capacity is done manually.

## Secrets (private repo)
- `OCI_TENANCY`, `OCI_USER`, `OCI_FINGERPRINT`, `OCI_API_KEY` (PEM contents)

## Manual trigger
GitHub → Actions → "OCI A1 Always Free autolaunch" → Run workflow.

## Cleanup
Once the VM is claimed, delete the API key in Oracle Console → Profile → Tokens and keys, and disable or delete this repo (and its secrets).
