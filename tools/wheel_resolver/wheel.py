import typing
import distlib.locators
import logging
import packaging.tags
import packaging.utils

_LOGGER = logging.getLogger(__name__)


class DistributionNotFoundError(RuntimeError):
    pass


class CompatibleUrlNotFoundError(RuntimeError):
    pass


def url(
    *,
    package_name: str,
    package_version: typing.Optional[str],
    tags: typing.List[str],
    locator: distlib.locators.Locator,
    prereleases: bool = True,
) -> str:
    _LOGGER.info(
        "locating %s-%s",
        package_name,
        package_version,
    )
    _LOGGER.debug("tags: %s", ", ".join(tags))
    _LOGGER.debug("prerelease wheels: %s", prereleases)

    requirement = package_name
    if package_version:
        requirement = f"{requirement} (=={package_version})"
    _LOGGER.debug("requirement: %r", requirement)

    distribution = locator.locate(requirement=requirement, prereleases=prereleases)
    _LOGGER.debug("distribution: %r", distribution)

    if not distribution:
        raise DistributionNotFoundError(
            f"{package_name}-{package_version} not found in {locator.base_url!r} using {requirement!r}"
        )

    _LOGGER.debug(
        "len(distribution.download_urls): %d", len(distribution.download_urls)
    )

    # Tags are in order of preference, most preferred first.
    priorities: typing.Dict[packaging.tags.Tag, int] = {}
    for i, t in enumerate(tags):
        for tag in packaging.tags.parse_tag(t):
            priorities.setdefault(tag, i)

    ranked = []
    for u in distribution.download_urls:
        if not _is_wheel(u):
            continue
        priority = _priority(u, priorities)
        if priority is None:
            _LOGGER.debug("skipping incompatible wheel: %s", u)
            continue
        ranked.append((priority, u))

    if not ranked:
        raise CompatibleUrlNotFoundError(
            f"{package_name}-{package_version} has no compatible URLs"
        )

    ranked.sort()
    compatible_urls = [u for _, u in ranked]

    if len(compatible_urls) > 1:
        _LOGGER.warning(
            "found %d URLs for %s-%s, using the most preferred:\n - %s",
            len(compatible_urls),
            package_name,
            package_version,
            "\n - ".join(compatible_urls),
        )

    return compatible_urls[0]


def _priority(
    url: str, priorities: typing.Dict[packaging.tags.Tag, int]
) -> typing.Optional[int]:
    """Return the priority of the url, based on which tag it matches in the 
    ordered list of tags passed as argument to URL. Returns None if none match."""
    filename = url.rsplit("/", 1)[-1].split("#", 1)[0]
    try:
        _, _, _, wheel_tags = packaging.utils.parse_wheel_filename(filename)
    except packaging.utils.InvalidWheelFilename:
        _LOGGER.debug("could not parse wheel filename: %s", filename)
        return None
    matches = [priorities[t] for t in wheel_tags if t in priorities]
    return min(matches) if matches else None


def _is_wheel(url: str) -> bool:
    return url.endswith(".whl")
