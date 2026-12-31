#!/usr/bin/env python3
"""每天自动检查各 App 官方仓库的最新 Release，更新 source.json 里的版本/下载链接/大小。
版本和 bundleId 从 IPA 的 Info.plist 读取，不靠猜标签。
"""
import io
import json
import os
import plistlib
import re
import sys
import urllib.request
import zipfile

# bundleId -> (GitHub 仓库, IPA 文件名匹配正则, 是否包含 prerelease)
APPS = {
    "com.yoroin.globalrefresh": ("Yoroin/GlobalRefresh-PiP", r"standard\.ipa$", False),
    "com.zeroxjf.ios-cyanide1": ("kolbicz/Cyanide-terminus", r"\.ipa$", True),
    "com.huami.facet": ("huami1314/Facet", r"\.ipa$", False),
    "com.kdt.livecontainer": ("LiveContainer/LiveContainer", r"^LiveContainer\.ipa$", False),
    "com.sociart.fpsync": ("soci-art/3uFPSync-iOS", r"\.ipa$", False),
    "com.huami.wclab": ("huami1314/WCLab", r"\.ipa$", False),
    "com.linkpass888.airbeep": ("LinkPass888/AirBeep", r"\.ipa$", False),
    "cz.kolbi.wqfiles": ("kolbicz/WQFiles", r"\.ipa$", False),
    "app.local.iPadn": ("mengangs/ipadn", r"\.ipa$", False),
    "com.romashkatea.Fluidity": ("RomashkaTea/Fluidity", r"\.ipa$", False),
    "com.sociart.penumbra": ("TararaDotJoshua/penumbra", r"\.ipa$", False),
    # Filza 不是 GitHub 发布，跳过自动更新
}

TOKEN = os.environ.get("GITHUB_TOKEN", "")


def get_json(url):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                                "User-Agent": "my-apps-source-updater"})
    if TOKEN:
        req.add_header("Authorization", f"Bearer {TOKEN}")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def latest_release(repo, include_pre):
    if include_pre:
        rels = get_json(f"https://api.github.com/repos/{repo}/releases?per_page=5")
        return rels[0] if rels else None
    return get_json(f"https://api.github.com/repos/{repo}/releases/latest")


def ipa_info(url):
    """下载 IPA，只读 Info.plist 拿 bundleId 和版本号。"""
    req = urllib.request.Request(url, headers={"User-Agent": "my-apps-source-updater"})
    with urllib.request.urlopen(req, timeout=300) as r:
        data = r.read()
    z = zipfile.ZipFile(io.BytesIO(data))
    for name in z.namelist():
        if re.match(r"Payload/[^/]+\.app/Info\.plist$", name):
            pl = plistlib.loads(z.read(name))
            return pl.get("CFBundleIdentifier"), pl.get("CFBundleShortVersionString")
    return None, None


def main():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "source.json")
    with open(path, encoding="utf-8") as f:
        source = json.load(f)

    changed = []
    for app in source["apps"]:
        bid = app["bundleIdentifier"]
        if bid not in APPS:
            print(f"跳过 {app['name']}（非 GitHub 发布）")
            continue
        repo, pattern, include_pre = APPS[bid]
        try:
            rel = latest_release(repo, include_pre)
            assets = [a for a in rel["assets"] if re.search(pattern, a["name"], re.I)]
            if not assets:
                print(f"{app['name']}: 最新 release 没有匹配的 IPA，跳过")
                continue
            asset = assets[0]
            if asset["browser_download_url"] == app["downloadURL"]:
                print(f"{app['name']}: 已是最新 {app['version']}")
                continue
            real_bid, version = ipa_info(asset["browser_download_url"])
            if real_bid != bid:
                print(f"{app['name']}: bundleId 不符（{real_bid} != {bid}），跳过")
                continue
            if not version:
                print(f"{app['name']}: 读不到版本号，跳过")
                continue
            date = rel["published_at"][:10] + "T00:00:00Z"
            desc = (rel.get("body") or "").strip()[:500] or app.get("versionDescription", "")
            app["version"] = version
            app["versionDate"] = date
            app["versionDescription"] = desc
            app["downloadURL"] = asset["browser_download_url"]
            app["size"] = asset["size"]
            app["versions"] = [{
                "version": version,
                "date": date,
                "localizedDescription": desc,
                "downloadURL": asset["browser_download_url"],
                "size": asset["size"],
            }]
            changed.append(f"{app['name']} -> {version}")
            print(f"{app['name']}: 更新到 {version}")
        except Exception as e:
            print(f"{app['name']}: 出错跳过 - {e}", file=sys.stderr)

    if changed:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(source, f, ensure_ascii=False, indent=2)
        print("已更新:", ", ".join(changed))
    else:
        print("没有变化")


if __name__ == "__main__":
    main()
