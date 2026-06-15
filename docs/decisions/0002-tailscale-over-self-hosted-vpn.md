# 0002 - Tailscale over a self-hosted VPN

## Context

Home and cloud need a private path for all admin traffic: SSH, the Wazuh agent to
manager link, and the CI runner deploying to production. The home server sits
behind a consumer router with no static public IP and no inbound port-forwarding I
want to maintain. The options were a self-hosted WireGuard or OpenVPN concentrator,
or a managed mesh like Tailscale.

## Decision

Tailscale (WireGuard under the hood), one flat tailnet across every node.

- **No port-forwarding.** Nodes connect outbound to the coordination server and
  punch through NAT, so the home router needs no inbound rules and the home server
  needs no public IP. A self-hosted concentrator would mean opening a port to the
  internet, which is exactly the surface I am trying to remove.
- **MagicDNS.** Nodes are reachable by name, so configs and scripts reference
  stable hostnames instead of addresses that can change.
- **ACLs.** Access between nodes is policy, not per-host firewall edits.
- **Mesh, not hub-and-spoke.** Every node dials every other node directly; there
  is no concentrator to be a bottleneck or a single point of failure.

## Consequences

- The control plane is a third party. For a personal lab the trade-off is worth
  the operational simplicity; the data plane is still end-to-end WireGuard.
- Public SSH is closed on every host. UFW allows `22` only from the Tailscale CGNAT
  range `100.64.0.0/10`. See [`../security.md`](../security.md).
- A self-hosted control plane (Headscale or NetBird) is a known migration path if I
  ever want to drop the dependency. Noted, not planned.

See [`../networking.md`](../networking.md) for the mesh detail.
