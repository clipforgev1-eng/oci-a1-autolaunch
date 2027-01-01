"""Claim Oracle Always Free A1 capacity for main-server at 1 OCPU / 6 GB.

Runs every 15 minutes on GitHub Actions until capacity appears.
No automatic resize - further changes are made manually after the VM is running.
"""

import os
import sys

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
OCPUS = 1
MEMORY_GB = 6
BOOT_VOLUME_GB = 50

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


def capacity_error(exc):
    text = str(exc).lower()
    return "out of capacity" in text or "outofcapacity" in text or getattr(exc, "status", None) == 500


def find_instance():
    resp = client.list_instances(COMPARTMENT, display_name=NAME, limit=50)
    for inst in resp.data:
        if inst.lifecycle_state not in ("TERMINATED", "DELETED"):
            return inst
    return None


def main():
    inst = find_instance()
    if inst is not None:
        sc = getattr(inst, "shape_config", None)
        print(
            f"ALREADY EXISTS: {inst.display_name} state={inst.lifecycle_state} "
            f"ocpus={getattr(sc, 'ocpus', '?')} memory_gb={getattr(sc, 'memory_in_gbs', '?')} "
            f"public_ip={getattr(getattr(inst, 'public_ip', None), 'ip_address', '?')}",
            flush=True,
        )
        return

    identity = oci.identity.IdentityClient(config)
    vcn = oci.core.VirtualNetworkClient(config)
    for label, call in (
        ("ADs", lambda: [ad.name for ad in identity.list_availability_domains(COMPARTMENT).data]),
        ("image", lambda: client.get_image(IMAGE_ID).data.display_name),
        ("subnet", lambda: vcn.get_subnet(SUBNET_ID).data.display_name),
    ):
        try:
            print(f"CHECK {label}: {call()}", flush=True)
        except ServiceError as exc:
            print(f"CHECK {label} FAILED: {exc.status} {exc.code} {exc.message}", flush=True)

    print(f"Attempting launch: {NAME} at {OCPUS} OCPU / {MEMORY_GB} GB", flush=True)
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
    except ServiceError as exc:
        if capacity_error(exc):
            print(f"No A1 capacity yet ({exc.message}); will retry on next schedule", flush=True)
            return
        raise


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        raise
