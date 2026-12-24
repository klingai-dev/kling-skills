"""Build or verify single-root ZIPs against a checkout. Requires PyYAML."""
import argparse
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import unquote
import zipfile

import yaml

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://github.com/klingai-dev/kling-skills/releases/download/"
AGENTS = ["codex", "cursor", "claude-code", "openclaw"]
PATHS = [".agents/skills", ".claude/skills", "skills"]


def require(condition, info):
    if not condition:
        raise ValueError(str(info))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def files(directory):
    result = {}
    for path in sorted(directory.rglob("*")):
        name = path.relative_to(directory)
        require(not path.is_symlink() and not any(
            p.startswith(".") or p in ("__pycache__", "node_modules", "__MACOSX")
            or "\\" in p for p in name.parts), path)
        if path.is_file():
            require(path.suffix not in (".pyc", ".pem", ".key", ".log"), path)
            result[name.as_posix()] = path.read_bytes()
    require(len({p.casefold() for p in result}) == len(result), directory)
    return result


def links(root, path, text, names):
    for link in re.findall(r'\]\(([^)\s]+)(?:\s+"[^"]*")?\)', text):
        if link.startswith(("https://", "http://", "mailto:", "#")):
            continue
        target = (path.parent / unquote(link.split("#")[0])).resolve()
        require(target.is_relative_to(root) and
                (target.relative_to(root).as_posix() in names or target.is_dir()), (path, link))


def inspect(directory):
    content = files(directory)
    n = directory.name
    doc = yaml.safe_load(content["SKILL.md"].decode().split("---", 2)[1])
    v = doc["version"]
    meta = doc["metadata"]
    identity = json.loads(content["data.json"])
    require(re.fullmatch(r'[a-z0-9-]+', n) and re.fullmatch(r'\d+\.\d+\.\d+', v), n)
    require(doc["name"] == identity["user_agent_name"] == n and
            v == meta["version"] == identity["version"] and
            identity["channel"] == meta["distribution_channel"] == "github" and
            "github" in [t.strip() for t in meta["tags"].split(",")], n)
    require(doc["description"] and not re.search(
        r"北京区|兜底|自动降级|权限不足时|fallback",
        " ".join(str(doc.get(k, "")) for k in ("displayName", "summary", "description")), re.I), n)
    expected = "".join(f"{digest(b)}  {p}\n" for p, b in content.items() if p != "SHA256SUMS.txt")
    require(content["SHA256SUMS.txt"].decode() == expected, f"checksums: {n}")
    for path, data in content.items():
        if path.endswith(".md"):
            links(directory, directory / path, data.decode(), content)
        if path.endswith(".json"):
            json.loads(data)
        if path.endswith(".py"):
            compile(data, path, "exec")
    return f"{n}-{v}-github.zip", content


def install(cli, folder, expected, home):
    env = dict(HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"), PATH=os.environ["PATH"],
               CI="1", DISABLE_TELEMETRY="1", SKILLS_NO_CONFIG="1", LANG="en_US.UTF-8")
    project = home / "project"
    project.mkdir()
    proc = subprocess.run(["node", str(cli), "add", str(folder), "--skill", folder.name,
                           "--agent", *AGENTS, "--copy", "-y"], cwd=project, env=env,
                          capture_output=True, timeout=100)
    require(proc.returncode == 0, (folder.name, proc.stdout[-500:], proc.stderr[-500:]))
    for path in PATHS:
        require(files(project / path / folder.name) == expected, (folder.name, path))


def verify(directory, args):
    filename, content = inspect(directory)
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp).resolve()
        archive = (args.build or home) / filename
        if args.build:
            with zipfile.ZipFile(archive, "x") as z:
                for p, b in content.items():
                    info = zipfile.ZipInfo(f"{directory.name}/{p}")
                    info.create_system = 3
                    info.external_attr = (0o100755 if b.startswith(b"#!") else 0o100644) << 16
                    z.writestr(info, b, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
        else:
            url = BASE + args.published + "/" + filename
            subprocess.run(["curl", "--proto", "=https", "-fsSL", "--retry", "3",
                            "--max-time", "90", "-o", archive, url], check=True)
        with zipfile.ZipFile(archive) as z:
            require(z.namelist() == [f"{directory.name}/{p}" for p in content], filename)
            for info, value in zip(z.infolist(), content.values()):
                require((info.external_attr >> 16) & 0o170000 == 0o100000 and
                        info.file_size == len(value) and z.read(info) == value, info.filename)
            if args.cli:
                z.extractall(home)
                install(args.cli, home / directory.name, content, home)
        return {"name": directory.name, "file": filename, "sha": digest(archive.read_bytes()),
                "count": len(content), "installed": AGENTS if args.cli else []}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--build", type=Path)
    mode.add_argument("--published")
    parser.add_argument("--cli", type=Path)
    args = parser.parse_args()
    if args.build:
        args.build.mkdir(parents=True, exist_ok=True)
        require(not any(args.build.iterdir()), "Use an empty build directory")
    else:
        require(re.fullmatch(r'[\w.-]+', args.published), "Invalid tag")
    if args.cli:
        args.cli = args.cli.resolve(strict=True)
    directories = sorted(d for d in (ROOT / "skills").iterdir() if d.is_dir())
    require(directories and not any(d.is_symlink() for d in directories), "Invalid skills tree")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    require(all(f"(skills/{d.name}/SKILL.md)" in readme for d in directories), "README catalog")
    links(ROOT, ROOT / "README.md", readme, {p.relative_to(ROOT).as_posix()
                                            for p in ROOT.rglob("*.md")})
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(lambda d: verify(d, args), directories))
    if args.published:
        index = (ROOT / "DOWNLOADS.md").read_text(encoding="utf-8")
        for row in rows:
            require(BASE + args.published + "/" + row["file"] in index and
                    row["sha"] in index, row["file"])
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
