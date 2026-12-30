# Deployment

[Deutsch](../de/bereitstellung.md)

The desktop and Kanzleibote Connector run together, for one company: the connector hands documents to a folder that the company's own copy of the upload program watches, in the desktop next to it. Any system hands files in over the connector's plain HTTP interface ([Connector](connector.md)); the connector serves only the companies (adviser and client numbers) of the upload program that its configuration allows. Neither part is an interface of or to the vendor's online services, and each company runs them for itself, with the personal sign-in of one of its people, not as a service for others.

`deploy/` holds two examples: a compose file for one machine and a Kubernetes example with one pod. Both are a starting point to read and adapt, not a finished installation. What the desktop is and is not, and everything about it, is on the page [Desktop](desktop.md).

## Requirements

- **amd64 only.** The upload program is a Windows x64 program, so the desktop image exists for amd64 (x86-64) only; it does not run on arm64, and emulation is not supported. The connector is built for amd64 and arm64, but it shares the desktop's pod or machine, so the whole installation needs amd64. In a cluster with arm64 nodes, the Kubernetes example selects amd64 nodes with `nodeSelector: kubernetes.io/arch: amd64`.
- Compose: Docker or Podman with compose on one machine. Kubernetes: a cluster with at least one amd64 node, a storage class (encrypted for the Wine volume) and `kubectl`.
- Memory, disk, the vendor contract and the personal sign-in as on the page [Desktop](desktop.md#requirements).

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

![docker compose ps after the start](../bilder/compose-ps.svg)

`.env.example` names every variable with an empty value. Without `DESKTOP_ACCEPT_VENDOR_TERMS=yes`, the desktop downloads nothing and waits; the connector runs either way and reports the state. Setting the switch is your acceptance of the vendor's and Microsoft's terms ([Desktop](desktop.md#first-start-and-the-acceptance-switch)). Then sign in as the page [Sign-in](sign-in.md) describes, through an SSH tunnel to port 6080.

Once the company folder exists in the program, name the company in `KANZLEIBOTE_COMPANIES_ALLOWED` and start the connector again ([Allowed companies](#allowed-companies)).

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

   ![The pod, the claims and the Service of the example](../bilder/kubernetes-get.svg)
4. When you have decided to accept the vendor's and Microsoft's terms, set `DESKTOP_ACCEPT_VENDOR_TERMS` to `"yes"` in `deployment.yaml` and apply again.
5. Open the remote view on your own computer and sign in ([Sign-in](sign-in.md)):

   ```sh
   kubectl -n <namespace> port-forward deployment/kanzleibote 6080:6080
   ```

   ![kubectl port-forward to the remote view](../bilder/kubernetes-port-forward.svg)

   then <http://127.0.0.1:6080/vnc.html>. The remote view has no Service and no Ingress on purpose.
6. After the company folder is set up in the program, name the company in `KANZLEIBOTE_COMPANIES_ALLOWED` in `deployment.yaml` and apply again ([Allowed companies](#allowed-companies)).

Systems in the cluster reach the connector at `http://kanzleibote-connector.<namespace>.svc:8090`. The status volume is an `emptyDir`: the desktop writes it at every start and every 30 seconds, it lives as long as the pod, and nothing in it needs to survive the pod, so it needs no storage of its own. `/dev/shm` of the desktop is a memory `emptyDir` of 512 MiB, as in compose.

The pod runs as uid and gid 1000 with `fsGroup: 1000`, the connector as uid 1001 in group 1000, and `fsGroupChangePolicy: OnRootMismatch`, so that the volumes become writable without opening the group bits of every file at each start. The Wine prefix lives in the subfolder `prefix` of the volume, which the desktop creates with mode `700`. Both containers run without capabilities and without privilege escalation; the connector also with a read-only root file system. The connector has liveness and readiness probes; the desktop has none, because its remote view does not run while it waits for the acceptance switch.

`networkpolicy.yaml` is an example for clusters whose network plugin enforces NetworkPolicies: it lets in only the connector's port, from pods labelled `kanzleibote-client: "true"`, and lets out DNS and HTTPS to public addresses. Label the pods of the system that hands files in.

The manifests are checked in the CI against the Kubernetes schemas (`kubectl kustomize` and `kubeconform`). The example has not been run in a cluster.

## Allowed companies

The connector serves only the companies of the upload program named in `KANZLEIBOTE_COMPANIES_ALLOWED`, as adviser and client number separated by a hyphen, several separated by commas, for example `29098-55003`. Empty, as in both examples, means none. The company's folder in the program must be named after the scheme adviser number - client number ([Sign-in](sign-in.md#setting-up-the-company-folder-first-time-only)). In compose the value comes from `.env`; in Kubernetes it is a plain value in `deployment.yaml`, which a ConfigMap may supply instead. `GET /v1/companies` on the connector shows which companies it found and serves ([Connector](connector.md)).

## Time zone

The program writes the times in its log without an offset, in the desktop's time zone, and the connector reads them in the zone of `KANZLEIBOTE_WATCHER_LOG_TIME_ZONE`. Both examples therefore set one zone three times: `TZ` of the desktop, `TZ` of the connector and `KANZLEIBOTE_WATCHER_LOG_TIME_ZONE`. In compose, `KANZLEIBOTE_TIME_ZONE` in `.env` sets all three (empty: `Europe/Berlin`); in Kubernetes, change the three values in `deployment.yaml` together.

## Upgrades

- Rebuild the images ([Desktop](desktop.md#upgrades) for Wine, the program and the runtimes) and re-create the containers: `docker compose up -d --build`, or push the new images, change their version under `images` in `kustomization.yaml` and apply again. `strategy: Recreate` stops the old pod first.
- The volumes stay, and with them the installed program, its sign-in and the connector's records.

## Troubleshooting

| What you see | Why | What to do |
|---|---|---|
| The pod stays `Pending` with "didn't match Pod's node affinity/selector" | no amd64 node | add an amd64 node; the desktop does not run on arm64 |
| `exec format error` in the desktop's log | the image runs on an arm64 machine | run it on amd64 |
| The pod stays `Pending` on its claims | no storage class, or none set | set `storageClassName` in the claims |
| `CreateContainerConfigError` | the Secret `kanzleibote` or one of its keys is missing | create it as in step 2 |
| The connector serves no company | `KANZLEIBOTE_COMPANIES_ALLOWED` is empty, or the folder is not named adviser-client | name the company and check the folder name ([Allowed companies](#allowed-companies)) |
| Uploads are matched to the wrong files | the time zones differ | set one zone for both containers ([Time zone](#time-zone)) |

Everything about the desktop itself is under [Troubleshooting](desktop.md#troubleshooting) on the page Desktop.

## Security

- **The Wine volume holds the sign-in** ([Desktop](desktop.md#security-whoever-can-read-the-wine-volume-can-use-the-sign-in)). Encrypted storage, no shared backups, access only for the people who may use the sign-in.
- The connector shares the desktop's process namespace, but not its user id: it sees the desktop's process names and command lines, not their files or environment ([Desktop](desktop.md#security-whoever-can-read-the-wine-volume-can-use-the-sign-in)). Keep the connector's user id different from the desktop's.
- The remote view and the connector are never published on a public address.
- One company per installation, with the sign-in of one of its people.
