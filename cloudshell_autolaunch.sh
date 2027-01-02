#!/bin/bash
# Run in Oracle Cloud Shell: tmux new -s a1hunt ./cloudshell_autolaunch.sh
# Detach with Ctrl+B then D. Reattach with tmux attach -t a1hunt

set -euo pipefail

REGION="ap-hyderabad-1"
COMPARTMENT="ocid1.tenancy.oc1..aaaaaaaa2a457tra5eiptxuwie4ldckft3ghvkaqywceocmndzlvr23sogvq"
AD="Npix:AP-HYDERABAD-1-AD-1"
SUBNET_ID="ocid1.subnet.oc1.ap-hyderabad-1.aaaaaaaaha2ij7ehzak7ck7fzjutbhvs6jjnaznsj3xodup5kyzzulz2i6da"
IMAGE_ID="ocid1.image.oc1.ap-hyderabad-1.aaaaaaaahanfxvzochplaqwhktvpmxglwbpifqxqyrjtdyipgtcg47gacpva"
NAME="main-server"
OCPUS=2
MEMORY_GB=12
BOOT_VOLUME_GB=50

SSH_PUBLIC_KEY=$(cat ~/.ssh/main-server.key.pub 2>/dev/null || echo "")

echo "=== A1 Capacity Hunter started at $(date) ==="
echo "Target: $NAME ($OCPUS OCPU / $MEMORY_GB GB) in $AD"

while true; do
    # Check if instance already exists
    EXISTING=$(oci compute instance list \
        --compartment-id "$COMPARTMENT" \
        --display-name "$NAME" \
        --lifecycle-state RUNNING \
        --region "$REGION" \
        --query "data[0].id" --raw-output 2>/dev/null || echo "")

    if [[ -n "$EXISTING" && "$EXISTING" != "null" ]]; then
        echo "$(date) - ALREADY RUNNING: $EXISTING"
        exit 0
    fi

    echo "$(date) - Attempting launch: $NAME at $OCPUS OCPU / $MEMORY_GB GB"

    oci compute instance launch \
        --compartment-id "$COMPARTMENT" \
        --availability-domain "$AD" \
        --display-name "$NAME" \
        --shape "VM.Standard.A1.Flex" \
        --shape-config "{\"ocpus\":$OCPUS,\"memoryInGBs\":$MEMORY_GB}" \
        --source-details "{\"sourceType\":\"image\",\"imageId\":\"$IMAGE_ID\",\"bootVolumeSizeInGBs\":$BOOT_VOLUME_GB}" \
        --subnet-id "$SUBNET_ID" \
        --assign-public-ip true \
        --metadata "{\"ssh_authorized_keys\":\"$SSH_PUBLIC_KEY\"}" \
        --region "$REGION" \
        --wait-for-state RUNNING 2>/dev/null && {
        echo "$(date) - LAUNCHED successfully!"
        exit 0
    }

    echo "$(date) - No capacity yet, waiting 90s..."
    sleep 90
done