#!/bin/bash
set -e
npm install
npm run build
echo "Building wet lab app..."
npm run build:wetlab
echo "Building GLP-1 app..."
npm run build:glp1
echo "Build complete. Start the server with: python yf_bridge.py"
