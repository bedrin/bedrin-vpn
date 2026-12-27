# Ubuntu Desktop Hyper-V worker

## Before you start

### Windows host

Use an x64 Windows host with Hyper-V support. In elevated Windows PowerShell, enable Hyper-V if needed and restart when prompted. [Microsoft Hyper-V setup guide](https://learn.microsoft.com/en-us/windows-server/virtualization/hyper-v/get-started/install-hyper-v)

```powershell
Enable-WindowsOptionalFeature -Online -FeatureName Microsoft-Hyper-V -All
```

Install Packer with WinGet. Open a new PowerShell window and run `packer version` to confirm that Packer 1.14.3 or later is on `PATH`. `provision.ps1` initializes the pinned Hyper-V plugin during the build. [WinGet package manifest](https://github.com/microsoft/winget-pkgs/tree/master/manifests/h/Hashicorp/Packer)

```powershell
winget install --id Hashicorp.Packer --exact --source winget
```

Use the Windows OpenSSH client. Check for both commands in elevated PowerShell. If either is missing, install the Windows optional feature with `Add-WindowsCapability -Online -Name OpenSSH.Client~~~~0.0.1.0`.

```powershell
Get-Command ssh.exe, scp.exe
```

The default public key is `$env:USERPROFILE\.ssh\id_ed25519.pub`. Make the matching private key available to Windows OpenSSH. For a passphrase-protected key, expect a prompt for each connection unless the key is loaded in the Windows SSH agent.

### Ubuntu guest

Autoinstall installs `ansible-core` in the VM. PowerShell copies the playbook over SCP and runs it locally on the guest over SSH. On older VMs, `-ApplyOnly` installs missing Ansible with `sudo apt-get update` and `sudo apt-get install -y ansible-core`. WSL is optional and needs no packages for this workflow.

### VM networking and sizing

The Default Switch supplies DHCP and internet access. A substitute switch needs a host `vEthernet` adapter with IPv4, guest DHCP and internet access, and an IPv4 route from Windows to the guest. Use a trusted switch. Packer serves the installer configuration over HTTP on that adapter during installation, using a temporary Windows Firewall rule for TCP 8741.

The default VM uses 8 vCPUs, 24 GiB static RAM and a 200 GiB dynamic VHDX. It uses Generation 2, the Microsoft UEFI CA Secure Boot template, and leaves nested virtualization off. Use **6 vCPUs and 16 GiB RAM** alongside the existing 12-vCPU, 32 GiB Windows VM. Preflight requires the requested guest RAM plus 4 GiB available for Windows and reserves space for the build disk, export copy, ISO and overhead on the destination (410 GiB for the default disk). The VHDX grows with use. **Review caches and checkpoints when free host storage falls below 100 GiB.** The ISO is pinned to [Ubuntu Desktop 26.04.1 LTS amd64 and Canonical's SHA-256](https://releases.ubuntu.com/26.04/SHA256SUMS).

## Build and first login

Run from the repo root in elevated PowerShell:

```powershell
.\hyperv\ubuntu-worker\provision.ps1
```

To select the smaller profile and override the name, switch, storage parent, disk size and key:

```powershell
.\hyperv\ubuntu-worker\provision.ps1 -VmName bedrin-ubuntu-worker-1 -SwitchName 'Default Switch' -StoragePath 'D:\VMs' -Cpu 6 -RamGiB 16 -DiskGiB 200 -SshPublicKeyPath "$env:USERPROFILE\.ssh\id_ed25519.pub"
```

The installer checks for updates on the 26.04/stable channel. The VM installs unattended and powers off. The command imports it in place under `<storage parent>\<VM name>\vm`, starts it from disk and waits for SSH. At the SSH prompt, open **Hyper-V Manager → Connect** in basic session mode, switch to tty3 with **Ctrl+Alt+F3**, and compare the banner's ED25519 SHA256 fingerprint with the SSH prompt before accepting. If they differ, abort. The tty banner also shows the initial guest IPv4 address. Hyper-V reports the current address with `(Get-VMNetworkAdapter -VMName bedrin-ubuntu-worker-1).IPAddresses`.

After Ansible completes, create a local desktop password through the verified SSH session using the command printed by the script. For the default VM, substitute its current IP below.

```powershell
ssh.exe -t -o StrictHostKeyChecking=yes -o HostKeyAlias=bedrin-ubuntu-worker-1 worker-admin@GUEST_IP sudo passwd worker-admin
```

Sign in as `worker-admin` at the VMConnect desktop. Open **ChatGPT** from Applications and sign in interactively with your ChatGPT account. If you also use the standalone CLI, run `codex login` as that user. Store personal projects and Codex credentials under the private admin home. [Official Linux app guide](https://learn.chatgpt.com/docs/linux/linux-app)

## Rebuild from scratch

Shut down the previous VM to free RAM. Choose a new name with an unused storage directory. Run the full build from elevated PowerShell and verify the new fingerprint in that VM’s console.

```powershell
.\hyperv\ubuntu-worker\provision.ps1 -VmName bedrin-ubuntu-worker-4 -Cpu 6 -RamGiB 16
```

Set the desktop password using the printed command. Keep the previous VM and its disk until the new desktop and applications work. To roll back, shut down the replacement and start the previous VM.

## Reapply and verify

```powershell
.\hyperv\ubuntu-worker\provision.ps1 -ApplyOnly
```

The VM must be running. Use `-VmName` for a renamed build or `-GuestIp 192.0.2.123` with the actual console IPv4 if automatic discovery fails. SSH remembers the key under the VM name even if DHCP changes the address. Investigate changed host keys in VMConnect before updating the Windows known-hosts entry.

In Hyper-V, check Generation 2, Secure Boot, static RAM and the DVD-free disk boot. Check disk type and maximum size with `Get-VMHardDiskDrive -VMName bedrin-ubuntu-worker-1 | ForEach-Object { Get-VHD -Path $_.Path }`. In the guest, run `git --version`, `gh --version`, `codex --version`, and launch ChatGPT. The playbook lives beside its separate inventory and starts from pinned app releases on a fresh VM. Ubuntu packages follow the distribution's repositories.

### Optional GitHub Actions runner

Use this shared VM for **trusted CI jobs only**. Keep the repository private or otherwise restrict who can change and run workflows. The service uses a dedicated account with no sudo or Docker socket access, and systemd hides the admin home and user runtime directories.

```powershell
.\hyperv\ubuntu-worker\provision.ps1 -ApplyOnly -RunnerRepository OWNER/REPO -RunnerLabel ubuntu-worker
```

Use the same runner flags on the initial build to enable it there. When prompted, obtain a fresh short-lived registration token under **Repository Settings → Actions → Runners → New self-hosted runner**. Paste it into the hidden prompt. A registered runner is reused, and plain `-ApplyOnly` leaves it in service. Change an existing runner's label in GitHub settings. Verify `systemctl status bedrin-worker-runner` in the guest and confirm the runner is **Idle** with the custom label in GitHub. Set workflow `runs-on` to that label.

## Rollback

For a failed configuration, fix the error and use `-ApplyOnly`. To remove the optional runner, first stop and disable `bedrin-worker-runner` in the guest and remove its registration in GitHub settings. Remove its unit and `/opt/bedrin-worker-runner` after confirming the runner workspace can be discarded. This also clears partial local registrations before retrying.

To remove the VM, shut down the guest, remove that VM in Hyper-V Manager, and back up any data you want to keep. After verifying the disk is detached, delete only its dedicated `<storage parent>\<VM name>` folder. Remove the worker's Windows known-hosts entry with `ssh-keygen.exe -R bedrin-ubuntu-worker-1` before an intentional rebuild. If an interrupted build left a temporary firewall rule, remove the rule named `Packer Ubuntu seed for <VM name>`. For cache cleanup on a working VM, the ISO in the parent folder can be deleted after confirming it is detached. The `vm` subfolder holds the live disks and configuration.
