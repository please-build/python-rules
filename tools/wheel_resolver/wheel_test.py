import tools.wheel_resolver.wheel as sut
import collections
import typing
import unittest
import unittest.mock
import distlib.locators
import distlib.database
import logging

IsCompatibleCase = collections.namedtuple(
    "IsCompatibleCase",
    ["url", "tags", "expected"],
)


class TestUrl(unittest.TestCase):
    def _mock_locator(
        self,
        *,
        with_distribution: bool = True,
        download_urls: typing.Optional[typing.Set[str]] = None,
    ) -> unittest.mock.MagicMock:
        distribution = None
        if with_distribution:
            distribution = distlib.database.Distribution(
                metadata=unittest.mock.MagicMock()
            )
            distribution.download_urls = (
                download_urls if download_urls is not None else set()
            )

        return unittest.mock.MagicMock(
            spec=distlib.locators.PyPIJSONLocator,
            locate=unittest.mock.MagicMock(return_value=distribution),
            base_url="",
        )

    def test_no_distribution(self) -> None:
        with self.assertRaises(sut.DistributionNotFoundError):
            sut.url(
                package_name="",
                package_version=None,
                tags=[],
                locator=self._mock_locator(with_distribution=False),
            )

    def test_no_compatible_urls(self) -> None:
        with self.assertRaises(sut.CompatibleUrlNotFoundError):
            sut.url(
                package_name="",
                package_version=None,
                tags=[],
                locator=self._mock_locator(),
            )

    @unittest.skip("caplog doesn't capture logging")
    def test_warns_multiple_compatible_urls(self, caplog) -> None:
        with caplog.at_level(logging.WARNING, logger=sut.__name__):
            sut.url(
                package_name="pyyaml",
                package_version="6.0.1",
                tags=[
                    "cp310-cp310-manylinux_2_17_x86_64",
                    "cp311-cp311-manylinux_2_17_x86_64",
                ],
                locator=self._mock_locator(
                    download_urls={
                        "https://files.pythonhosted.org/packages/29/61/bf33c6c85c55bc45a29eee3195848ff2d518d84735eb0e2d8cb42e0d285e/PyYAML-6.0.1-cp310-cp310-manylinux_2_17_x86_64.manylinux2014_x86_64.whl",
                        "https://files.pythonhosted.org/packages/7b/5e/efd033ab7199a0b2044dab3b9f7a4f6670e6a52c089de572e928d2873b06/PyYAML-6.0.1-cp311-cp311-manylinux_2_17_x86_64.manylinux2014_x86_64.whl",
                    }
                ),
            )
            assert len(caplog.records) > 0
            assert any(x.level == logging.WARNING for x in caplog.records)

    _PURE_PYTHON_URL = "https://files.pythonhosted.org/packages/py3/c/coverage/coverage-7.18.0-py3-none-any.whl"
    _CP311_MANYLINUX_URL = "https://files.pythonhosted.org/packages/cp311/c/coverage/coverage-7.18.0-cp311-cp311-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl"
    _CP312_MANYLINUX_URL = "https://files.pythonhosted.org/packages/cp312/c/coverage/coverage-7.18.0-cp312-cp312-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl"
    _CP312_MUSLLINUX_URL = "https://files.pythonhosted.org/packages/cp312/c/coverage/coverage-7.18.0-cp312-cp312-musllinux_1_2_x86_64.whl"
    _COVERAGE_URLS = {
        _PURE_PYTHON_URL,
        _CP311_MANYLINUX_URL,
        _CP312_MANYLINUX_URL,
        _CP312_MUSLLINUX_URL,
    }

    def _coverage_url(self, tags: typing.List[str]) -> str:
        return sut.url(
            package_name="coverage",
            package_version="7.18.0",
            tags=tags,
            locator=self._mock_locator(download_urls=self._COVERAGE_URLS),
        )

    def test_prefers_compiled_wheel_over_pure_python(self) -> None:
        url = self._coverage_url(
            [
                "cp312-cp312-manylinux_2_28_x86_64",
                "cp312-cp312-manylinux_2_5_x86_64",
                "py3-none-any",
            ]
        )
        assert url == self._CP312_MANYLINUX_URL

    def test_selects_wheel_for_interpreter(self) -> None:
        url = self._coverage_url(
            ["cp311-cp311-manylinux_2_28_x86_64", "py3-none-any"]
        )
        assert url == self._CP311_MANYLINUX_URL

    def test_falls_back_to_pure_python(self) -> None:
        url = self._coverage_url(
            ["cp313-cp313-manylinux_2_28_x86_64", "py3-none-any"]
        )
        assert url == self._PURE_PYTHON_URL

    def test_respects_tag_order(self) -> None:
        url = self._coverage_url(
            [
                "cp312-cp312-musllinux_1_2_x86_64",
                "cp312-cp312-manylinux_2_28_x86_64",
            ]
        )
        assert url == self._CP312_MUSLLINUX_URL

    def test_no_wheel_matches_tags(self) -> None:
        with self.assertRaises(sut.CompatibleUrlNotFoundError):
            self._coverage_url(["cp313-cp313-manylinux_2_28_x86_64"])

    def test_ignores_non_wheels_and_unparsable_wheels(self) -> None:
        expected = "https://example.com/pkg-1.0-py3-none-any.whl"
        assert expected == sut.url(
            package_name="pkg",
            package_version="1.0",
            tags=["py3-none-any"],
            locator=self._mock_locator(
                download_urls={
                    expected,
                    "https://example.com/pkg-1.0.tar.gz",
                    "https://example.com/not-a-wheel.whl",
                }
            ),
        )

    def test_has_compatible_urls(self) -> None:
        expected = "https://files.pythonhosted.org/packages/29/61/bf33c6c85c55bc45a29eee3195848ff2d518d84735eb0e2d8cb42e0d285e/PyYAML-6.0.1-cp310-cp310-manylinux_2_17_x86_64.manylinux2014_x86_64.whl"
        assert expected == sut.url(
            package_name="pyyaml",
            package_version="6.0.1",
            tags=["cp310-cp310-manylinux_2_17_x86_64"],
            locator=self._mock_locator(download_urls={expected}),
        )
