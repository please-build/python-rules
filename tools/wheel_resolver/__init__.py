import click
import typing
import logging
import click_log
import sys
import tools.wheel_resolver.wheel as wheel
import tools.wheel_resolver.output as output
import packaging.tags as tags
import distlib.locators
import itertools

_LOGGER = logging.getLogger(__name__)

click_log.basic_config(_LOGGER)


@click.command()
@click.option(
    "--url",
    "--urls",
    multiple=True,
    metavar="URL",
    default=[],
    help="URLs to check for package before looking in the wheel index",
)
@click.option(
    "--package-name",
    "--package",
    metavar="NAME",
    required=True,
    help="Name of Python package in PyPI",
)
@click.option(
    "--package-version",
    "--version",
    metavar="VERSION",
    help="Version of Python package in PyPI",
)
@click.option(
    "--interpreter",
    default=list(dict.fromkeys(t.interpreter for t in tags.sys_tags())),
    multiple=True,
    metavar="INTERPRETER",
    show_default=True,
    help="The interpreter name or abbreviation code with version, for example py31 or cp310",
)
@click.option(
    "--platform",
    # Must cast to list so click knows we want multiple default values.
    default=list(dict.fromkeys(t.platform for t in tags.sys_tags())),
    metavar="PLATFORM",
    multiple=True,
    help="The platform identifier, for example linux_x86_64 or linux_i686",
)
@click.option(
    "--abi",
    default=list(dict.fromkeys(t.abi for t in tags.sys_tags())),
    metavar="ABI",
    show_default=True,
    multiple=True,
    help="The ABI identifier, for example cp310 or abi3",
)
@click.option(
    "--prereleases",
    default=False,
    metavar="PRERELEASES",
    show_default=True,
    multiple=False,
    help="Whether prereleased wheels should also be downloaded",
)
@click_log.simple_verbosity_option(_LOGGER)
def main(
    url: typing.Tuple[str],
    package_name: str,
    package_version: typing.Optional[str],
    interpreter: typing.Tuple[str, ...],
    platform: typing.Tuple[str, ...],
    abi: typing.Tuple[str, ...],
    prereleases: bool = False,
):
    """Resolve a wheel by name and version to a URL.

    If URLs are specified, they are checked literally before doing a lookup in
    PyPI for PACKAGE with VERSION.

    """
    try:
        output_name = output.get()
    except output.OutputNotSetError:
        _LOGGER.error("could not get $OUTS")
        sys.exit(1)

    if output.download(package_name, package_version, url, output_name):
        return

    locator = distlib.locators.SimpleScrapingLocator(url="https://pypi.org/simple")
    locator.wheel_tags = list(itertools.product(interpreter, abi, platform))

    wheel_tags = _ordered_tags(interpreter, abi, platform)

    try:
        u = wheel.url(
            package_name=package_name,
            package_version=package_version,
            tags=wheel_tags,
            locator=locator,
            prereleases=prereleases,
        )
        pypi_url = (u,)
    except Exception as error:
        _LOGGER.error(error)
        _LOGGER.error(f"could not find PyPI URL for {package_name}-{package_version}")
        sys.exit(1)

    if not output.download(package_name, package_version, pypi_url, output_name):
        _LOGGER.error("could not download %s-%s", package_name, package_version)
        sys.exit(1)


def _ordered_tags(
    interpreters: typing.Iterable[str],
    abis: typing.Iterable[str],
    platforms: typing.Iterable[str],
) -> typing.List[str]:
    """Return wheel tags ordered from most to least specific.

    As with packaging.tags.generic_tags, the "none" ABI is added as the least
    specific ABI if it is not already in abis, so pure-Python wheels match.

    Tags are ordered by, in decreasing importance:
      1. platform: the given platforms, in order, then "any".
      2. ABI, in the order given, with "none" last unless given explicitly.
      3. interpreter, in the order given.

    This means a wheel for a specific platform and ABI built for an older
    interpreter (e.g. cp313-abi3-manylinux_2_17_x86_64) is preferred over a less
    specific wheel for a newer interpreter (e.g. cp314-none-any).

    Duplicates are removed, keeping the first occurrence.
    """
    # Materialise the inputs so that generators can be iterated repeatedly.
    interpreters, abis = list(interpreters), list(abis)
    if "none" not in abis:
        abis.append("none")
    return list(
        dict.fromkeys(
            str(tags.Tag(i, a, p))
            for p in (*platforms, "any")
            for a in abis
            for i in interpreters
        )
    )
