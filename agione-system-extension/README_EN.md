# AGIOne Models and Quotas for WorkSwarm

Compatibility candidate for WorkSwarm 0.2.10 Personal Desktop on Windows. Use **Settings → AGIOne Models and Quotas** rather than the legacy sidebar item. The team edition, remote hosts, and WorkSwarm 0.2.9 are not supported by this package.

## Install and open

1. In WorkSwarm, go to **Extensions → My Extensions → Create → Create from file**. Select the intact installation ZIP and select **Confirm**. Do not extract it into `application_plugins`. If WorkSwarm prompts about other enabled system extensions, cancel and check the impact before proceeding.
2. Check that **AGIOne Models and Quotas** is enabled in **My Extensions**, then open it in **Settings**.
3. Select **English** in the extension to switch its interface. Use **Switch to Simplified Chinese** to switch back. The extension remembers this choice for the current Windows user, independently of the WorkSwarm application language.
4. Select **Load local configuration**. Switching languages brings you back to this entry point. The same Windows user can reuse the already saved site and encrypted keys without exposing their values. Loading local configuration does not contact AGIOne.

## Use the extension

- With a saved model API key, select **Look up available models** or **Check model key quota**. Filter by model name or ID to narrow the list to 12 matches at a time. Select a protocol button on a model card to check its published protocol. The extension does not add models, run inference, or look up bills.
- **Saved** means the key is stored on this computer. Open the replacement form only to change it. Failed verification leaves the saved key unchanged.
- Select **Show advanced options** to manage system credentials or **Check personal spending quota**. System access and signing keys are separate from the model API key.
- Sites do not share credentials. Queries go only to the selected HTTPS site and do not follow redirects. They time out within the host request window without automatic retries.
- Disabling or uninstalling the extension does not erase local credentials or restore the legacy sidebar connection. Removing a key in the extension removes only its local copy.
