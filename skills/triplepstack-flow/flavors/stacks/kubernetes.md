---
checked: 1.35
news: https://kubernetes.io/releases/
match:
  - "**/Chart.yaml"
  - kustomization.yaml
  - "**/kustomization.yaml"
  - skaffold.yaml
---
# Kubernetes and Helm

Checked against Kubernetes 1.35 and Helm 4.

Agents never apply to a live cluster. Proof is a server-side dry run, rendered templates, and schema checks.

## Check with
`helm lint` and `helm template` for charts, `kubectl kustomize` for overlays, and `kubeconform` (or `kubectl apply --dry-run=server` against a test cluster) for the rendered output.

## Avoid, and do this instead
- **No resource requests and limits.** Set CPU and memory requests, and a memory limit.
- **`image: name:latest` or no tag.** Pin a version; use a digest for production.
- **Containers that run as root or privileged.** Set `securityContext`: `runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem: true`, drop all capabilities.
- **No readiness probe.** Traffic reaches pods before they can serve. Add readiness (and liveness where a restart helps).
- **Secrets in ConfigMaps or plain manifests.** Use Secrets from an external store (External Secrets, sealed secrets, CSI driver).
- **`hostPath` volumes and `hostNetwork`.** Avoid unless the workload is a node agent.
- **One replica and no PodDisruptionBudget** for something that must stay up during node drains.
