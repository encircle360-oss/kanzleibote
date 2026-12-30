# Deployment

[Deutsch](../de/bereitstellung.md)

The desktop and Kanzleibote Connector run together, for one company: the connector hands documents to a folder that the company's own copy of the upload program watches, in the desktop next to it. Any system hands files in over the connector's plain HTTP interface ([Connector](connector.md)); each of its targets is mapped to a folder of one company (client) in the upload program. Neither part is an interface of or to the vendor's online services, and each company runs them for itself, with the personal sign-in of one of its people, not as a service for others.

`deploy/` holds two examples: a compose file for one machine and a Kubernetes example with one pod. Both are a starting point to read and adapt, not a finished installation.

## Layout

| | Compose (`deploy/compose/`) | Kubernetes (`deploy/kubernetes/`) |
|---|---|---|
| Desktop and connector | two services; the connector shares the desktop's PID namespace (`pid: service:desktop`) | one pod with both containers and `shareProcessNamespace: true` |
| Wine prefix with the sign-in | volume `kanzleibote-wine`, desktop only | PersistentVolumeClaim `kanzleibote-wine`, desktop only |
| Documents (`/data/docs`) | volume `kanzleibote-documents`, both | PersistentVolumeClaim `kanzleibote-documents`, both |
| Status (`/data/status`, `/watch/status`) | volume `kanzleibote-status`, read-only for the connector | `emptyDir`, read-only for the connector |
| Remote view, port 6080 | host loopback only | not exposed; `kubectl port-forward` |
| Connector, port 8090 | host loopback only | Service `kanzleibote-connector`, type ClusterIP |
| Secrets | `.env` next to the compose file, never committed | a Secret you create; referenced by name only |

The connector never mounts the Wine prefix. It runs read-only, without capabilities, without new privileges and under its own user id 1001 in the desktop's group 1000, with a temporary `/tmp`. The desktop runs as uid and gid 1000, also without capabilities and without new privileges. The desktop needs about 350 to 470 MB of memory at idle, the connector about 40 MB; the limits are 3 GiB and 256 MiB.

## Compose on one machine

```sh
cd deploy/compose
cp .env.example .env    # fill in DESKTOP_VIEW_PASSWORD and KANZLEIBOTE_API_TOKEN
docker compose up -d    # builds the desktop from desktop/ and the connector from connector/
docker compose logs desktop
```

`.env.example` names every variable with an empty value. Without `DESKTOP_ACCEPT_VENDOR_TERMS=yes`, the desktop downloads nothing and waits; the connector runs either way and reports the state. Setting the switch is your acceptance of the vendor's and Microsoft's terms ([Desktop](desktop.md#first-start-and-the-acceptance-switch)). Then sign in as the page [Sign-in](sign-in.md) describes, through an SSH tunnel to port 6080.

The connector listens on `127.0.0.1:8090` of the host. A system on another machine reaches it through a tunnel or a reverse proxy with TLS in front of it; every call carries `KANZLEIBOTE_API_TOKEN`.

## Kubernetes

**The example is meant for exactly one replica.** Never scale the Deployment up and never run a second copy of it for the same company: two instances would upload the same files twice and would share, and break, one person's sign-in. `strategy: Recreate` stops the old pod before a new one starts.

**The PersistentVolumeClaim `kanzleibote-wine` holds the user's sign-in.** Put it on an encrypted storage class (set `storageClassName` in `persistentvolumeclaim-wine.yaml`), keep it out of shared backups and snapshots, and restrict who may read it: RBAC on the namespace, and access to the nodes. One namespace per company keeps the sign-ins apart.

1. Build both images and push them to a registry the cluster can pull from; no image is published yet. Name the registry and the version under `images` in `deploy/kubernetes/kustomization.yaml`.
2. Create the Secret, with your own values, for example:

   ```sh
   kubectl -n <namespace> create secret generic kanzleibote \
     --from-literal=desktop-view-password='<at least 12 characters>' \
     --from-literal=api-token='<at least 32 characters>'
   ```

   The example references this Secret by name only (`secretKeyRef`); the repository holds no Secret.
3. Apply the example: `kubectl -n <namespace> apply -k deploy/kubernetes`
4. When you have decided to accept the vendor's and Microsoft's terms, set `DESKTOP_ACCEPT_VENDOR_TERMS` to `"yes"` in `deployment.yaml` and apply again.
5. Open the remote view on your own computer and sign in ([Sign-in](sign-in.md)):

   ```sh
   kubectl -n <namespace> port-forward deployment/kanzleibote 6080:6080
   ```

   then <http://127.0.0.1:6080/vnc.html>. The remote view has no Service and no Ingress on purpose.

Systems in the cluster reach the connector at `http://kanzleibote-connector.<namespace>.svc:8090`. The status volume is an `emptyDir`: the desktop writes it at every start and every 30 seconds, it lives as long as the pod, and nothing in it needs to survive the pod, so it needs no storage of its own. `/dev/shm` of the desktop is a memory `emptyDir` of 512 MiB, as in compose.

The pod runs as uid and gid 1000 with `fsGroup: 1000`, the connector as uid 1001 in group 1000, and `fsGroupChangePolicy: OnRootMismatch`, so that the volumes become writable without opening the group bits of every file at each start. The Wine prefix lives in the subfolder `prefix` of the volume, which the desktop creates with mode `700`. Both containers run without capabilities and without privilege escalation; the connector also with a read-only root file system. The connector has liveness and readiness probes; the desktop has none, because its remote view does not run while it waits for the acceptance switch.

`networkpolicy.yaml` is an example for clusters whose network plugin enforces NetworkPolicies: it lets in only the connector's port, from pods labelled `kanzleibote-client: "true"`, and lets out DNS and HTTPS to public addresses. Label the pods of the system that hands files in.

The manifests are checked in the CI against the Kubernetes schemas (`kubectl kustomize` and `kubeconform`). The example has not been run in a cluster.

## Security

- **The Wine volume holds the sign-in** ([Desktop](desktop.md#security-whoever-can-read-the-wine-volume-can-use-the-sign-in)). Encrypted storage, no shared backups, access only for the people who may use the sign-in.
- The connector shares the desktop's process namespace, but not its user id: it sees the desktop's process names and command lines, not their files or environment ([Desktop](desktop.md#security-whoever-can-read-the-wine-volume-can-use-the-sign-in)). Keep the connector's user id different from the desktop's.
- The remote view and the connector are never published on a public address.
- One company per installation, with the sign-in of one of its people.
