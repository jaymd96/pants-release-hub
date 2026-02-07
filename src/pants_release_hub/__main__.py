"""CLI entry point for pants-release-hub.

Usage:
    python -m pants_release_hub health --base-url URL
    python -m pants_release_hub publish --base-url URL --product-group G --product-name N ...
    python -m pants_release_hub detect-version VERSION [--json]
    python -m pants_release_hub list --base-url URL --product-id ID
    python -m pants_release_hub promote --base-url URL --release-id ID --channel CHANNEL
    python -m pants_release_hub deprecate --base-url URL --release-id ID [--reason REASON]
"""

import argparse
import json
import sys
from typing import List, Optional

from pants_release_hub._client import ApolloHubClient
from pants_release_hub._models import PublishRequest, build_artifact_url
from pants_release_hub._retry import NO_RETRY, RetryPolicy
from pants_release_hub._version import detect_version, detect_release_type


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="pants-release-hub", description="Release hub CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    # health
    p_health = sub.add_parser("health", help="Check hub health")
    p_health.add_argument("--base-url", required=True)
    p_health.add_argument("--auth-token", default=None)

    # publish
    p_pub = sub.add_parser("publish", help="Publish a release")
    p_pub.add_argument("--base-url", required=True)
    p_pub.add_argument("--auth-token", default=None)
    p_pub.add_argument("--product-group", required=True)
    p_pub.add_argument("--product-name", required=True)
    p_pub.add_argument("--product-version", required=True)
    p_pub.add_argument("--product-type", default="helm.v1")
    p_pub.add_argument("--artifact-url", required=True)
    p_pub.add_argument("--manifest-yaml", required=True)
    p_pub.add_argument("--channel", default=None)
    p_pub.add_argument("--dry-run", action="store_true")
    p_pub.add_argument("--no-retry", action="store_true")

    # detect-version
    p_ver = sub.add_parser("detect-version", help="Parse and detect version format")
    p_ver.add_argument("version")
    p_ver.add_argument("--json", action="store_true", dest="as_json")

    # list
    p_list = sub.add_parser("list", help="List releases for a product")
    p_list.add_argument("--base-url", required=True)
    p_list.add_argument("--auth-token", default=None)
    p_list.add_argument("--product-id", required=True)
    p_list.add_argument("--channel", default=None)
    p_list.add_argument("--page", type=int, default=1)

    # promote
    p_promo = sub.add_parser("promote", help="Promote a release to a channel")
    p_promo.add_argument("--base-url", required=True)
    p_promo.add_argument("--auth-token", default=None)
    p_promo.add_argument("--release-id", required=True)
    p_promo.add_argument("--channel", required=True)

    # deprecate
    p_dep = sub.add_parser("deprecate", help="Deprecate a release")
    p_dep.add_argument("--base-url", required=True)
    p_dep.add_argument("--auth-token", default=None)
    p_dep.add_argument("--release-id", required=True)
    p_dep.add_argument("--reason", default="")

    args = parser.parse_args(argv)

    if args.command == "health":
        client = ApolloHubClient(args.base_url, auth_token=args.auth_token, retry_policy=NO_RETRY)
        ok = client.check_health()
        print("OK" if ok else "UNREACHABLE")
        return 0 if ok else 1

    if args.command == "publish":
        policy = NO_RETRY if args.no_retry else RetryPolicy()
        client = ApolloHubClient(args.base_url, auth_token=args.auth_token, retry_policy=policy)
        req = PublishRequest(
            product_group=args.product_group,
            product_name=args.product_name,
            product_version=args.product_version,
            product_type=args.product_type,
            artifact_url=args.artifact_url,
            manifest_yaml=args.manifest_yaml,
            channel=args.channel,
            dry_run=args.dry_run,
        )
        result = client.publish_release(req)
        print(result.message)
        return 0 if result.success else 1

    if args.command == "detect-version":
        info = detect_version(args.version)
        if args.as_json:
            print(json.dumps({
                "raw": info.raw,
                "format": info.format.value,
                "release_type": info.release_type.value,
                "major": info.major,
                "minor": info.minor,
                "patch": info.patch,
                "prerelease": info.prerelease,
                "build_metadata": info.build_metadata,
            }, indent=2))
        else:
            print(f"Version: {info.raw}")
            print(f"Format:  {info.format.value}")
            print(f"Type:    {info.release_type.value}")
            if info.major is not None:
                print(f"Major:   {info.major}")
            if info.minor is not None:
                print(f"Minor:   {info.minor}")
            if info.patch is not None:
                print(f"Patch:   {info.patch}")
        return 0

    if args.command == "list":
        client = ApolloHubClient(args.base_url, auth_token=args.auth_token)
        page = client.list_releases(args.product_id, channel=args.channel, page=args.page)
        for r in page.items:
            print(f"{r.id}\t{r.version}\t{r.channel}\t{r.state}")
        print(f"\nTotal: {page.total} (page {page.page})")
        return 0

    if args.command == "promote":
        client = ApolloHubClient(args.base_url, auth_token=args.auth_token)
        result = client.promote_release(args.release_id, args.channel)
        print(json.dumps(result, indent=2))
        return 0

    if args.command == "deprecate":
        client = ApolloHubClient(args.base_url, auth_token=args.auth_token)
        result = client.deprecate_release(args.release_id, args.reason)
        print(json.dumps(result, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
