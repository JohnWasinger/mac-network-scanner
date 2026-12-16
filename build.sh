#!/bin/sh
# Compile the scanner into ./out and copy the web page alongside the classes.
set -e
cd "$(dirname "$0")"
rm -rf out
mkdir -p out
javac -d out src/*.java
cp docs/index.html out/
echo "Built. Run with:"
echo "  java -cp out NetworkScannerApp          # terminal"
echo "  java -cp out NetworkScannerApp --web    # web UI at http://localhost:8080"
