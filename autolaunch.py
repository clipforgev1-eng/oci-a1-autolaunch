"""Claim Oracle Always Free A1 capacity, then scale main-server to 2 OCPU / 12 GB.

Phase 1: launch VM.Standard.A1.Flex at 1 OCPU / 6 GB (easier to find capacity).
Phase 2: stop, resize in place to 2 OCPU / 12 GB, start.
No Pay As You Go upgrade required; all resources stay in the Always Free home region.
"""

import os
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
SUBNET_ID = "ocid1.subnet.oc1.ap-hyderabad-1.aaaaaaaaha2ij7ehzak7fzjutbhvs6jjnaznsj3xodup5kyzzulz2i6da"
NAME = "main-server"
BOOT_VOLUME_GB = 50

START_OCPUS, START_MEM_GB = 1, 6
TARGET_OCPUS, TARGET_MEM_GB = 2, 12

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


def find_image():
    """Pick the latest Canonical Ubuntu 24.04 ARM64 platform image for A1."""
    resp = client.list_images(
        COMPARTMENT,
        operating_system="Canonical Ubuntu",
        shape="VM.Standard.A1.Flex",
        limit=100,
    )
    candidates = [
        img
        for img in resp.data
        if img.display_name == "Canonical Ubuntu 24.04"
        and (getattr(img, "cpu_architecture", None) in ("ARM64", None))
    ]
    if not candidates:
        raise RuntimeError("Canonical Ubuntu 24.04 ARM64 image not found")
    candidates.sort(key=lambda i: i.time_created or 0, reverse=True)
    return candidates[0]


def wait_for_state(instance_id, wanted, timeout=360):
    deadline = time.time() + timeout
    while time.time() < deadline:
        state = client.get_instance(instance_id).data.lifecycle_state
        if state == wanted:
            return True
        if state in ("TERMINATED", "DELETED"):
            return False
        time.sleep(10)
    return False


def shape_config(inst):
    return getattr(inst, "shape_config", None)


def set_shape(instance_id, ocpus, memory_gb):
    client.update_instance(
        instance_id,
        oci.core.models.UpdateInstanceDetails(
            shape="VM.Standard.A1.Flex",
            shape_config=oci.core.models.UpdateInstanceShapeConfigDetails(
                ocpus=ocpus,
                memory_in_gbs=memory_gb,
            ),
        ),
    )


def main():
    image = find_image()
    print(f"Image: {image.display_name} ({image.id})", flush=True)
    inst = find_instance()

    if inst is None:
        print(f"No {NAME} found; attempting launch at {START_OCPUS} OCPU / {START_MEM_GB} GB", flush=True)
        details = oci.core.models.LaunchInstanceDetails(
            compartment_id=COMPARTMENT,
            availability_domain=AD,
            display_name=NAME,
            shape="VM.Standard.A1.Flex",
            shape_config=oci.core.models.LaunchInstanceShapeConfigDetails(
                ocpus=START_OCPUS,
                memory_in_gbs=START_MEM_GB,
            ),
            source_details=oci.core.models.InstanceSourceViaImageDetails(
                image_id=image.id,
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
            print(f"LAUNCHED {created.display_name} ({created.id}) at 1 OCPU / 6 GB", flush=True)
        except ServiceError as exc:
            if capacity_error(exc):
                print(f"No A1 capacity yet ({exc.message}); will retry on next schedule", flush=True)
                return
            raise
        return

    sc = shape_config(inst)
    ocpus = getattr(sc, "ocpus", START_OCPUS) if sc else START_OCPUS
    print(f"Found {inst.display_name}: state={inst.lifecycle_state}, ocpus={ocpus}", flush=True)

    if ocpus >= TARGET_OCPUS and inst.lifecycle_state == "RUNNING":
        print(f"DONE: {NAME} is running at {TARGET_OCPUS} OCPU / {TARGET_MEM_GB} GB", flush=True)
        return

    if inst.lifecycle_state == "STOPPED":
        try:
            client.start_instance(inst.id)
            print("Started stopped instance", flush=True)
        except ServiceError as exc:
            if capacity_error(exc):
                print(f"Capacity unavailable on start ({exc.message}); retrying next schedule", flush=True)
                return
            raise
        return

    if inst.lifecycle_state != "RUNNING":
        print(f"Instance is {inst.lifecycle_state}; waiting for next tick", flush=True)
        return

    # Phase 2: resize 1/6 -> 2/12 in place
    if ocpus < TARGET_OCPUS:
        print("Attempting in-place resize to 2 OCPU / 12 GB", flush=True)
        client.stop_instance(inst.id)
        if not wait_for_state(inst.id, "STOPPED"):
            print("Instance did not reach STOPPED; will retry next schedule", flush=True)
            return
        try:
            set_shape(inst.id, TARGET_OCPUS, TARGET_MEM_GB)
            client.start_instance(inst.id)
            print("RESIZE STARTED: 2 OCPU / 12 GB", flush=True)
        except ServiceError as exc:
            print(f"Resize failed ({exc.status} {exc.message}); restoring 1 OCPU / 6 GB", flush=True)
            set_shape(inst.id, START_OCPUS, START_MEM_GB)
            client.start_instance(inst.id)
            print("Restored and started 1 OCPU / 6 GB; will retry resize next schedule", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # surface clearly in Actions log
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        raise
