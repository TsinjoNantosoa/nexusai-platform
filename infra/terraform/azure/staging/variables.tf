variable "subscription_id" {
  description = "Azure subscription used only after owner approval."
  type        = string
  sensitive   = true
}

variable "tenant_id" {
  description = "Azure tenant used by the owner-approved OIDC or local login."
  type        = string
  sensitive   = true
}

variable "resource_group_name" {
  description = "Resource group for the isolated staging environment."
  type        = string
  default     = "nexusai-staging-rg"
}

variable "location" {
  description = "Azure region selected after checking student-credit availability."
  type        = string
  default     = "westeurope"
}

variable "name_prefix" {
  description = "Globally unique lowercase resource prefix."
  type        = string
  default     = "nexusai-stg"

  validation {
    condition     = can(regex("^[a-z0-9-]{3,20}$", var.name_prefix))
    error_message = "name_prefix must contain only lowercase letters, digits and hyphens."
  }
}

variable "admin_username" {
  description = "Dedicated Linux deployment operator; password login remains disabled."
  type        = string
  default     = "nexusai-deploy"
}

variable "admin_ssh_public_key" {
  description = "Owner-controlled SSH public key. Never commit the private key."
  type        = string
  sensitive   = true
}

variable "allowed_ssh_cidr" {
  description = "Single owner-controlled CIDR allowed to reach SSH."
  type        = string

  validation {
    condition     = can(cidrhost(var.allowed_ssh_cidr, 0))
    error_message = "allowed_ssh_cidr must be a valid CIDR."
  }
}

variable "public_ingress_cidrs" {
  description = "Explicit CIDRs allowed to reach HTTP/HTTPS; empty denies public web ingress."
  type        = set(string)
  default     = []
}

variable "vm_size" {
  description = "Small staging VM size; verify regional and student-credit availability."
  type        = string
  default     = "Standard_B2s"
}

variable "data_disk_size_gb" {
  description = "Encrypted managed disk for PostgreSQL and release data."
  type        = number
  default     = 64

  validation {
    condition     = var.data_disk_size_gb >= 32
    error_message = "data_disk_size_gb must be at least 32 GB."
  }
}

variable "tags" {
  description = "Mandatory ownership and cost tags."
  type        = map(string)
  default = {
    application = "nexusai"
    environment = "staging"
    managed_by  = "terraform"
    owner       = "tsinjo"
  }
}
