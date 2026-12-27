#Requires -RunAsAdministrator
[CmdletBinding()]
param(
    [ValidatePattern('^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\z')]
    [string]$VmName = 'bedrin-ubuntu-worker',
    [string]$SwitchName = 'Default Switch',
    [string]$StoragePath,
    [ValidateRange(2, 256)][int]$Cpu = 6,
    [ValidateRange(6, 1024)][int]$RamGiB = 16,
    [ValidateRange(32, 4096)][int]$DiskGiB = 200,
    [string]$SshPublicKeyPath = "$env:USERPROFILE\.ssh\bedrin-ubuntu-worker.pub",
    [switch]$ApplyOnly,
    [ipaddress]$GuestIp,
    [ValidateRange(1, 4)]
    [int]$RunnerCount = 4,
    [ValidatePattern('^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\z')][string]$RunnerRepository = 'bedrin/faina',
    [ValidatePattern('^[A-Za-z0-9][A-Za-z0-9_.-]{0,62}\z')][string]$RunnerLabel = 'faina-vps',
    [switch]$SkipRunner
)

$ErrorActionPreference = 'Stop'
if ($GuestIp -and (!$ApplyOnly -or $GuestIp.AddressFamily -ne 'InterNetwork')) {
    throw 'Use -GuestIp with -ApplyOnly and an IPv4 address.'
}
$hostSettings = Get-VMHost
$vm = Get-VM | Where-Object Name -eq $VmName
$ssh = (Get-Command ssh.exe -CommandType Application).Source
$scp = (Get-Command scp.exe -CommandType Application).Source
$identity = $SshPublicKeyPath -replace '\.pub$', ''
if ($identity -eq $SshPublicKeyPath -or !(Test-Path -LiteralPath $identity -PathType Leaf)) {
    $identity = $null
}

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
    if (!$computer.HypervisorPresent -or $computer.SystemType -ne 'x64-based PC') {
        throw 'The worker requires an x64 Windows host with active Hyper-V.'
    }
    if ($Cpu -gt $computer.NumberOfLogicalProcessors) {
        throw "Requested $Cpu vCPUs, but Windows reports $($computer.NumberOfLogicalProcessors) logical CPUs. Reduce -Cpu."
    }
    $freeRamGiB = $os.FreePhysicalMemory / 1MB
    $requiredRamGiB = $RamGiB + 4
    if ($freeRamGiB -lt $requiredRamGiB) {
        throw ('Windows has {0:N2} GiB of RAM available. This build requires {1} GiB ({2} GiB for the VM plus 4 GiB for Windows). Free up RAM or reduce -RamGiB.' -f $freeRamGiB, $requiredRamGiB, $RamGiB)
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
$sshReady = $false
$lastGuestIp = $null
Write-Host "Waiting up to 8 minutes for SSH from Windows to '$VmName'."
do {
    $ips = if ($GuestIp) { $GuestIp.IPAddressToString } else {
        Get-VMNetworkAdapter -VM $vm | Select-Object -ExpandProperty IPAddresses |
            Where-Object { $_ -match '^\d+\.\d+\.\d+\.\d+$' -and $_ -notlike '169.254.*' } |
            Sort-Object -Unique
    }
    if (@($ips).Count -gt 1) { throw 'Multiple guest IPv4 addresses. Reapply with -GuestIp from the VM console.' }
    if ($ips) {
        if ($ips -ne $lastGuestIp) {
            Write-Host "Checking $ips on TCP port 22 from Windows."
        }
        $lastGuestIp = $ips
        $client = [Net.Sockets.TcpClient]::new()
        try {
            $sshReady = $client.ConnectAsync($ips, 22).Wait(3000)
        } catch [System.AggregateException] {
            # The guest can acquire an IP before sshd starts.
            if ($_.Exception.InnerException -isnot [Net.Sockets.SocketException]) { throw }
        } finally {
            $client.Dispose()
        }
        if ($sshReady) { break }
    }
    Start-Sleep -Seconds 5
} while ((Get-Date) -lt $deadline)
if (!$sshReady) {
    $retry = "Check '$VmName' in VMConnect (Ctrl+Alt+F3), then retry with -ApplyOnly -VmName $VmName -GuestIp <console IPv4>."
    if (!$lastGuestIp) {
        throw "Hyper-V reported no usable IPv4 address for '$VmName' within 8 minutes. $retry"
    }
    throw "Windows could not connect to port 22 on $lastGuestIp within 8 minutes. $retry"
}

Write-Host "Guest IPv4 $ips. For a new host key, compare its fingerprint with the VMConnect tty3 banner."
$target = "worker-admin@$ips"
$sshOptions = @(
    '-o', "HostKeyAlias=$VmName", '-o', 'HostKeyAlgorithms=ssh-ed25519',
    '-o', 'PreferredAuthentications=publickey', '-o', 'ConnectTimeout=10'
)
if ($identity) { $sshOptions += @('-i', $identity, '-o', 'IdentitiesOnly=yes') }
$remoteDir = ".worker-$([guid]::NewGuid().ToString('N'))"
& $ssh @sshOptions -o StrictHostKeyChecking=ask $target "mkdir -m 700 $remoteDir"
if ($LASTEXITCODE) { throw 'SSH verification or authentication failed. See the runbook before reapplying.' }

$sshOptions += @('-o', 'StrictHostKeyChecking=yes')
$files = @('inventory.yml', 'worker.yml')
$play = "ansible-playbook -i inventory.yml worker.yml --connection=local -e ansible_host=127.0.0.1 -e worker_name=$VmName"
if (!$SkipRunner) {
    $files += @('runner.yml', 'bedrin-worker-runner.service')
    $play += " -e worker_runner_repository=$RunnerRepository -e worker_runner_label=$RunnerLabel -e worker_runner_count=$RunnerCount"
}
Push-Location -LiteralPath $PSScriptRoot
try {
    & $scp @sshOptions @files "${target}:$remoteDir/"
    if ($LASTEXITCODE) { throw 'Failed to copy the worker playbook.' }
} finally {
    Pop-Location
}

# Older guests built before ansible-core was included can also use -ApplyOnly.
$bootstrap = 'command -v ansible-playbook >/dev/null || (sudo apt-get update && sudo apt-get install -y ansible-core)'
$cleanup = "rm -- $($files -join ' ') && cd .. && rmdir $remoteDir"
$command = "cd $remoteDir && ($bootstrap) && $play && $cleanup"
if (!$SkipRunner -and (Get-Command gh.exe -ErrorAction SilentlyContinue)) {
    # Send the short-lived token only through the verified SSH session.
    $token = gh.exe api --method POST "repos/$RunnerRepository/actions/runners/registration-token" --jq .token
    if (!$LASTEXITCODE -and $token) {
        try {
            $token | & $ssh @sshOptions -T $target "read -r FAINA_RUNNER_TOKEN && export FAINA_RUNNER_TOKEN && $command"
        } finally {
            Remove-Variable token
        }
    } else {
        Write-Warning 'GitHub CLI could not obtain a token. Ansible will prompt if registration is needed.'
        & $ssh @sshOptions -t $target $command
    }
} else {
    & $ssh @sshOptions -t $target $command
}
if ($LASTEXITCODE) { throw "Provisioning failed in $remoteDir. Retry with -ApplyOnly -VmName $VmName after correcting the error." }
$identityOption = if ($identity) { '-i "' + $identity + '" ' } else { '' }
Write-Host "To set the desktop password, run: ssh.exe -t ${identityOption}-o StrictHostKeyChecking=yes -o HostKeyAlias=$VmName $target sudo passwd worker-admin"
