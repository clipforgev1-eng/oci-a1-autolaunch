"""Claim Oracle Always Free A1 capacity for main-server at 1 OCPU / 6 GB.

Runs from GitHub Actions once an hour and retries internally for ~45 minutes
(every 90 seconds) until capacity appears. That keeps GitHub Actions usage
inside the free 2,000 minutes/month for a private repo while making far more
launch attempts than a short 15-minute cron would.
"""

import os
import random
import sys
import time

import oci
from oci.exceptions import ServiceError

TENANCY = os.environ["OCI_TENANCY"]
USER = os.environ["OCI_USER"]
FINGERPRINT = os.environ["OCI_FINGERPRINT"]
API_KEY = os.environ["OCI_API_KEY"].strip()

REGION = "ap-hyderabad-1"
COMPARTMENT = TENANCY  # root compartment
AD = "Npix:AP-HYDERABAD-1-AD-1"
SUBNET_ID = "ocid1.subnet.oc1.ap-hyderabad-1.aaaaaaaaha2ij7ehzak7ck7fzjutbhvs6jjnaznsj3xodup5kyzzulz2i6da"
IMAGE_ID = "ocid1.image.oc1.ap-hyderabad-1.aaaaaaaahanfxvzochplaqwhktvpmxglwbpifqxqyrjtdyipgtcg47gacpva"
NAME = "main-server"
OCPUS = 2
MEMORY_GB = 12
BOOT_VOLUME_GB = 50

LOOP_MINUTES = int(os.environ.get("LOOP_MINUTES", "45"))
ATTEMPT_INTERVAL = int(os.environ.get("ATTEMPT_INTERVAL", "120"))
THROTTLE_BACKOFF = int(os.environ.get("THROTTLE_BACKOFF", "300"))
MAX_CONSECUTIVE_THROTTLES = 2

with open("main-server.key.pub", encoding="utf-8") as fh:
    SSH_PUBLIC_KEY = fh.read().strip()

config = {
    "user": USER,
    "fingerprint": FINGERPRINT,
    "tenancy": TENANCY,
    "region": REGION,
    "key_content": API_KEY,
}
client = oci.core.ComputeClient(config)


def is_throttled(exc):
    return getattr(exc, "status", None) == 429 or getattr(exc, "code", "") == "TooManyRequests"


def capacity_error(exc):
    text = str(exc).lower()
    return "out of capacity" in text or "outofcapacity" in text or getattr(exc, "status", None) == 500


def find_instance():
    resp = client.list_instances(COMPARTMENT, display_name=NAME, limit=50)
    for inst in resp.data:
        if inst.lifecycle_state not in ("TERMINATED", "DELETED"):
            return inst
    return None


def describe(inst):
    sc = getattr(inst, "shape_config", None)
    return (
        f"{inst.display_name} state={inst.lifecycle_state} "
        f"ocpus={getattr(sc, 'ocpus', '?')} memory_gb={getattr(sc, 'memory_in_gbs', '?')} "
        f"public_ip={getattr(getattr(inst, 'public_ip', None), 'ip_address', '?')}"
    )


def attempt_launch():
    """Return True when the instance was launched or already exists."""
    inst = find_instance()
    if inst is not None:
        print(f"ALREADY EXISTS: {describe(inst)}", flush=True)
        return True

    details = oci.core.models.LaunchInstanceDetails(
        compartment_id=COMPARTMENT,
        availability_domain=AD,
        display_name=NAME,
        shape="VM.Standard.A1.Flex",
        shape_config=oci.core.models.LaunchInstanceShapeConfigDetails(
            ocpus=OCPUS,
            memory_in_gbs=MEMORY_GB,
        ),
        source_details=oci.core.models.InstanceSourceViaImageDetails(
            image_id=IMAGE_ID,
            boot_volume_size_in_gbs=BOOT_VOLUME_GB,
        ),
        create_vnic_details=oci.core.models.CreateVnicDetails(
            subnet_id=SUBNET_ID,
            assign_public_ip=True,
        ),
        metadata={"ssh_authorized_keys": SSH_PUBLIC_KEY},
    )
    try:
        created = client.launch_instance(details).data
        print(
            f"LAUNCHED: {created.display_name} ({created.id}) "
            f"at {OCPUS} OCPU / {MEMORY_GB} GB",
            flush=True,
        )
        return True
    except ServiceError as exc:
        if capacity_error(exc):
            print(f"No A1 capacity yet ({exc.message})", flush=True)
            return False
        if is_throttled(exc):
            raise
        raise


def main():
    deadline = time.time() + LOOP_MINUTES * 60
    attempt = 0
    consecutive_throttles = 0
    while time.time() < deadline:
        attempt += 1
        print(f"--- attempt {attempt} ({time.strftime('%H:%M:%S', time.gmtime())} UTC) ---", flush=True)
        try:
            if attempt_launch():
                return
        except ServiceError as exc:
            if is_throttled(exc):
                consecutive_throttles += 1
                if consecutive_throttles >= MAX_CONSECUTIVE_THROTTLES:
                    print(f"Hit throttle limit {consecutive_throttles}x; backing off {THROTTLE_BACKOFF}s", flush=True)
                    time.sleep(THROTTLE_BACKOFF)
                    consecutive_throttles = 0
                else:
                    print(f"Throttled (429); short backoff", flush=True)
                    time.sleep(ATTEMPT_INTERVAL + random.randint(0, 30))
                continue
            raise
        consecutive_throttles = 0
        if time.time() >= deadline:
            break
        time.sleep(ATTEMPT_INTERVAL + random.randint(0, 20))
    print(f"No capacity found in {attempt} attempts; next hourly run will continue", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        raise
