import asyncio
from bbot_server.modules.targets.targets_models import CreateTarget


# Cloud provider counts come from cloudcheck: they depend on its provider data, which it
# downloads at runtime, and on its version (11.1.0, the last release for Python 3.10,
# also tags every host under a domain where one tenant is listed, e.g. *.azure.com as
# GitHub). They are checked for shape and for the providers every version agrees on.
def without_cloud_providers(stats):
    return {k: v for k, v in stats.items() if k != "cloud_providers"}


def cloud_providers_ok(stats, required):
    cloud_providers = stats.get("cloud_providers")
    return (
        isinstance(cloud_providers, dict)
        and all(isinstance(k, str) and isinstance(v, int) and v > 0 for k, v in cloud_providers.items())
        and required <= cloud_providers.keys()
    )


async def test_applet_stats(bbot_server, bbot_events):
    bbot_server = await bbot_server(needs_worker=True)

    target1 = CreateTarget(
        target=["evilcorp.com"],
        blacklist=["www.evilcorp.com"],
    )
    target1 = await bbot_server.create_target(target1)

    # ingest BBOT events
    for scan_events in bbot_events:
        for e in scan_events:
            await bbot_server.insert_event(e)

    for _ in range(15):
        # global stats
        global_stats = await bbot_server.get_stats()
        expected_global_stats = {
            "dns_links": {
                "A": 13,
                "AAAA": 1,
                "CNAME": 1,
                "TXT": 8,
            },
            "open_ports": {
                "80": 3,
                "443": 3,
            },
            "technologies": {
                "cpe:/a:apache:http_server:2.4.12": 2,
                "cpe:/a:microsoft:internet_information_services": 1,
            },
            "findings": {
                "names": {
                    "CVE-2024-12345": 2,
                    "CVE-2025-54321": 2,
                },
                "severities": {
                    "CRITICAL": 2,
                    "HIGH": 2,
                },
                "counts_by_host": {
                    "www2.evilcorp.com": 2,
                    "www.evilcorp.com": 1,
                    "api.evilcorp.com": 1,
                },
                "severities_by_host": {
                    "www2.evilcorp.com": {
                        "HIGH": 1,
                        "CRITICAL": 1,
                    },
                    "www.evilcorp.com": {
                        "HIGH": 1,
                    },
                    "api.evilcorp.com": {
                        "CRITICAL": 1,
                    },
                },
            },
        }
        global_stats_ok = without_cloud_providers(global_stats) == expected_global_stats and cloud_providers_ok(
            global_stats, {"Amazon", "Microsoft"}
        )

        # by target
        stats_by_target = await bbot_server.get_stats(target_id=target1.id)
        expected_stats_by_target = {
            "dns_links": {
                "A": 9,
                "CNAME": 1,
                "TXT": 8,
            },
            "open_ports": {
                "80": 2,
                "443": 3,
            },
            "technologies": {
                "cpe:/a:apache:http_server:2.4.12": 2,
                "cpe:/a:microsoft:internet_information_services": 1,
            },
            "findings": {
                "names": {
                    "CVE-2024-12345": 1,
                    "CVE-2025-54321": 2,
                },
                "severities": {
                    "CRITICAL": 2,
                    "HIGH": 1,
                },
                "counts_by_host": {
                    "www2.evilcorp.com": 2,
                    "api.evilcorp.com": 1,
                },
                "severities_by_host": {
                    "www2.evilcorp.com": {
                        "HIGH": 1,
                        "CRITICAL": 1,
                    },
                    "api.evilcorp.com": {
                        "CRITICAL": 1,
                    },
                },
            },
        }
        stats_by_target_ok = without_cloud_providers(
            stats_by_target
        ) == expected_stats_by_target and cloud_providers_ok(stats_by_target, {"Amazon"})

        # by domain
        stats_by_domain = await bbot_server.get_stats(domain="www2.evilcorp.com")
        expected_stats_by_domain = {
            "dns_links": {
                "A": 2,
            },
            "open_ports": {
                "80": 1,
            },
            "technologies": {},
            "findings": {
                "names": {
                    "CVE-2024-12345": 1,
                    "CVE-2025-54321": 1,
                },
                "severities": {
                    "CRITICAL": 1,
                    "HIGH": 1,
                },
                "counts_by_host": {
                    "www2.evilcorp.com": 2,
                },
                "severities_by_host": {
                    "www2.evilcorp.com": {
                        "HIGH": 1,
                        "CRITICAL": 1,
                    },
                },
            },
        }
        stats_by_domain_ok = without_cloud_providers(
            stats_by_domain
        ) == expected_stats_by_domain and cloud_providers_ok(stats_by_domain, set())

        if global_stats_ok and stats_by_target_ok and stats_by_domain_ok:
            break

        await asyncio.sleep(0.5)

    assert without_cloud_providers(global_stats) == expected_global_stats
    assert cloud_providers_ok(global_stats, {"Amazon", "Microsoft"}), global_stats.get("cloud_providers")
    assert without_cloud_providers(stats_by_target) == expected_stats_by_target
    assert cloud_providers_ok(stats_by_target, {"Amazon"}), stats_by_target.get("cloud_providers")
    assert without_cloud_providers(stats_by_domain) == expected_stats_by_domain
    assert cloud_providers_ok(stats_by_domain, set()), stats_by_domain.get("cloud_providers")
