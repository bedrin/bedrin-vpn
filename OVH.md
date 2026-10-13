# OVHcloud bootstrap runbook

Local preparation only; commands that mutate the VPS require explicit approval.
See [MIGRATION.md](MIGRATION.md) for migration checkpoints and recovery evidence.

**Docker decision:** the owner requested the same package approach as Cherry and
Netcup. Use Ubuntu `docker.io` + `docker-compose-v2`, not Docker CE. Ubuntu archive
metadata contains amd64 Docker `29.1.3-0ubuntu4.1` (updates/security) and Compose
`2.40.3+ds1-0ubuntu1` (release). These are candidate pins, not runtime-tested.
Docker's [official installation guide](https://docs.docker.com/engine/install/ubuntu/)
supports Resolute 26.04, but its own Resolute repository currently offers Compose
5.x; no foreign-release repository or manual plugin workaround is used.
Ansible core 2.21.5 is installed locally; its
[target Python range](https://docs.ansible.com/projects/ansible/latest/reference_appendices/release_and_maintenance.html)
includes 3.14. Ubuntu release metadata provides Python 3.14, python3-apt and UFW.
Actual installed OS, repository availability and sudo behavior remain unverified.
Package evidence: Ubuntu's [release archive](https://archive.ubuntu.com/ubuntu/dists/resolute/)
and [security archive](https://security.ubuntu.com/ubuntu/dists/resolute-security/),
checked on 2026-10-13. The fresh host must have Ubuntu universe enabled.

## Establish OVH SSH access — manual checkpoint

1. Retrieve the initial `ubuntu` password from OVH's provisioning message/account,
   or use the provider console. Do not send it in chat or put it in inventory.
   In the console inspect the SSH fingerprint with
   `sudo ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`; compare before accepting
   the host key. Do not disable host-key checking.
2. From the Mac connect to the **same IP used by Ansible** and keep the session open:

   ```sh
   ssh -o ControlMaster=no -o ControlPath=none ubuntu@57.131.201.160
   ```

   Use the initial password interactively. If login fails, stop and use OVH's
   credential recovery/console; do not guess passwords or alter SSH authentication.
   Check `cat /etc/os-release`, `python3 --version`, `command -v sudo`, and `sudo -v`.
   If Python/sudo is missing, request approval before installing it through the
   console. No usable initial credentials were supplied in this session.
3. On the Mac check the existing public key with
   `ssh-keygen -lf ~/.ssh/id_ed25519.pub`. Override `ovh_admin_public_key_file`
   if another **existing** key is intended. Never generate/replace an identity
   silently. Add an encrypted private key to your local ssh-agent if needed.
4. **After explicit bootstrap approval**, from the repository root:

   ```sh
   ansible-playbook -i inventory/ovh.yml playbooks/ovh-bootstrap.yml \
     --limit apps-ovh --ask-pass --ask-become-pass \
     -e ansible_user=ubuntu -e ovh_live_changes_approved=true
   ```

   Prompts are for SSH and sudo passwords, not stored variables. Ansible 2.21 uses
   [ssh_askpass](https://docs.ansible.com/projects/ansible/latest/collections/ansible/builtin/ssh_connection.html)
   by default; no sshpass dependency is needed. The playbook creates `bedrin`,
   adds the local public key without deleting other keys, and validates sudoers.
   It does not edit sshd, firewall, `ubuntu`, root access or provider recovery.
5. In a **second Mac terminal**, require a new key-only session (expect `bedrin`, `0`):

   ```sh
   ssh -o ControlMaster=no -o ControlPath=none -o IdentitiesOnly=yes \
     -i ~/.ssh/id_ed25519 -o PasswordAuthentication=no \
     -o KbdInteractiveAuthentication=no bedrin@57.131.201.160 \
     'id -un; sudo -n id -u'
   ```

   Also test Ansible's ordinary sudo with a read-only command:

   ```sh
   ansible -i inventory/ovh.yml apps-ovh -b \
     -m ansible.builtin.command -a 'id -u'
   ```

   Keep `ubuntu` enabled. If ordinary Ansible sudo actually fails, diagnose first;
   the README's `/usr/bin/sudo.ws` override is conditional, not applied automatically.
6. **After separate provisioning approval**, inspect the fresh host's enabled
   Ubuntu sources, `apt-cache policy docker.io docker-compose-v2`, existing Docker
   configuration/containers and `sudo ufw status verbose`. Confirm the provider
   firewall allows SSH; stop on an unexpected existing workload or firewall policy.
   Then run:

   ```sh
   ansible-playbook -i inventory/ovh.yml playbooks/ovh.yml --limit apps-ovh \
     -e ovh_live_changes_approved=true -e ovh_admin_access_verified=true
   ```

   The playbook pins Ubuntu Docker/Compose, creates protected directories, bounds
   container and journal logs, allows SSH **before** activating default-deny UFW,
   then reconnects. It installs no application, pulls no image, opens no website
   ports and makes no SSH changes. Use `sudo docker info`,
   `sudo docker compose version`, `sudo ufw status verbose`, `free -h`, `df -h`,
   and `systemctl --failed` for verification; rerun once to check idempotence.
   Initial check mode cannot validate missing packages/services on an empty host.

Provision rollback, only when authorized: through retained ubuntu/console, use
`sudo ufw disable` if access is blocked; restore any preexisting daemon.json from
the copy module's backup (or remove only the new file on a fresh host) and restart
Docker. Remove the new journal drop-in and restart journald if needed. Keep users,
packages and data until access is stable; no purge/volume deletion is required.
Bootstrap rollback can remove the added key/sudoers entry through ubuntu after
confirming recovery access, but do not remove the user while it is the only path.

## Local validation / next milestone

```sh
yamllint --strict inventory/ovh.yml inventory/group_vars/ovh.yml \
  playbooks/ovh-bootstrap.yml playbooks/ovh.yml
ansible-lint --offline playbooks/ovh-bootstrap.yml playbooks/ovh.yml
ansible-playbook -i inventory/ovh.yml playbooks/ovh-bootstrap.yml --syntax-check
ansible-playbook -i inventory/ovh.yml playbooks/ovh.yml --syntax-check
ansible-playbook -i inventory/ovh.yml playbooks/ovh.yml --list-hosts
git diff --check
```

Static local checks do not verify SSH, package installation, firewall behavior,
idempotence or application operation on OVHcloud.

Validation on 2026-10-14: strict yamllint and ansible-lint passed (production
profile, zero failures/warnings), both syntax checks passed, and host/inventory
checks showed only apps-ovh in the OVH inventory and only Netcup/Cherry in the VPN
inventory. Git whitespace checks passed. Local-connection guard checks stopped
at the first assertion with zero changes when bootstrap approval was absent or
administrator verification was absent; no SSH connection or facts were attempted.
No runtime provisioning, package/config-validator or restore test has been run.
