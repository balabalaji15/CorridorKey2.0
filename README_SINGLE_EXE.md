# CorridorKey 2.5 — Single-EXE Portable Edition

## The one file to download

Download this single Windows x64 file from the public GitHub Releases page:

CorridorKey-Portable-Windows-x64.exe

The release publishes the EXE directly. There is no ZIP file, installer bundle, or additional download required to get the application.

## First launch

1. Double-click CorridorKey-Portable-Windows-x64.exe.
2. Choose a destination folder. The default is a CorridorKeyPortable folder next to the downloaded EXE.
3. Select Extract & Launch or Extract Only.
4. The EXE creates the complete portable application folder and starts CorridorKey when requested.

After extraction, start the app again using CorridorKey.exe inside the portable folder. Keep that folder together. The downloaded self-extracting EXE can be kept as the one-file installation/update package.

No Windows registry entries, services, Start Menu entries, system PATH changes, or administrator access are required. The portable folder can be moved to another Windows PC or drive.

## What is included

The downloaded EXE embeds the complete lightweight application payload:

- CorridorKey.exe — main GUI.
- CorridorKeySetup.exe — console helper for the optional model setup.
- infer.py, corridorkey/, third_party/, and scripts/ — render engine source and setup helpers.
- resources/ — application resources and icon.

## Model downloads

Large AI model weights are deliberately not embedded in the EXE. They are downloaded into the portable folder only when the user chooses Settings > Model downloads > Download Models. The downloader retries temporary connection failures, verifies the downloaded files, and preserves successfully downloaded files so a later retry can reuse them.

A supported NVIDIA CUDA GPU and driver are required for AI rendering. The model files can still be downloaded without an NVIDIA GPU.

## Build and release

The Windows GitHub Actions workflow builds the one-file EXE, checks the embedded payload, runs the EXE self-test, and publishes or updates the public corridorkey-latest release after a successful push to v2.5-native-windows-architecture.

The release contains exactly one downloadable asset: CorridorKey-Portable-Windows-x64.exe.

Public download page: https://github.com/balabalaji15/CorridorKey2.0/releases/latest
