"""Upload ./site to cPanel / any SSH host. Only changed files are sent.

    npm run deploy                 # build for the deploy address, then upload
    python scripts/deploy.py       # upload the current ./site
    python scripts/deploy.py --dry-run   # list what would change
    python scripts/deploy.py --full      # re-upload everything

Settings come from deploy.json (not in Git) or environment variables:
    DEPLOY_HOST, DEPLOY_PORT, DEPLOY_USER, DEPLOY_PATH (the domain's document root), DEPLOY_KEY (private key file)

How it works: the server keeps a list of the files this script uploaded (.deploy-manifest.json in the
document root, with a checksum per file). Each run compares it with ./site, streams the new and changed
files as one tar archive over SSH, and deletes files that this script uploaded earlier but that are no
longer in the site. Nothing else in the folder (.well-known, cgi-bin, …) is touched.
Needs only ssh locally, and ssh + tar on the server. Standard library only.
"""
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site")
MANIFEST = ".deploy-manifest.json"


def config():
    cfg = {}
    p = os.path.join(ROOT, "deploy.json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            cfg = json.load(f)
    get = lambda k, d=None: os.environ.get("DEPLOY_" + k.upper()) or cfg.get(k) or d
    c = {"host": get("host"), "port": str(get("port", "22")), "user": get("user"), "path": get("path"),
         "key": os.path.expanduser(get("key", "")) if get("key") else None, "site_url": get("site_url")}
    missing = [k for k in ("host", "user", "path") if not c[k]]
    if missing:
        sys.exit(f"Missing deploy settings: {', '.join(missing)} (deploy.json or DEPLOY_* variables)")
    if not c["path"].startswith("/") or c["path"].rstrip("/").count("/") < 2:
        sys.exit(f"DEPLOY_PATH must be an absolute folder like /home/user/example.com, got {c['path']!r}")
    return c


def long_path(p):  # Windows: allow paths over 260 characters
    return "\\\\?\\" + os.path.abspath(p) if os.name == "nt" else p


def local_files():
    files = {}
    for d, _, fs in os.walk(long_path(SITE)):
        for f in fs:
            full = os.path.join(d, f)
            rel = os.path.relpath(full, long_path(SITE)).replace(os.sep, "/")
            if rel == MANIFEST:
                continue
            h = hashlib.md5()
            with open(full, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            files[rel] = [os.path.getsize(full), h.hexdigest()]
    return files


def ssh_cmd(c, remote):
    # Locally a new host is remembered on first use; in CI (host key pinned by the workflow) it must match.
    strict = "yes" if os.environ.get("CI") else "accept-new"
    cmd = ["ssh", "-p", c["port"], "-o", "BatchMode=yes", "-o", f"StrictHostKeyChecking={strict}",
           "-o", "ServerAliveInterval=30"]
    if c["key"]:
        cmd += ["-i", c["key"], "-o", "IdentitiesOnly=yes"]
    return cmd + [f"{c['user']}@{c['host']}", remote]


def q(s):  # quote for the remote POSIX shell
    return "'" + s.replace("'", "'\"'\"'") + "'"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    dry, full = "--dry-run" in sys.argv, "--full" in sys.argv
    c = config()
    if "--build" in sys.argv:  # build for the public address of this host (canonical URLs, sitemap, feeds)
        env = dict(os.environ, **({"SITE_URL": c["site_url"]} if c["site_url"] else {}))
        print(f"Building for {env.get('SITE_URL', 'the default address')} …")
        if subprocess.run("npm run build", shell=True, cwd=ROOT, env=env).returncode != 0:
            sys.exit("Build failed - nothing uploaded.")
    if not os.path.exists(os.path.join(SITE, "index.html")):
        sys.exit("No built site in ./site - run `npm run build` first.")
    dest = c["path"].rstrip("/")
    t0 = time.time()

    local = local_files()
    r = subprocess.run(ssh_cmd(c, f"test -d {q(dest)} && cat {q(dest + '/' + MANIFEST)} 2>/dev/null || "
                                  f"(test -d {q(dest)} || echo NO_SUCH_DIR)"),
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode not in (0, 1) or "NO_SUCH_DIR" in r.stdout:
        sys.exit(f"Can't use {dest} on {c['host']}: {r.stderr.strip() or 'folder does not exist'}")
    try:
        remote = {} if full else json.loads(r.stdout or "{}").get("files", {})
    except json.JSONDecodeError:
        remote = {}
    upload = sorted(k for k, v in local.items() if remote.get(k) != v)
    delete = sorted(k for k in remote if k not in local)
    size = sum(local[k][0] for k in upload)
    print(f"{c['user']}@{c['host']}:{dest}\n  {len(local)} files in site; upload {len(upload)} "
          f"({size / 1e6:.1f} MB), delete {len(delete)}, unchanged {len(local) - len(upload)}")
    if dry:
        for k in upload[:40]:
            print("  +", k)
        for k in delete[:40]:
            print("  -", k)
        return

    # 1) stream new/changed files (plus the new manifest) as a tar archive
    manifest = json.dumps({"deployed": time.strftime("%Y-%m-%d %H:%M:%S"), "files": local}, ensure_ascii=False).encode()
    proc = subprocess.Popen(ssh_cmd(c, f"cd {q(dest)} && umask 022 && tar -xmf - --no-same-owner"),
                            stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    with tarfile.open(fileobj=proc.stdin, mode="w|", format=tarfile.PAX_FORMAT) as tar:
        for i, rel in enumerate(upload, 1):
            full_path = long_path(os.path.join(SITE, rel))
            ti = tarfile.TarInfo(rel)
            ti.size, ti.mode, ti.mtime = os.path.getsize(full_path), 0o644, int(time.time())
            with open(full_path, "rb") as fh:
                tar.addfile(ti, fh)
            if i % 200 == 0:
                print(f"  sent {i}/{len(upload)}")
        ti = tarfile.TarInfo(MANIFEST)
        ti.size, ti.mode, ti.mtime = len(manifest), 0o600, int(time.time())
        tar.addfile(ti, io.BytesIO(manifest))
    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", "replace")
    if proc.wait() != 0:
        sys.exit(f"Upload failed: {err.strip()}")

    # 2) remove files from earlier deploys that are gone now (only ever names from our own manifest)
    if delete:
        safe = [k for k in delete if not k.startswith("/") and ".." not in k.split("/")]
        # then the folders those files were in, deepest first, if they are now empty (rmdir only removes empty ones)
        dirs = sorted({"/".join(k.split("/")[:i]) for k in safe for i in range(1, k.count("/") + 1)},
                      key=lambda d: -d.count("/"))
        script = (f"cd {q(dest)} && tr '\\n' '\\0' | xargs -0 rm -f -- && "
                  + "".join(f"rmdir {q(d)} 2>/dev/null; " for d in dirs) + "true")
        r = subprocess.run(ssh_cmd(c, script), input="\n".join(safe).encode(), capture_output=True)
        if r.returncode != 0:
            print("  warning: cleanup:", r.stderr.decode("utf-8", "replace").strip())
    print(f"Deployed in {time.time() - t0:.0f}s.")


if __name__ == "__main__":
    main()
