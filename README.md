Ubuntu Server News Portal Lab
=============================

This project demonstrates how I deploy, operate, secure, and troubleshoot a containerized service on Ubuntu Server. The application is a small Python 3.13 news portal that collects public RSS headlines, keeps a five-minute in-memory cache, renders server-side HTML, and exposes a health endpoint.

The portfolio focus is the Linux and Docker operation around the service: controlled exposure, repeatable deployment, runtime verification, logging, resource inspection, failure diagnosis, and clear operational limits.

Service overview
----------------

| Component | Observed configuration |
| --- | --- |
| Host | Ubuntu 26.04.1 LTS, Linux 7.0.0-43-generic |
| Container engine | Docker 29.1.3 |
| Orchestration | Docker Compose 2.40.3 |
| Application runtime | Python 3.13 |
| Image | `pablo-noticias:1.0`, Linux AMD64 |
| Container port | `8080/tcp` |
| Ubuntu bind | `localhost:8081` |
| Restart policy | `unless-stopped` |
| Application user | `10001:10001` |
| Storage | No volumes or bind mounts |
| Cache | Process memory, refreshed every 300 seconds |
| Logs | Docker `json-file`, queried through `docker compose logs` |

Architecture
------------

```text
Windows browser
    |
    | SSH tunnel through localhost:<host-ssh-port>
    v
Ubuntu Server sshd on port 22
    |
    | tunnel target localhost:8081
    v
Docker published port localhost:8081
    |
    | bridge network noticias-lab_default
    v
Container port 8080
    |
    v
Python HTTP service and in-memory RSS cache
    |
    +--> Agencia Brasil RSS
    +--> BBC News RSS
```

VirtualBox NAT publishes only the administrative SSH path:

```text
Windows localhost:<host-ssh-port> -> Ubuntu SSH service
```

The web port is not forwarded by VirtualBox and is not bound to the Ubuntu network interfaces. A local SSH tunnel provides controlled access from Windows when needed.

Request path and application state
----------------------------------

The browser request enters an SSH tunnel, reaches the loopback-only port on Ubuntu, crosses the Compose bridge network, and arrives at the Python process on container port 8080.

`app.py` starts a background collector thread. Every five minutes it requests the configured RSS feeds, limits each response to 1 MB, rejects XML document type and entity declarations, validates article URLs, deduplicates links, and replaces the process-local cache after a successful collection.

The application has no separate frontend build. It generates HTML on the server. It also has no local editorial database: headlines remain in memory and source articles remain on their publishers' sites. A container restart clears the cache, after which the collector fetches the feeds again.

Deployment
----------

Run these commands on Ubuntu Server from the project directory.

```bash
cd ~/noticias-lab
docker compose config --quiet
docker compose build
docker compose up -d
```

Expected state:

```text
noticias-lab-noticias-1   pablo-noticias:1.0   Up   localhost:8081->8080/tcp
```

The Dockerfile copies only `app.py`, switches to the unprivileged identity `10001:10001`, exposes port 8080, and runs Python without bytecode writes. Compose adds an init process, a read-only root filesystem, a PID limit, a memory limit, dropped Linux capabilities, and `no-new-privileges`.

Access from Windows
-------------------

Open the tunnel from a Windows terminal:

```powershell
ssh -N -L localhost:8081:localhost:8081 -p <host-ssh-port> <admin-user>@localhost
```

Keep that terminal open and browse to:

```text
http://localhost:8081/
```

The port roles are different:

| Location | Port | Purpose |
| --- | ---: | --- |
| Windows | `<host-ssh-port>` | Private VirtualBox forwarding entry for SSH |
| Ubuntu Server | 22 | SSH administration service |
| Windows | 8081 | Local end of the optional SSH web tunnel |
| Ubuntu Server | 8081 | Loopback-only Docker published port |
| Container | 8080 | Python HTTP listener |

Routine operation
-----------------

Run on Ubuntu Server:

```bash
cd ~/noticias-lab
docker compose ps
curl --fail http://localhost:8081/health
docker compose logs --tail 50 noticias
docker stats --no-stream noticias-lab-noticias-1
```

Expected health response:

```text
ok
```

Inspect the effective restart and isolation settings:

```bash
docker inspect noticias-lab-noticias-1 \
  --format 'restart={{.HostConfig.RestartPolicy.Name}} readonly={{.HostConfig.ReadonlyRootfs}} user={{.Config.User}} mounts={{len .Mounts}}'
```

Expected result:

```text
restart=unless-stopped readonly=true user=10001:10001 mounts=0
```

Persistence and recovery
------------------------

No Docker volume or bind mount is attached to the service. This is intentional for the current stateless design:

- The application image and Compose definition are the deployment source.
- RSS headlines are cached only in process memory.
- A restart clears the cache and triggers a new collection cycle.
- Docker logs are host-managed runtime data, not application persistence.

A disposable container was restarted during validation. Its start timestamp changed and `/health` returned `ok` after restart. This proves service recovery, not data persistence. There is no persistent application dataset to recover in the current design.

Troubleshooting example
-----------------------

Controlled simulation: the service cannot start because its host port is already allocated.

Symptom:

```text
Bind for <loopback-address>:<test-port> failed: port is already allocated
```

Check the listener on Ubuntu Server:

```bash
ss -ltn | grep ':18081'
docker ps --format 'table {{.Names}}\t{{.Ports}}'
```

Confirm the Compose mapping:

```bash
docker compose config
```

Conclusion: two containers attempted to publish the same host address and port. Stop or reconfigure only the unintended container, then repeat the health check. The validation used disposable containers and removed them after the test; the deployed service was not restarted.

Security controls
-----------------

- The application is bound to Ubuntu loopback, not `0.0.0.0`.
- VirtualBox exposes SSH only on Windows loopback.
- Web access from Windows uses an explicit SSH tunnel.
- The container runs as UID and GID 10001 rather than root.
- The root filesystem is read-only.
- All Linux capabilities are dropped.
- `no-new-privileges` prevents privilege escalation through executable metadata.
- The service uses PID and memory limits.
- Response headers include a restrictive Content Security Policy, `X-Content-Type-Options: nosniff`, and `Referrer-Policy: no-referrer`.
- The RSS parser rejects DTD and entity declarations and limits download size.
- No project `.env`, token, SSH key, credential, database dump, cache, or production log is included in the repository.

Docker group membership provides root-equivalent control of the host and should be restricted to trusted administrators. It was enabled temporarily for this validation and is scheduled for removal after the work is complete.

Validation evidence
-------------------

The detailed record is in `docs/VALIDATION.md`. The following checks passed on 2026-11-28 BRT:

| Check | Evidence |
| --- | --- |
| Compose syntax | `docker compose config --quiet` returned success |
| Python syntax | `ast.parse` completed without an exception |
| Health endpoint | `/health` returned HTTP 200 and `ok` |
| Main page | `/` returned HTTP 200 and rendered current headlines |
| Missing route | `/missing` returned HTTP 404 |
| Non-root process | Python ran as UID 10001 inside the container |
| Read-only filesystem | A disposable write to `/app` failed as expected |
| Restart recovery | Disposable container returned `ok` after restart |
| Port collision | Second disposable bind failed as expected |
| Cleanup | Disposable containers were removed |
| Windows access | A temporary SSH tunnel returned `ok` from `/health` |

Run the non-destructive local validation:

```bash
./scripts/validate.sh
```

Known limitations
-----------------

- The service has an application health endpoint but no Docker-level `HEALTHCHECK` instruction.
- Cache contents are intentionally volatile.
- Feed availability and article accuracy remain external dependencies.
- The Python standard-library HTTP server is appropriate for this isolated lab, not a public Internet production edge.
- TLS terminates nowhere because access is local and tunneled; a public deployment would require a reverse proxy and certificate management.
- Docker uses its default `json-file` driver without project-specific rotation options.
- The application has no authentication because the service is not directly exposed beyond the local administrative path.

Interview walkthrough
---------------------

I can explain this project in three operational steps:

1. Deploy: validate Compose, build the image, start the service, and confirm the exact port mapping.
2. Operate: check container state, health, logs, resource use, restart policy, and isolation controls.
3. Diagnose: trace the request across Windows, VirtualBox, SSH, Ubuntu loopback, Docker networking, and the application; then isolate failures such as a port collision without disturbing the deployed service.
