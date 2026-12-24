---
checked: 1.14
news: https://github.com/hashicorp/terraform/releases
match:
  - "**/*.tf"
  - .terraform.lock.hcl
---
# Terraform and OpenTofu

Checked against Terraform 1.14. OpenTofu follows the same rules.

Agents never run `apply` or `destroy`: they change real infrastructure. Proof is `plan` output.

## Check with
`terraform fmt -check -recursive`, `terraform validate`, `tflint` or `checkov` if installed, and `terraform plan` against a non-production workspace when credentials allow.

## Avoid, and do this instead
- **Unpinned providers and modules.** Pin `required_providers` versions and module `version`/`ref`, and commit `.terraform.lock.hcl`.
- **Secrets in `.tf` files or committed `.tfvars`.** Read them from a secret manager or environment, and mark variables `sensitive = true`.
- **Local state.** Use a remote backend with locking.
- **Ingress open to `0.0.0.0/0`** on anything but a public load balancer. Restrict the CIDR.
- **Renaming a resource or module.** Terraform destroys and recreates it. Add a `moved` block.
- **`count` for a list of named things.** Removing one shifts every index and recreates the rest. Use `for_each` with stable keys.
- **Storage without encryption or with public access.** Turn on encryption and block public access unless the task asks for it.
