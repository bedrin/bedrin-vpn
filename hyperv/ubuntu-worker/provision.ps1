#Requires -RunAsAdministrator
[CmdletBinding()]
param(
    [ValidatePattern('^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$')]
    [string]$VmName = 'bedrin-ubuntu-worker-1',
    [string]$SwitchName = 'Default Switch',
    [string]$StoragePath,
    [ValidateRange(2, 256)][int]$Cpu = 8,
    [ValidateRange(6, 1024)][int]$RamGiB = 24,
    [ValidateRange(32, 4096)][int]$DiskGiB = 200,
    [string]$SshPublicKeyPath = "$env:USERPROFILE\.ssh\id_ed25519.pub",
    [switch]$ApplyOnly,
    [ipaddress]$GuestIp,
    [ValidatePattern('^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$')][string]$RunnerRepository,
    [ValidatePattern('^[A-Za-z0-9][A-Za-z0-9_.-]{0,62}$')][string]$RunnerLabel
)

$ErrorActionPreference = 'Stop'
if ([bool]$RunnerRepository -ne [bool]$RunnerLabel) { throw 'Supply both runner inputs to enable registration.' }
if ($GuestIp -and (!$ApplyOnly -or $GuestIp.AddressFamily -ne 'InterNetwork')) {
    throw 'Use -GuestIp with -ApplyOnly and an IPv4 address.'
}
$hostSettings = Get-VMHost
$vm = Get-VM | Where-Object Name -eq $VmName
& wsl.exe --cd $PSScriptRoot --exec sh -c 'test -r worker.yml && command -v ansible-playbook && command -v ssh && command -v ssh-keyscan'
if ($LASTEXITCODE) { throw 'The default WSL distribution needs Ansible, OpenSSH and access to this checkout.' }

if ($ApplyOnly) {
    if (!$vm -or $vm.State -ne 'Running') { throw 'Start the existing worker in Hyper-V before reapplying.' }
} else {
    if ($vm) { throw "VM '$VmName' already exists. Use -ApplyOnly to reapply Ansible." }
    $packer = (Get-Command packer.exe -CommandType Application).Source
    if (!(Get-VMSwitch | Where-Object Name -eq $SwitchName)) { throw "Switch '$SwitchName' does not exist." }
    $interface = "vEthernet ($SwitchName)"
    $address = @(Get-NetIPAddress -AddressFamily IPv4 | Where-Object {
        $_.InterfaceAlias -eq $interface -and $_.AddressState -eq 'Preferred' -and $_.IPAddress -notlike '169.254.*'
    })
    if ($address.Count -ne 1) { throw "Switch '$SwitchName' needs one usable IPv4 address on its host vEthernet adapter." }
    if (Get-NetTCPConnection -State Listen -LocalPort 8741 -ErrorAction SilentlyContinue) {
        throw 'Packer seed port TCP 8741 is already in use.'
    }

    $computer = Get-CimInstance Win32_ComputerSystem
    $os = Get-CimInstance Win32_OperatingSystem
    if (!$computer.HypervisorPresent -or $computer.SystemType -ne 'x64-based PC' -or
        $Cpu -gt $computer.NumberOfLogicalProcessors -or $os.FreePhysicalMemory * 1KB -lt ($RamGiB + 4) * 1GB) {
        throw 'Need active x64 Hyper-V, sufficient logical CPUs, and guest RAM plus 4 GiB available for Windows.'
    }

    if (!$StoragePath) { $StoragePath = $hostSettings.VirtualMachinePath }
    $storage = Get-Item -LiteralPath $StoragePath
    if (!$storage.PSIsContainer -or $storage.FullName -notmatch '^[A-Za-z]:\\') {
        throw 'VM storage must be an existing directory on a local Windows volume.'
    }
    $build = Join-Path $storage.FullName $VmName
    if (Test-Path -LiteralPath $build) { throw "Storage already exists at '$build'. Inspect it before retrying." }
    $probe = Join-Path $storage.FullName ([guid]::NewGuid().ToString())
    [IO.File]::Open($probe, [IO.FileMode]::CreateNew).Dispose()
    try {
        $volume = Get-Volume -FilePath $probe
    } finally {
        Remove-Item -LiteralPath $probe
    }
    $systemVolume = Get-Volume -DriveLetter $env:SystemDrive.TrimEnd(':')
    if ($volume.SizeRemaining -lt 100GB -or $systemVolume.SizeRemaining -lt 100GB) {
        Write-Warning 'Free space is below 100 GiB on a host volume. Review caches and checkpoints.'
    }
    # Budget one full build disk and one full export, plus the 6.04 GiB ISO and overhead.
    $requiredGiB = 2 * $DiskGiB + 10
    if ($volume.FileSystem -notin @('NTFS', 'ReFS') -or $volume.SizeRemaining -lt $requiredGiB * 1GB -or
        $systemVolume.SizeRemaining -lt 4GB) {
        throw "Need $requiredGiB GiB free on the NTFS/ReFS destination and at least 4 GiB free on the Windows volume."
    }

    $key = (Get-Content -LiteralPath $SshPublicKeyPath -Raw).Trim()
    if ($key -cnotmatch '^(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(256|384|521)) [A-Za-z0-9+/]+={0,2}( [^\r\n]*)?$') {
        throw 'Supply a single OpenSSH public key file.'
    }
    & $packer init "$PSScriptRoot\ubuntu.pkr.hcl"
    if ($LASTEXITCODE) { throw 'Packer initialization failed.' }

    New-Item -ItemType Directory -Path $build | Out-Null
    $varFile = Join-Path $build 'build.pkrvars.json'
    $buildVariables = @{
        vm_name = $VmName
        switch_name = $SwitchName
        build_path = $build
        seed_address = $address[0].IPAddress
        cpus = $Cpu
        memory_mib = $RamGiB * 1024
        disk_mib = $DiskGiB * 1024
        ssh_public_key = ($key -split ' ')[0..1] -join ' '
    }
    [IO.File]::WriteAllText($varFile, ($buildVariables | ConvertTo-Json))

    $rule = New-NetFirewallRule -DisplayName "Packer Ubuntu seed for $VmName" -Direction Inbound -Action Allow `
        -Program $packer -Protocol TCP -LocalPort 8741 -LocalAddress $address[0].IPAddress `
        -InterfaceAlias $interface -RemoteAddress LocalSubnet
    $cacheBefore = $env:PACKER_CACHE_DIR
    $env:PACKER_CACHE_DIR = $build
    try {
        & $packer build "-var-file=$varFile" "$PSScriptRoot\ubuntu.pkr.hcl"
        if ($LASTEXITCODE) { throw "Packer failed. Inspect Hyper-V and '$build' before retrying." }
    } finally {
        $env:PACKER_CACHE_DIR = $cacheBefore
        Remove-NetFirewallRule -Name $rule.Name
    }

    $config = @(Get-ChildItem -LiteralPath (Join-Path $build 'vm') -Filter '*.vmcx' -Recurse -File)
    if ($config.Count -ne 1 -or (Get-VM | Where-Object Name -eq $VmName)) {
        throw "Unexpected export or VM name collision. Inspect '$build'."
    }
    $vm = Import-VM -Path $config[0].FullName -Register
    Set-VM -VM $vm -AutomaticCheckpointsEnabled $false
    $disk = Get-VMHardDiskDrive -VM $vm
    Set-VMFirmware -VM $vm -FirstBootDevice $disk
    Start-VM -VM $vm | Out-Null
}

$deadline = (Get-Date).AddMinutes(8)
do {
    $ips = if ($GuestIp) { $GuestIp.IPAddressToString } else {
        Get-VMNetworkAdapter -VM $vm | Select-Object -ExpandProperty IPAddresses |
            Where-Object { $_ -match '^\d+\.\d+\.\d+\.\d+$' -and $_ -notlike '169.254.*' } |
            Sort-Object -Unique
    }
    if (@($ips).Count -gt 1) { throw 'Multiple guest IPv4 addresses. Reapply with -GuestIp from the VM console.' }
    if ($ips) {
        $keyScan = & wsl.exe --exec ssh-keyscan -T 3 -t ed25519 $ips 2>$null
        if ($keyScan) { break }
    }
    Start-Sleep -Seconds 5
} while ((Get-Date) -lt $deadline)
if (!$keyScan) { throw 'Guest SSH discovery timed out. Use VMConnect to check the guest and reapply with -GuestIp.' }

Write-Host "Guest IPv4 $ips. For a new host key, compare its fingerprint with the VMConnect tty3 banner."
& wsl.exe --exec ssh -o StrictHostKeyChecking=ask -o "HostKeyAlias=$VmName" -o HostKeyAlgorithms=ssh-ed25519 `
    -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no -o ConnectTimeout=10 "worker-admin@$ips" true
if ($LASTEXITCODE) { throw 'SSH verification or authentication failed. See the runbook before reapplying.' }

$ansibleArgs = @(
    '--ssh-common-args', "-o StrictHostKeyChecking=yes -o HostKeyAlias=$VmName -o HostKeyAlgorithms=ssh-ed25519",
    '--extra-vars', "ansible_host=$ips worker_name=$VmName"
)
if ($RunnerRepository) {
    $ansibleArgs += @('--extra-vars', "worker_runner_repository=$RunnerRepository worker_runner_label=$RunnerLabel")
}
& wsl.exe --cd $PSScriptRoot --exec ansible-playbook -i inventory.yml worker.yml @ansibleArgs
if ($LASTEXITCODE) { throw 'Ansible failed. Use -ApplyOnly after correcting the error.' }
