#!/usr/bin/env bash

# Target Raspberry Pi configuration
PI_USER="cnc"
PI_HOST="10.138.147.166"
PI_DIR="/home/cnc/dev/picnc"

echo "Deploying CNC Web Interface to $PI_USER@$PI_HOST:$PI_DIR"

# Ensure the target directory exists
ssh $PI_USER@$PI_HOST "mkdir -p $PI_DIR"

# Rsync files, excluding development artifacts
rsync -avz --exclude '.git' \
           --exclude '__pycache__' \
           --exclude 'cnc_bac' \
           --exclude '*.md' \
           --exclude '*.pptx' \
           --exclude 'mockups' \
           --exclude 'flake.*' \
           ./ $PI_USER@$PI_HOST:$PI_DIR

echo "Deployment complete."
echo "--------------------------------------------------------"
echo "To run the server on the Pi, execute:"
echo "ssh $PI_USER@$PI_HOST"
echo "cd $PI_DIR"
echo "python3 app.py"
echo "--------------------------------------------------------"
