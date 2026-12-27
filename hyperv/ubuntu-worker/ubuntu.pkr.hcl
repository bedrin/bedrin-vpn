packer {
  required_version = ">= 1.14.0"
  required_plugins {
    hyperv = {
      source  = "github.com/hashicorp/hyperv"
      version = "1.1.5"
    }
  }
}

variable "vm_name" {
  type = string
}
variable "switch_name" {
  type = string
}
variable "build_path" {
  type = string
}
variable "seed_address" {
  type = string
}
variable "cpus" {
  type = number
}
variable "memory_mib" {
  type = number
}
variable "disk_mib" {
  type = number
}
variable "ssh_public_key" {
  type = string
}

source "hyperv-iso" "ubuntu" {
  iso_url          = "https://releases.ubuntu.com/26.04/ubuntu-26.04.1-desktop-amd64.iso"
  iso_checksum     = "sha256:601e30fbf5d97759367c632e2c33630665039b7e2158fd068403da3ccf1bda1f"
  iso_target_path  = "${var.build_path}/ubuntu-26.04.1-desktop-amd64.iso"
  temp_path        = var.build_path
  output_directory = "${var.build_path}/vm"

  vm_name                          = var.vm_name
  switch_name                      = var.switch_name
  generation                       = 2
  cpus                             = var.cpus
  memory                           = var.memory_mib
  disk_size                        = var.disk_mib
  enable_dynamic_memory            = false
  enable_virtualization_extensions = false
  enable_secure_boot               = true
  secure_boot_template             = "MicrosoftUEFICertificateAuthority"
  first_boot_device                = "DVD"
  headless                         = true
  skip_compaction                  = true

  http_bind_address = var.seed_address
  http_port_min     = 8741
  http_port_max     = 8741
  http_content = {
    "/meta-data" = "instance-id: ${var.vm_name}\nlocal-hostname: ${var.vm_name}\n"
    "/user-data" = templatefile("autoinstall.pkrtpl", {
      hostname = var.vm_name
      ssh_key  = var.ssh_public_key
    })
  }
  boot_wait = "5s"
  boot_command = [
    "c<wait>",
    "linux /casper/vmlinuz autoinstall ds=nocloud\\;s=http://${var.seed_address}:{{ .HTTPPort }}/ ---<enter><wait>",
    "initrd /casper/initrd<enter><wait>",
    "boot<enter>"
  ]

  # Autoinstall powers the VM off before Packer exports it.
  communicator     = "none"
  disable_shutdown = true
  shutdown_timeout = "90m"
}

build {
  sources = ["source.hyperv-iso.ubuntu"]
}
