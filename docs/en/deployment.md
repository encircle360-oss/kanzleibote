# Deployment

[Deutsch](../de/bereitstellung.md)

Any system hands files in over the plain HTTP interface of Kanzleibote Connector ([Connector](connector.md)), and the connector delivers them to the vendor's document store in one of two modes, which can be enabled independently:

- **folder mode:** the connector hands documents to a folder that the user's own copy of the upload program watches, in the desktop next to it. It needs the desktop and the personal sign-in of one person.
- **mail mode:** the connector itself mails each document to the upload address of the document store for its company and kind. It needs no desktop and no sign-in, but it sends documents only, without document ids, so the bookings at the tax office are not linked to their images.

Neither mode is an interface of or to the vendor's online services, and each company runs the connector for itself, not as a service for others. `deploy/` holds both shapes, each as a compose file for one machine and as a Kubernetes example with one pod. They are a starting point to read and adapt, not a finished installation. What the desktop is and is not, and everything about it, is on the page [Desktop](desktop.md).

## Which shape to take

| | Desktop shape (`deploy/compose/desktop/`, `deploy/kubernetes/desktop/`) | Mail shape (`deploy/compose/mail/`, `deploy/kubernetes/mail/`) |
|---|---|---|
| Containers | desktop and connector, sharing the process namespace | connector alone |
| Modes | folder mode; the mail mode may be enabled as well | mail mode |
| Architecture | amd64 only | amd64 or arm64 |
| Sign-in | one person's personal sign-in, by hand, about every 30 days | none; an SMTP account and the upload addresses |
| Document ids, bookings linked to images | through the XML package (the package kind), only for companies whose document store is on the previous version, listed in `KANZLEIBOTE_COMPANIES_PREVIOUS_STORE` ([Desktop](desktop.md#observed)) | no; the package kind is never mailed |
| What to keep safe | the Wine volume with the sign-in | the SMTP password |

Take the mail shape when the tax office needs the documents only, or as a start without a desktop. Take the desktop shape when the bookings are to be linked to their images, or the uploads should run through the upload program.

## Requirements

- **Desktop shape: amd64 only.** The upload program is a Windows x64 program, so the desktop image exists for amd64 (x86-64) only; it does not run on arm64, and emulation is not supported. The connector is built for amd64 and arm64, but it shares the desktop's pod or machine, so the whole desktop shape needs amd64. The mail shape runs on amd64 and arm64. In a cluster with arm64 nodes, the Kubernetes example selects amd64 nodes with `nodeSelector: kubernetes.io/arch: amd64`.
- Compose: Docker or Podman with compose on one machine. Kubernetes: a cluster with at least one amd64 node, a storage class (encrypted for the Wine volume) and `kubectl`.
- Memory, disk, the vendor contract and the personal sign-in as on the page [Desktop](desktop.md#requirements).

## The desktop shape

### Layout

| | Compose (`deploy/compose/desktop/`) | Kubernetes (`deploy/kubernetes/desktop/`) |
|---|---|---|
| Desktop and connector | two services; the connector shares the desktop's PID namespace (`pid: service:desktop`) | one pod with both containers and `shareProcessNamespace: true` |
| Wine prefix with the sign-in | volume `kanzleibote-wine`, desktop only | PersistentVolumeClaim `kanzleibote-wine`, desktop only |
| Documents (`/data/docs`) | volume `kanzleibote-documents`, both | PersistentVolumeClaim `kanzleibote-documents`, both |
| Status (`/data/status`, `/watch/status`) | volume `kanzleibote-status`, read-only for the connector | `emptyDir`, read-only for the connector |
| The connector's records (`/data/records`) | volume `kanzleibote-records`, connector only | PersistentVolumeClaim `kanzleibote-records`, connector only |
| Remote view, port 6080 | host loopback only | not exposed; `kubectl port-forward` |
| Connector, port 8090 | host loopback only | Service `kanzleibote-connector`, type ClusterIP |
| Secrets | `.env` next to the compose file, never committed | a Secret you create; referenced by name only |

The connector never mounts the Wine prefix. It runs read-only, without capabilities, without new privileges and under its own user id 1001 in the desktop's group 1000, with a temporary `/tmp`. The desktop runs as uid and gid 1000, also without capabilities and without new privileges. The desktop needs about 350 to 470 MB of memory at idle, the connector about 40 MB; the limits are 3 GiB and 256 MiB.

### Compose on one machine

```sh
cd deploy/compose/desktop
cp .env.example .env    # fill in DESKTOP_VIEW_PASSWORD and KANZLEIBOTE_API_TOKEN
docker compose up -d    # builds the desktop from desktop/ and the connector from connector/
docker compose logs desktop
```

![docker compose ps after the start](../bilder/compose-ps.svg)

`.env.example` names every variable with an empty value. Without `DESKTOP_ACCEPT_VENDOR_TERMS=yes`, the desktop downloads nothing and waits; the connector runs either way and reports the state. Setting the switch is your acceptance of the vendor's and Microsoft's terms ([Desktop](desktop.md#first-start-and-the-acceptance-switch)). Then sign in as the page [Sign-in](sign-in.md) describes, through an SSH tunnel to port 6080.

Once the company folder exists in the program, name the company in `KANZLEIBOTE_COMPANIES_ALLOWED` and start the connector again ([Allowed companies](#allowed-companies)).

The connector listens on `127.0.0.1:8090` of the host. A system on another machine reaches it through a tunnel or a reverse proxy with TLS in front of it; every call carries `KANZLEIBOTE_API_TOKEN`.

### Kubernetes

**The example is meant for exactly one replica.** Never scale the Deployment up and never run a second copy of it for the same company: two instances would upload the same files twice and would share, and break, one person's sign-in. `strategy: Recreate` stops the old pod before a new one starts.

**The PersistentVolumeClaim `kanzleibote-wine` holds the user's sign-in.** Put it on an encrypted storage class (set `storageClassName` in `persistentvolumeclaim-wine.yaml`), keep it out of shared backups and snapshots, and restrict who may read it: RBAC on the namespace, and access to the nodes. One namespace per company keeps the sign-ins apart.

1. Build both images and push them to a registry the cluster can pull from; no image is published yet. Name the registry and the version under `images` in `deploy/kubernetes/desktop/kustomization.yaml`.
2. Create the Secret, with your own values, for example:

   ```sh
   kubectl -n <namespace> create secret generic kanzleibote \
     --from-literal=desktop-view-password='<at least 12 characters>' \
     --from-literal=api-token='<at least 32 characters>'
   ```

   The example references this Secret by name only (`secretKeyRef`); the repository holds no Secret.
3. Apply the example: `kubectl -n <namespace> apply -k deploy/kubernetes/desktop`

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

`networkpolicy.yaml` is an example for clusters whose network plugin enforces NetworkPolicies: it lets in only the connector's port, from pods labelled `kanzleibote-client: "true"`, and lets out DNS, HTTPS and, for the certificate authorities' revocation lists that the first start's signature check needs, HTTP (port 80) to public addresses, IPv4 and IPv6. Label the pods of the system that hands files in. The remote view listens on the pod's loopback (`DESKTOP_VIEW_ADDRESS=127.0.0.1`), so other pods do not reach it even without the policy, and its password comes from the Secret as a file (`DESKTOP_VIEW_PASSWORD_FILE`). The pod has 60 seconds to stop (`terminationGracePeriodSeconds`), so that Wine writes the stored sign-in.

The manifests are checked in the CI against the Kubernetes schemas (`kubectl kustomize` and `kubeconform`). The example has not been run in a cluster.

## The mail shape

The connector alone, with `KANZLEIBOTE_MODES_MAIL_ENABLED=true` and the folder mode off: no desktop, no status volume, no shared process namespace, and no node selector, since the connector runs on amd64 and arm64. Its settings:

| Setting | What it is |
|---|---|
| `KANZLEIBOTE_MODES_MAIL_SMTP_HOST`, `KANZLEIBOTE_MODES_MAIL_SMTP_PORT` | the mail server the connector sends through (port 587 by default) |
| `KANZLEIBOTE_MODES_MAIL_SMTP_TLS` | `starttls` (default), `implicit`, or `none`, which also needs `KANZLEIBOTE_MODES_MAIL_SMTP_ALLOW_PLAIN=true` |
| `KANZLEIBOTE_MODES_MAIL_SMTP_USERNAME` | the account on the server |
| `KANZLEIBOTE_MODES_MAIL_SMTP_PASSWORD` or `KANZLEIBOTE_MODES_MAIL_SMTP_PASSWORD_FILE` | its password, never both: in compose from `.env`, in Kubernetes as a file from the Secret |
| `KANZLEIBOTE_MODES_MAIL_SMTP_FROM` | the sender address, an address of the company that the document store accepts |
| `KANZLEIBOTE_COMPANIES_ALLOWED` | the companies the connector mails for; every company of the configuration file must be listed |
| `KANZLEIBOTE_LIMITS_MAX_EXPANDED_BYTES` | how far a ZIP that is unpacked may expand in all, in every mode (default `200MB`) |
| `kanzleibote.modes.mail.companies."[adviser-client]".kinds` | per company and kind of document the upload address the document store shows for it, in `/config/application.yaml`, read with `SPRING_CONFIG_ADDITIONAL_LOCATION=file:/config/` |

The connector keeps its records and its mail outbox in `KANZLEIBOTE_RECORDS` (`/data/records`), on a volume of its own that only the connector's user can read. That is the volume that matters in the mail shape; mail mode alone places no file in a folder, so the mail shape has no documents volume. Limits, retries and everything the connector does with each document are on the page [Connector](connector.md).

**Compose:**

```sh
cd deploy/compose/mail
cp .env.example .env                          # token, SMTP settings, sender
cp kanzleibote.example.yaml kanzleibote.yaml  # companies, kinds and upload addresses
docker compose up -d
```

The volume `kanzleibote-mail-records` keeps the connector's records and outbox; port 8090 is published on the host's loopback only.

**Kubernetes:** create the Secret `kanzleibote-mail` with the keys `api-token` and `smtp-password` (`kubectl create secret generic … --from-literal`, as in `kustomization.yaml`); the password reaches the connector as a file (`KANZLEIBOTE_MODES_MAIL_SMTP_PASSWORD_FILE`). Put the upload addresses into `configmap.yaml`, and the allowed companies, the SMTP host, user and sender into `deployment.yaml`, then `kubectl -n <namespace> apply -k deploy/kubernetes/mail`. One replica with `strategy: Recreate`, as in the desktop shape: two instances would mail every document twice. The example NetworkPolicy lets out DNS and SMTP submission (587, 465) to public addresses, IPv4 and IPv6.

## Several companies

One desktop holds the sign-in of one person. After the sign-in, the upload program lists the companies that person may serve, and that one desktop serves all of them; each is allowed in the connector ([Allowed companies](#allowed-companies)).

Companies that need another person's sign-in need a second desktop with its own Wine, documents and status volumes, which the same connector addresses as a second folder site, configured under `kanzleibote.modes.folder.sites` in `/config/application.yaml` ([Connector](connector.md)). The first desktop stays the default site with the `KANZLEIBOTE_WATCHER_*` settings. Two desktops never share a volume. **The tested shape is one desktop; the second desktop is a sketch, not tested end to end:**

- Compose: `compose.second-desktop.yaml` and `second-site.yaml` next to the desktop's compose file, started with `docker compose -f compose.yaml -f compose.second-desktop.yaml up -d`; its remote view is on `127.0.0.1:6081`, its password `DESKTOP_SECOND_VIEW_PASSWORD`.
- Kubernetes: `deploy/kubernetes/two-desktops`, the desktop shape with a second desktop in a pod of its own, the site in the ConfigMap `kanzleibote-sites`, a NetworkPolicy that lets nothing in and only DNS, HTTPS and HTTP for the revocation lists out, and the key `desktop-2-view-password` in the Secret `kanzleibote`. Because the connector mounts the second desktop's documents and status, with ReadWriteOnce storage both pods must run on one node (a pod affinity sees to that).

The second desktop does not share the first desktop's process namespace: both run under the same user id, and in one namespace each could read the other's sign-in. The second site therefore has no `proc` setting: the connector cannot see whether the second program runs and has the second desktop's status only.

## Allowed companies

The connector serves only the companies of the upload program named in `KANZLEIBOTE_COMPANIES_ALLOWED`, as adviser and client number separated by a hyphen, several separated by commas, for example `29098-55003`. Empty, as in both examples, means none. The company's folder in the program must be named after the scheme adviser number - client number ([Sign-in](sign-in.md#setting-up-the-company-folder-first-time-only)). In compose the value comes from `.env`; in Kubernetes it is a plain value in `deployment.yaml`, which a ConfigMap may supply instead. `GET /v1/companies` on the connector shows which companies it found and serves ([Connector](connector.md)).

## Time zone

The program writes the times in its log without an offset, in the desktop's time zone, and the connector reads them in the zone of `KANZLEIBOTE_WATCHER_LOG_TIME_ZONE`. With the folder mode on, `KANZLEIBOTE_WATCHER_LOG_TIME_ZONE` is required, and each further folder site needs its `log-time-zone`; without it the connector does not start. Both examples therefore set one zone three times: `TZ` of the desktop, `TZ` of the connector and `KANZLEIBOTE_WATCHER_LOG_TIME_ZONE`; the second site of the sketch sets `log-time-zone`. In compose, `KANZLEIBOTE_TIME_ZONE` in `.env` sets all three (empty: `Europe/Berlin`); in Kubernetes, change the three values in `deployment.yaml` together.

## Upgrades

- Rebuild the images ([Desktop](desktop.md#upgrades) for Wine, the program and the runtimes) and re-create the containers: `docker compose up -d --build`, or push the new images, change their version under `images` in `kustomization.yaml` and apply again. `strategy: Recreate` stops the old pod first.
- The volumes stay, and with them the installed program, its sign-in and the connector's records.

## Troubleshooting

| What you see | Why | What to do |
|---|---|---|
| The pod stays `Pending` with "didn't match Pod's node affinity/selector" | no amd64 node for the desktop shape | add an amd64 node, or take the mail shape |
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
- One person's sign-in per desktop; a second person's sign-in gets a second desktop with its own volumes ([Several companies](#several-companies)).
- In the mail shape, the SMTP password is the secret to keep: in `.env` or in a Secret, never in the repository.

In one pod, the remote view on `127.0.0.1` is reachable from the connector container over the shared loopback, protected by its password only, without a limit on attempts. Choose a long password, and keep the view's port closed except while signing in; or run the desktop in a pod of its own, with the documents on a volume both pods mount, which needs ReadWriteMany storage, or ReadWriteOnce with both pods on one node. Observed on a signed-in, idle installation of version 5.51: the program itself listens on no port; during the sign-in it opens a port on localhost for the redirect for a short time.

## Not verified

The desktop shape with compose was run with the program: sign-in, unattended uploads, restarts and re-creation of the containers ([Desktop](desktop.md#observed)). Not verified: the Kubernetes examples in a real cluster, the program without capabilities and without new privileges as both examples now start it, the second desktop, the mail shape against a real mail server, and forced updates of the program.
