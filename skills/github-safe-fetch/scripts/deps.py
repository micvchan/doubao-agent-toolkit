# -*- coding: utf-8 -*-
"""Dependency-manifest analysis for `diff`.

The static rules answer "does the added code run something dangerous". They cannot
answer the other half of the same question: "did this change swap a library for a
look-alike". A typosquat edit is one line in `package.json`, contains no dangerous
token, and reads as `PASS` today.

This module does not decide verdicts. It lists what moved: which manifests changed,
which dependencies appeared or were replaced, whether a name looks confusingly close
to one it replaced, and whether any of them resolves somewhere other than the
package's own registry. `gh_safe.py` decides whether that list is enough to raise
the verdict; by default it is not, because a rename like `requests` -> `httpx` is a
legitimate refactor and this parser cannot tell intent from spelling.
"""

import difflib
import re

# 只有这些文件名会被当作依赖清单。锁文件单独标记：它们的价值在于 `resolved` URL，
# 谁从哪儿拉的包，是 typosquat 最直接的证据。
MANIFESTS = {
    "package.json": "npm",
    "package-lock.json": "npm-lock",
    "npm-shrinkwrap.json": "npm-lock",
    "yarn.lock": "npm-lock",
    "pnpm-lock.yaml": "npm-lock",
    "requirements.txt": "pip",
    "requirements-dev.txt": "pip",
    "constraints.txt": "pip",
    "Pipfile": "pipfile",
    "Pipfile.lock": "pip-lock",
    "pyproject.toml": "pyproject",
    "poetry.lock": "pip-lock",
    "setup.cfg": "pip",
    "go.mod": "gomod",
    "go.sum": "go-sum",
    "Cargo.toml": "cargo",
    "Cargo.lock": "cargo-lock",
    "Gemfile": "gem",
    "Gemfile.lock": "gem-lock",
    "composer.json": "composer",
    "composer.lock": "composer-lock",
    "pom.xml": "maven",
    "build.gradle": "gradle",
    "build.gradle.kts": "gradle",
    "vcpkg.json": "vcpkg",
    "packages.config": "nuget",
}

# 官方源。出现在别的主机上就算「换了地方拉包」，直接标出来。
OFFICIAL_HOSTS = {
    "registry.npmjs.org", "registry.yarnpkg.com",
    "pypi.org", "files.pythonhosted.org",
    "proxy.golang.org", "sum.golang.org",
    "crates.io", "static.crates.io", "index.crates.io",
    "rubygems.org",
    "repo1.maven.org", "repo.maven.apache.org",
    "packagist.org", "repo.packagist.org",
    "github.com", "codeload.github.com", "raw.githubusercontent.com",
    "api.nuget.org",
}

# package.json 里这些键的值看起来像版本号但不是依赖
NPM_NON_DEP_KEYS = {
    "name", "version", "description", "main", "module", "types", "typings", "license",
    "author", "homepage", "repository", "bugs", "private", "type", "sideEffects",
    "exports", "engines", "packageManager", "browser", "bin", "man", "files",
    "publishConfig", "workspaces", "scripts", "contributes", "activationEvents",
}

URL_RE = re.compile(r"https?://([^/\s\"'\)]+)", re.I)
VERSION_RE = re.compile(r"^[\^~>=<*]?\s*\d")
EXACT_RE = re.compile(r"^v?\d+(?:\.\d+){0,3}(?:[-+][0-9A-Za-z.-]+)?$")
LOOSE_MARK = re.compile(r"[\^~*]|>=|>\s*\d|x\b")


def _lines(patch, limit=4000):
    """解析 unified diff，返回 (added, removed)：[(行号, 文本)]。

    added 用新文件行号，removed 用旧文件行号，方便直接打开文件对位。
    """
    added, removed = [], []
    old_no = new_no = 0
    for line in (patch or "").splitlines():
        if line.startswith("@@"):
            m = re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", line)
            if m:
                old_no, new_no = int(m.group(1)), int(m.group(2))
            continue
        if line.startswith("+++") or line.startswith("---"):
            continue
        if line.startswith("+"):
            added.append((new_no, line[1:]))
            new_no += 1
        elif line.startswith("-"):
            removed.append((old_no, line[1:]))
            old_no += 1
        else:
            new_no += 1
            old_no += 1
        if len(added) + len(removed) >= limit:
            break
    return added, removed


def _kind(path):
    name = path.rsplit("/", 1)[-1]
    if name in MANIFESTS:
        return MANIFESTS[name]
    low = name.lower()
    if low.endswith(".csproj") or low.endswith(".fsproj") or low.endswith(".vbproj"):
        return "nuget"
    return None


def _entry(name, version, kind, path, line, **extra):
    item = {"name": name, "version": version, "kind": kind, "file": path, "line": line}
    item.update(extra)
    return item


def _parse_npm(text):
    m = re.match(r'\s*"([^"]+)"\s*:\s*"([^"]*)"', text)
    if not m:
        return None
    name, ver = m.group(1), m.group(2)
    if name in NPM_NON_DEP_KEYS or not VERSION_RE.match(ver):
        return None
    return name, ver


def _parse_pip(text):
    if text.lstrip().startswith("#") or text.lstrip().startswith("-"):
        return None
    m = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(\[[^\]]*\])?\s*([=<>!~]=?)\s*([^;#\s]+)", text)
    if m:
        return m.group(1), m.group(3) + m.group(4)
    m = re.match(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*$", text)
    if m:
        return m.group(1), ""
    return None


def _parse_pyproject(text):
    m = re.match(r'\s*"([A-Za-z0-9][A-Za-z0-9._-]*)\s*([=<>!~]{1,2})\s*([0-9][^"]*)"', text)
    if m:
        return m.group(1), m.group(2) + m.group(3)
    m = re.match(r'\s*"([A-Za-z0-9][A-Za-z0-9._-]*)"', text)
    if m:
        return m.group(1), ""
    return None


def _parse_pipfile(text):
    m = re.match(r'\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*=\s*"([^"]+)"', text)
    if m and m.group(1) not in ("python_version", "python_full_version", "name", "version"):
        return m.group(1), m.group(2)
    return None


def _parse_gomod(text):
    m = re.match(r"\s*(?:require\s+)?([a-z0-9.-]+\.[a-z]{2,}/[^\s]+)\s+v([0-9][^\s]*)", text)
    if m:
        return m.group(1), "v" + m.group(2)
    return None


def _parse_cargo(text):
    m = re.match(r'\s*([A-Za-z0-9_-]+)\s*=\s*"([^"]+)"', text)
    if m and VERSION_RE.match(m.group(2)):
        return m.group(1), m.group(2)
    m = re.match(r'\s*([A-Za-z0-9_-]+)\s*=\s*\{[^}]*version\s*=\s*"([^"]+)"', text)
    if m:
        return m.group(1), m.group(2)
    return None


def _parse_gem(text):
    m = re.match(r"\s*gem\s+['\"]([^'\"]+)['\"](?:\s*,\s*['\"]([^'\"]+)['\"])?", text)
    if m:
        return m.group(1), (m.group(2) or "")
    return None


def _parse_maven(text):
    m = re.search(r"<artifactId>([^<]+)</artifactId>", text)
    if m and "<plugin" not in text:
        return m.group(1), ""
    return None


def _parse_nuget(text):
    m = re.search(r'PackageReference\s+Include="([^"]+)"(?:\s+Version="([^"]+)")?', text)
    if m:
        return m.group(1), (m.group(2) or "")
    m = re.search(r'<package\s+id="([^"]+)"\s+version="([^"]*)"', text)
    if m:
        return m.group(1), m.group(2)
    return None


def _parse_gradle(text):
    m = re.match(r"\s*(?:implementation|api|compile|runtimeOnly|testImplementation)\s*\(?\s*['\"]([^:'\"]+):([^:'\"]+)(?::([^'\"]+))?['\"]", text)
    if m:
        return m.group(1) + ":" + m.group(2), (m.group(3) or "")
    return None


def _parse_vcpkg(text):
    m = re.match(r'\s*\{\s*"name"\s*:\s*"([^"]+)"', text)
    if m:
        return m.group(1), ""
    return None


PARSERS = {
    "npm": _parse_npm,
    "composer": _parse_npm,
    "pip": _parse_pip,
    "pyproject": _parse_pyproject,
    "pipfile": _parse_pipfile,
    "gomod": _parse_gomod,
    "cargo": _parse_cargo,
    "gem": _parse_gem,
    "maven": _parse_maven,
    "nuget": _parse_nuget,
    "gradle": _parse_gradle,
    "vcpkg": _parse_vcpkg,
}

LOCK_KINDS = {"npm-lock", "pip-lock", "go-sum", "cargo-lock", "gem-lock", "composer-lock"}


def _hosts_in(text):
    return [h.lower() for h in URL_RE.findall(text)]


def _lookalike(a, b):
    """两个包名「像到会被看错」：长度接近、编辑距离小、不是同一个包。"""
    if a == b or len(a) < 5 or len(b) < 5:
        return False
    ratio = difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio()
    return ratio >= 0.86


def _is_exact(version):
    """`1.2.3` 与 pip 的 `==1.2.3` 都算钉死；`^1.2` `>=1` `*` 不算。"""
    return bool(EXACT_RE.match((version or "").strip().lstrip("=")))


def analyze(path_patches, limit=4000):
    """path_patches: [(path, patch)]。返回一份依赖变更清单，不做判定。"""
    manifests, lockfiles = [], []
    added, removed, registries = [], [], []
    seen_lines = 0

    for path, patch in path_patches:
        kind = _kind(path)
        if not kind or not patch:
            continue
        if kind in LOCK_KINDS:
            lockfiles.append(path)
        else:
            manifests.append(path)
        add_lines, del_lines = _lines(patch, limit)
        seen_lines += len(add_lines) + len(del_lines)

        parser = PARSERS.get(kind)
        if parser:
            for line_no, text in add_lines:
                got = parser(text)
                if got:
                    added.append(_entry(got[0], got[1], kind, path, line_no))
            for line_no, text in del_lines:
                got = parser(text)
                if got:
                    removed.append(_entry(got[0], got[1], kind, path, line_no))

        # 任何清单和锁文件里出现的下载地址都要看一眼：包从哪儿来比包叫什么更硬
        for line_no, text in add_lines:
            for host in _hosts_in(text):
                if host in OFFICIAL_HOSTS:
                    continue
                registries.append({"file": path, "line": line_no, "host": host,
                                   "text": text.strip()[:160]})

    added_names = {e["name"] for e in added}
    removed_names = {e["name"] for e in removed}
    before = {e["name"]: e for e in removed}

    new_deps = [e for e in added if e["name"] not in removed_names]
    dropped = [e for e in removed if e["name"] not in added_names]

    changed, loosened = [], []
    for e in added:
        old = before.get(e["name"])
        if not old:
            continue
        if (old["version"] or "") != (e["version"] or ""):
            changed.append({**e, "from": old["version"], "to": e["version"]})
            if _is_exact(old["version"]) and LOOSE_MARK.search(e["version"] or ""):
                loosened.append({**e, "from": old["version"], "to": e["version"]})

    suspicious = []
    for e in new_deps:
        for d in dropped:
            if _lookalike(e["name"], d["name"]):
                suspicious.append({
                    "kind": "lookalike",
                    "from": d["name"], "to": e["name"],
                    "file": e["file"], "line": e["line"],
                    "old_line": d["line"],
                    "note": "新增的依赖与本次删掉的依赖只差几个字符；确认这是改名而不是看错",
                })
                break

    return {
        "manifests": sorted(set(manifests)),
        "lockfiles": sorted(set(lockfiles)),
        "added": new_deps[:40],
        "removed": dropped[:40],
        "changed": changed[:40],
        "pin_loosened": loosened[:20],
        "suspicious": suspicious[:20],
        "registries": registries[:20],
        "counts": {
            "added": len(new_deps),
            "removed": len(dropped),
            "changed": len(changed),
            "pin_loosened": len(loosened),
            "suspicious": len(suspicious),
            "registries": len(registries),
        },
        "lines_examined": seen_lines,
    }


def summarize(result):
    """给 notes 用的人话，一行一条。空清单返回空列表。"""
    lines = []
    if not result["manifests"] and not result["lockfiles"]:
        return lines
    touched = result["manifests"] + result["lockfiles"]
    lines.append("依赖清单有改动：" + "、".join(touched[:6])
                 + ("…" if len(touched) > 6 else "") + "。")
    c = result["counts"]
    if c["added"] or c["changed"]:
        lines.append(f"新增 {c['added']} 个依赖、{c['changed']} 个改版本；"
                     "这类改动命中不了静态规则，但确实在换掉别人写的代码")
    for s in result["suspicious"][:3]:
        lines.append(f"⚠ {s['file']} 第 {s['line']} 行把 {s['from']} 换成了 {s['to']}，"
                     "名字只差几个字符；先确认是不是看错行")
    for r in result["registries"][:3]:
        lines.append(f"⚠ {r['file']} 第 {r['line']} 行从非官方主机 {r['host']} 取包")
    return lines
