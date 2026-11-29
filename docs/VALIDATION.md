Validation Record
=================

Scope
-----

This record separates observations from the deployed service and tests executed with disposable containers. Validation occurred on 2026-11-28 BRT, corresponding to 2026-11-29 UTC on the server.

Observed deployment
-------------------

| Item | Result |
| --- | --- |
| Host | Private Ubuntu Server VM |
| Operating system | Ubuntu 26.04.1 LTS |
| Kernel | `7.0.0-43-generic` |
| Docker | `29.1.3` |
| Docker Compose | `2.40.3` |
| Project path | `~/noticias-lab` |
| Container | `noticias-lab-noticias-1` |
| Image | `pablo-noticias:1.0` |
| Image size | 43.1 MB reported by Compose |
| Runtime | Python 3.13.18 observed in HTTP headers |
| Network | `noticias-lab_default`, Docker bridge |
| Published port | `localhost:8081 -> 8080/tcp` |
| Volumes | None |
| Restart policy | `unless-stopped` |
| Root filesystem | Read-only |
| Container user | `10001:10001` |
| Capabilities | All dropped |
| Security option | `no-new-privileges:true` |
| PID limit | 128 |
| Memory limit | 4 GiB in deployed Compose configuration |
| Logging | Docker `json-file` |

Observed health and behavior
----------------------------

Commands were run on Ubuntu Server.

```bash
curl --fail --silent http://localhost:8081/health
```

Observed result:

```text
ok
```

The health endpoint and main page returned HTTP 200. A request to `/missing` returned HTTP 404. The main page rendered 36 headlines during the observation. Response headers included the configured Content Security Policy, `X-Content-Type-Options`, and `Referrer-Policy`.

Python syntax was checked without creating bytecode:

```bash
python3 -c 'import ast, pathlib; ast.parse(pathlib.Path("app.py").read_text(encoding="utf-8")); print("PASS app.py")'
```

Observed result:

```text
PASS app.py
```

The container process list showed `docker-init` and `python -u -B app.py`, both running as UID 10001. A point-in-time resource sample reported approximately 38.3 MiB in use and three processes. These values are observations, not performance benchmarks.

The deployed container was not restarted or modified during validation.

Disposable isolation and recovery tests
---------------------------------------

A temporary container used the same image with a separate loopback port:

```bash
docker run -d \
  --name noticias-lab-validation \
  --init \
  --read-only \
  --cap-drop ALL \
  --security-opt no-new-privileges:true \
  --pids-limit 128 \
  --memory 256m \
  --restart unless-stopped \
  -p <loopback-address>:<test-port>:8080 \
  pablo-noticias:1.0
```

The following results were observed:

- `/health` returned `ok` before and after `docker restart`.
- The container start timestamp changed after restart.
- The container had zero mounts.
- `touch /app/should-not-exist` failed with `Read-only file system`.
- A second disposable container could not publish the selected loopback test port while the first owned it.
- The validation container was removed, and a final name lookup confirmed cleanup.

The restart exercise did not prove data persistence. The application has no persistent dataset; the RSS cache is rebuilt in memory.

Controlled diagnostic exercise
------------------------------

Scenario: host port collision.

Observed error, sanitized:

```text
Bind for <loopback-address>:<test-port> failed: port is already allocated
```

Diagnostic commands:

```bash
ss -ltn | grep ':18081'
docker ps --format 'table {{.Names}}\t{{.Ports}}'
docker compose config
```

Conclusion: the expected failure was caused by two containers requesting the same loopback address and host port. No production incident was claimed.

Windows and VirtualBox path
---------------------------

VirtualBox configuration was inspected from Windows. The private Ubuntu VM used NAT networking and a loopback-only SSH forwarding rule:

```text
Windows localhost:<host-ssh-port> -> Ubuntu SSH service
```

No VirtualBox forwarding rule exposed the application port. A temporary SSH tunnel used an unprivileged local test port and targeted Ubuntu `localhost:8081`. The Windows request to `/health` returned `ok`, and the tunnel process was then stopped.

For normal use, the operator can choose an available local port, for example:

```powershell
ssh -N -L localhost:8081:localhost:8081 -p <host-ssh-port> <admin-user>@localhost
```

Security and publishing review
------------------------------

The source tree contained only `app.py`, `Dockerfile`, and `compose.yaml` before documentation was added. No Git repository, remote, history, project `.env`, private key, token, database dump, raw cache, or application data file was present.

Container environment variable names were inspected without publishing values. They were base-image runtime metadata: `GPG_KEY`, `LANG`, `PATH`, `PYTHON_SHA256`, and `PYTHON_VERSION`. No application secret variable was present.

Raw Docker log files are not included. Only short, sanitized observations are summarized in this document.

Limitations not tested
----------------------

- Docker daemon restart and host reboot recovery were not performed.
- External penetration testing was not performed.
- Feed failure and recovery were not forced because that would require changing runtime dependencies or network behavior.
- Public Internet exposure, reverse proxying, TLS, and authentication are outside this local lab scope.
- Long-duration resource, load, and log-rotation behavior were not tested.
