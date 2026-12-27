# Ubuntu Desktop Hyper-V worker

## Before you start

Use an x64 Windows host with Hyper-V enabled, an elevated PowerShell terminal, and [Packer 1.14.3](https://developer.hashicorp.com/packer/install) or later on PATH. The command initializes HashiCorp's pinned Hyper-V plugin. Keep the checkout on a Windows drive mounted in the default WSL distro. In that distro, install `ansible-core` and `openssh-client` and make the matching SSH private key available to OpenSSH. For a passphrase-protected key, load it in an agent available to the WSL command or configure your WSL SSH client to use it. The default **public** key path on Windows is `$env:USERPROFILE\.ssh\id_ed25519.pub`.

The Default Switch supplies DHCP and internet access. A substitute switch needs a host `vEthernet` adapter with IPv4, guest DHCP and internet access, and an IPv4 route from WSL to the guest. Use a trusted switch. Packer serves the installer configuration over HTTP on that adapter during installation, using a temporary Windows Firewall rule for TCP 8741. If WSL cannot reach the guest, check WSL networking, route overlap with VPNs, and local firewall policy.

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

The VM installs unattended and powers off. The command imports it in place under `<storage parent>\<VM name>\vm`, starts it from disk and waits for SSH. At the SSH prompt, open **Hyper-V Manager → Connect** in basic session mode, switch to tty3 with **Ctrl+Alt+F3**, and compare the banner's ED25519 SHA256 fingerprint with the SSH prompt before accepting. If they differ, abort. The tty banner also shows the initial guest IPv4 address. Hyper-V reports the current address with `(Get-VMNetworkAdapter -VMName bedrin-ubuntu-worker-1).IPAddresses`.

After Ansible completes, create a local desktop password through the verified SSH session using the discovered IP:

```powershell
wsl.exe --exec ssh -t -o StrictHostKeyChecking=yes -o HostKeyAlias=bedrin-ubuntu-worker-1 worker-admin@GUEST_IP sudo passwd worker-admin
```

Sign in as `worker-admin` at the VMConnect desktop. Open **ChatGPT** from Applications and sign in interactively with your ChatGPT account. If you also use the standalone CLI, run `codex login` as that user. Store personal projects and Codex credentials under the private admin home. [Official Linux app guide](https://learn.chatgpt.com/docs/linux/linux-app)

## Reapply and verify

```powershell
.\hyperv\ubuntu-worker\provision.ps1 -ApplyOnly
```

The VM must be running. Use `-VmName` for a renamed build or `-GuestIp 192.0.2.123` with the actual console IPv4 if automatic discovery fails. SSH remembers the key under the VM name even if DHCP changes the address. Investigate changed host keys in VMConnect before updating the WSL known-hosts entry.

In Hyper-V, check Generation 2, Secure Boot, static RAM and the DVD-free disk boot. Check disk type and maximum size with `Get-VMHardDiskDrive -VMName bedrin-ubuntu-worker-1 | ForEach-Object { Get-VHD -Path $_.Path }`. In the guest, run `git --version`, `gh --version`, `codex --version`, and launch ChatGPT. The playbook lives beside its separate inventory and starts from pinned app releases on a fresh VM. Ubuntu packages follow the distribution's repositories.

### Optional GitHub Actions runner

Use this shared VM for **trusted CI jobs only**. Keep the repository private or otherwise restrict who can change and run workflows. The service uses a dedicated account with no sudo or Docker socket access, and systemd hides the admin home and user runtime directories.

```powershell
.\hyperv\ubuntu-worker\provision.ps1 -ApplyOnly -RunnerRepository OWNER/REPO -RunnerLabel ubuntu-worker
```

Use the same runner flags on the initial build to enable it there. When prompted, obtain a fresh short-lived registration token under **Repository Settings → Actions → Runners → New self-hosted runner**. Paste it into the hidden prompt. A registered runner is reused, and plain `-ApplyOnly` leaves it in service. Change an existing runner's label in GitHub settings. Verify `systemctl status bedrin-worker-runner` in the guest and confirm the runner is **Idle** with the custom label in GitHub. Set workflow `runs-on` to that label.

## Rollback

For a failed configuration, fix the error and use `-ApplyOnly`. To remove the optional runner, first stop and disable `bedrin-worker-runner` in the guest and remove its registration in GitHub settings. Remove its unit and `/opt/bedrin-worker-runner` after confirming the runner workspace can be discarded. This also clears partial local registrations before retrying.

To remove the VM, shut down the guest, remove that VM in Hyper-V Manager, and back up any data you want to keep. After verifying the disk is detached, delete only its dedicated `<storage parent>\<VM name>` folder. Remove the worker's WSL known-hosts entry with `wsl.exe --exec ssh-keygen -R bedrin-ubuntu-worker-1` before an intentional rebuild. If an interrupted build left a temporary firewall rule, remove the rule named `Packer Ubuntu seed for <VM name>`. For cache cleanup on a working VM, the ISO in the parent folder can be deleted after confirming it is detached. The `vm` subfolder holds the live disks and configuration.
