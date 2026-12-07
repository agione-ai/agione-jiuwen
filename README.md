# AGIOne for WorkSwarm

Use the AGIOne sidebar app to view available models, model API key quotas, and personal spending quotas in **WorkSwarm 0.2.9 for Windows (personal desktop edition)**.

## Install

1. Download the ZIP from [AtomGit Releases](https://atomgit.com/agione-ai/agione-jiuwen/releases). Do not upload it through the Extensions marketplace.
2. Quit WorkSwarm from the Windows system tray. If upgrading, back up the old `agione-workspace` folder outside the app scan directory.
3. Extract the ZIP and copy the entire `agione-workspace` folder into `%USERPROFILE%\.jiuwenswarm\application_plugins`, or into the corresponding folder under your custom WorkSwarm data directory. The default installation path is `%USERPROFILE%\.jiuwenswarm\application_plugins\agione-workspace\extension.yaml`. Do not add an extra folder level.
4. Restart WorkSwarm and select **AGIOne** in the sidebar. If an application extension allowlist is enabled, it must include `AGIOne`.

## Use the app

- In **Available Models**, verify and save your own model API key. The catalog appears after verification. You can also check the published API protocols for selected models.
- Below the catalog, use **Model Key Quota** to see the effective amount remaining, the quota limits, and the next reset. This is not usage for the current chat or a bill.
- Under **Advanced Options**, configure a matching system access key and signing key to view your personal spending quota. This is separate from the model key quota.
- Each site uses its own credentials. The app encrypts verified credentials for the current Windows user. Credentials are not included in the download. The app does not refresh automatically, run model inference, add models to WorkSwarm, or select a default model.

See the [packaging guide](PACKAGING.md) to build from source. This repository is for WorkSwarm; it does not contain the DeepSeek Harness plugin.
