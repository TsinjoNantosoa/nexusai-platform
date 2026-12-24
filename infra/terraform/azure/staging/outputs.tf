output "resource_group_name" {
  value = azurerm_resource_group.this.name
}

output "public_ip_address" {
  value = azurerm_public_ip.app.ip_address
}

output "private_ip_address" {
  value = azurerm_network_interface.app.private_ip_address
}

output "ssh_command" {
  value = "ssh ${var.admin_username}@${azurerm_public_ip.app.ip_address}"
}
