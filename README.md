# Bedrin VPN — Netcup first

One Xray server on Netcup (Debian 13, `159.195.124.38`). Cherry (`88.216.62.157`) and home networking come later. No ASUS changes. Ansible always connects as `bedrin` and uses `become: true`. No additional admin account.

## 1. Bootstrap each VPS — once, in a root SSH session

Check your actual Mac SSH key is published at https://github.com/bedrin.keys. Verify the VPS SSH host-key fingerprint in the provider console. Then run **on EACH server**:

```bash
apt-get update
apt-get install -y sudo python3 ssh-import-id
id bedrin >/dev/null 2>&1 || adduser --disabled-password --gecos "" bedrin
su - bedrin -c 'ssh-import-id gh:bedrin'
printf '%s\n' 'bedrin ALL=(ALL:ALL) NOPASSWD:ALL' > /etc/sudoers.d/90-bedrin
chmod 0440 /etc/sudoers.d/90-bedrin
visudo -cf /etc/sudoers.d/90-bedrin
```

Keep the root session open. In a **second Mac terminal** verify both machines independently (expected: `bedrin`, then `0`):

```bash
ssh -o ControlMaster=no -o ControlPath=none -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no bedrin@159.195.124.38 'id -un; sudo -n id -u'
ssh -o ControlMaster=no -o ControlPath=none -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no bedrin@88.216.62.157 'id -un; sudo -n id -u'
```

Do NOT disable root/password SSH yet; hardening is a separate verified step. On Ubuntu 26.04, test ordinary Ansible `become` first; try `ansible_become_exe: /usr/bin/sudo.ws` only if actually needed.

## 2. Prepare your Mac — once

```bash
brew install ansible age sops xray yamllint ansible-lint
ansible-galaxy collection install -r requirements.yml
KEY="$HOME/Library/Application Support/sops/age/keys.txt"
mkdir -p "$(dirname "$KEY")"
if [ ! -f "$KEY" ]; then age-keygen -o "$KEY"; fi
chmod 600 "$KEY"
age-keygen -y "$KEY"   # this is your age PUBLIC key
```

**Back up `keys.txt` securely outside this repository.** Never send that private age key to GitHub, ChatGPT or a VPS. For this MVP, SOPS decrypts on **your Mac** using the standard Ansible `community.sops.load_vars` plugin. The VPS receives only the resulting root-readable Xray configuration; no custom Python or age identity on the VPS is required. No GitHub Actions deployment yet.

## 3. Generate Xray credentials on your Mac

```bash
xray x25519            # generate REALITY PrivateKey and Password (PublicKey)
xray uuid              # UUID for your iPhone
xray uuid              # optional second UUID for Android
openssl rand -hex 8    # REALITY short ID, 16 hex characters
```

Where each value goes:

| Output | Where to put it |
|---|---|
| `PrivateKey` from `xray x25519` | `xray_reality_private_key` in the SOPS secrets file (server only) |
| `Password` / `PublicKey` from `xray x25519` | **Mobile client** REALITY public key / password (`pbk`), **not** the server private key |
| `xray uuid` | Each device's `xray_clients[].id` in SOPS AND its own client profile |
| `openssl rand -hex 8` | `xray_reality_short_id` in SOPS AND client `sid` |
| REALITY SNI and target | **Not secrets.** Set `xray_reality_server_name` and `xray_reality_target` in `inventory/group_vars/netcup.yml` after checking TLS 1.3 + HTTP/2 reachability from Netcup. |

Do **not** paste a private key in an ordinary YAML tracked by Git. First encrypt the empty example, then edit it with SOPS:

```bash
mkdir -p secrets
sops encrypt --age "$(age-keygen -y "$KEY")" examples/netcup-secrets.yml > secrets/netcup.sops.yml
sops edit secrets/netcup.sops.yml
```

In the editor, fill `xray_reality_private_key`, `xray_reality_short_id`, and the iPhone UUID. Add a separate Android UUID later, if needed. Save and quit: the file stays encrypted. Next time just run `sops edit secrets/netcup.sops.yml`. Only `secrets/*.sops.yml` may be committed; plaintext files in `secrets/` are ignored.

## 4. Validate and deploy Netcup (only after approving live deployment)

```bash
ansible-playbook -i inventory/hosts.yml playbooks/netcup.yml --syntax-check
ansible-playbook -i inventory/hosts.yml playbooks/netcup.yml --list-hosts
ansible -i inventory/hosts.yml vpn-netcup -b -m ansible.builtin.command -a 'id -u'
ansible-playbook -i inventory/hosts.yml playbooks/netcup.yml --limit vpn-netcup
```

The playbook loads encrypted secrets **on the Mac**, renders and validates Xray, then starts Docker Compose via systemd. Never use `--extra-vars @secrets/netcup.yml`. TCP 443 must be open; changing SSH/firewall/DNS is not part of this playbook.

## 5. Mobile clients and first connection test

**iPhone:** [Shadowrocket](https://apps.apple.com/de/app/shadowrocket/id932747118) **2.2.92** (primary); [Happ](https://apps.apple.com/de/app/happ-proxy-utility/id6504287215) **6.0.0** (backup). **Android:** [Happ 4.7.1](https://github.com/Happ-proxy/happ-android/releases/tag/4.7.1) primary (Xray-core 26.9.9; verify the installed build); [v2rayNG](https://github.com/2dust/v2rayNG/releases) backup. Google Play and direct APK releases can update on different schedules.

First Netcup profile: server `159.195.124.38`, port `443`, VLESS, transport XHTTP, path `/vpn`, REALITY, the SNI from group vars, your device UUID, X25519 public key / password and short ID. No XTLS Vision flow. The exact supported XHTTP mode/URL import varies by client: confirm in both installed apps before calling the profile working.

**Xray version:** `26.10.10` is pinned in group vars as an upstream **pre-release**, not an established compatible stable build. `26.3.27` is tagged latest stable but predates `freedom.finalRules` used by this configuration. Validate real browsing over Shadowrocket and Happ; do not downgrade blindly or assume that a successful ping equals usable traffic. Freeze the tested server/client versions before travel.

### 5.1. Создать ссылку `vless://` и QR-код на Mac

Выполни из корня репозитория, после заполнения SOPS-файла. Это экспорт существующего профиля, а не генерация новых ключей. `VPN_DEVICE` — поле `email` в `xray_clients`; для второго телефона укажи `android`, предварительно добавив и развернув его отдельный UUID.

```bash
brew install jq yq qrencode  # Если ещё не установлены; yq — версия из Homebrew.
VPN_DEVICE=iphone
VPN_PROFILE_DIR="$HOME/Library/Application Support/bedrin-vpn"
(
  set +x
  set -euo pipefail
  umask 077
  mkdir -p "$VPN_PROFILE_DIR"
  chmod 700 "$VPN_PROFILE_DIR"
  SECRETS="$(sops decrypt --output-type json secrets/netcup.sops.yml)"
  UUID="$(printf '%s' "$SECRETS" | jq -er --arg device "$VPN_DEVICE" '.xray_clients[] | select(.email == $device) | .id | select(length > 0)')"
  PRIVATE="$(printf '%s' "$SECRETS" | jq -er '.xray_reality_private_key | select(length > 0)')"
  SID="$(printf '%s' "$SECRETS" | jq -er '.xray_reality_short_id | select(length > 0)')"
  PUBLIC="$(xray x25519 -i "$PRIVATE" | awk '/^(Password|PublicKey):/{print $NF}')"
  test -n "$PUBLIC"
  SERVER="$(yq -er '.all.children.netcup.hosts.vpn-netcup.ansible_host' inventory/hosts.yml)"
  PORT="$(yq -er '.xray_port' inventory/group_vars/netcup.yml)"
  SNI="$(yq -er '.xray_reality_server_name' inventory/group_vars/netcup.yml)"
  XHTTP_PATH="$(yq -er '.xray_xhttp_path' inventory/group_vars/netcup.yml)"
  test -n "$SNI"
  test -n "$XHTTP_PATH"
  LINK="$(jq -nr --arg id "$UUID" --arg server "$SERVER" --arg port "$PORT" \
    --arg sni "$SNI" --arg pbk "$PUBLIC" --arg sid "$SID" \
    --arg path "$XHTTP_PATH" --arg name "Netcup-$VPN_DEVICE" '
    {encryption:"none", security:"reality", sni:$sni, fp:"chrome", pbk:$pbk,
     sid:$sid, type:"xhttp", path:$path, mode:"auto"}
    | to_entries | map(.key + "=" + (.value | @uri)) | join("&")
    | "vless://\($id)@\($server):\($port)?\(.)#\($name | @uri)"
  ')"
  printf '%s\n' "$LINK" > "$VPN_PROFILE_DIR/netcup-$VPN_DEVICE.txt"
  printf '%s' "$LINK" | qrencode -s 8 -o "$VPN_PROFILE_DIR/netcup-$VPN_DEVICE.png"
  chmod 600 "$VPN_PROFILE_DIR/netcup-$VPN_DEVICE.txt" "$VPN_PROFILE_DIR/netcup-$VPN_DEVICE.png"
)
```

В ссылку попадает REALITY `Password` / `PublicKey` (`pbk`); серверный `PrivateKey` остаётся только в памяти команды. Параметры кодируются по [формату ссылок VLESS](https://github.com/XTLS/Xray-core/discussions/716). TXT и PNG сохраняются вне Git; оба дают доступ к VPN — отправляй только владельцу этого профиля.

### 5.2. Добавить конфиг по QR-коду

В том же терминале открой PNG на Mac (можно также показать QR прямо в терминале):

```bash
open "$VPN_PROFILE_DIR/netcup-$VPN_DEVICE.png"
qrencode -t ansiutf8 < "$VPN_PROFILE_DIR/netcup-$VPN_DEVICE.txt"
```

На телефоне открой сканер QR **в VPN-приложении**: в Happ — добавление конфигурации → сканирование QR; в Shadowrocket — значок сканера на главном экране. Наведи камеру на экран Mac и сохрани профиль `Netcup-iphone` (или `Netcup-android`). Включи его, разреши добавление VPN-конфигурации iOS/Android и проверь реальное открытие сайтов через VPN.

### 5.3. Скопировать ссылку для отправки

В том же терминале скопируй **готовую ссылку** в буфер Mac и вставь её в личное сообщение нужному человеку:

```bash
pbcopy < "$VPN_PROFILE_DIR/netcup-$VPN_DEVICE.txt"
```

На телефоне скопируй полученную строку целиком, начиная с `vless://`. В Happ выбери добавление конфигурации → импорт из буфера; в Shadowrocket открой приложение и подтверди предложение импорта из буфера. Если оно не появляется, используй QR-код. [Happ поддерживает оба способа импорта](https://www.happ.su/main/ru/faq/adding-configuration-subscription).

После импорта проверь XHTTP, путь `/vpn`, REALITY, SNI, fingerprint `chrome`, свой UUID и short ID; Flow должен быть пустым. `mode=auto` выбирает режим на клиенте; если приложение не перенесло режим, укажи `auto` или `stream-one` для REALITY вручную. Успешное сканирование ещё не подтверждает работу VPN: совместимость установленных приложений требует теста на телефоне.

## 6. Troubleshooting

On Netcup: `sudo systemctl status bedrin-vpn`, `sudo journalctl -u bedrin-vpn -n 50`, `sudo docker compose -f /opt/bedrin-vpn/compose.yml ps`. To stop: `sudo systemctl disable --now bedrin-vpn`. Keep SSH/provider console access. No public Plex/JetKVM ports, no home routing, Cherry or CDN changes in this milestone.
