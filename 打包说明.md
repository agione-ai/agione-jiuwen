# Build the installation package from source

These instructions are for the AGIOne sidebar app for WorkSwarm, not for the DeepSeek Harness plugin. Installing the published package does not require Python. Building it locally requires Python 3.13 and uses only the standard library.

1. To reproduce an official published package, check out the corresponding source tag from [AtomGit Releases](https://atomgit.com/agione-ai/agione-jiuwen/releases). Release tags and installation ZIPs are hosted on AtomGit. The English guides at the root of the GitHub repository are not included in the ZIP.
2. Run `python -B scripts/build_package.py` from the repository root. The builder archives an explicit list of files, checks the archive contents and directory layout, and reports the file size and SHA-256 checksum.
3. Find the ZIP in `dist/`. Before publishing, check that the manifest version, ZIP filename, and release tag match. Inspect the archive for credentials and follow the [installation steps](README.md#install) to test in an isolated WorkSwarm 0.2.9 environment. Upload the ZIP as a release attachment only; do not commit it to Git.

The app loads the frontend files in `agione-workspace/frontend/dist/` directly; there is no separate frontend build. Do not package personal configuration, credentials, runtime data, or test archives. Do not replace an existing tag or release attachment with different content.
