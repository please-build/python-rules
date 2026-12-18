import click.testing
import unittest
import unittest.mock
import tools.wheel_resolver as sut


class TestMain(unittest.TestCase):
    def test_help(self) -> None:
        runner = click.testing.CliRunner()
        result = runner.invoke(cli=sut.main, args=["--help"])
        assert result.exit_code == 0

    def test_any_in_platforms(self) -> None:
        runner = click.testing.CliRunner()
        with unittest.mock.patch.object(sut.wheel, "url") as mock_url:
            result = runner.invoke(
                cli=sut.main,
                args=[
                    "--package-name",
                    "pytest-unordered",
                    "--package-version",
                    "0.6.0",
                    "--interpreter",
                    "py3",
                ],
            )
            for _, _, kwargs in mock_url.mock_calls:
                # Due to tags being a required keyword argument
                if "tags" in kwargs:
                    assert any([t for t in kwargs["tags"] if t.endswith("any")])

    @unittest.mock.patch.object(sut.output, "get")
    @unittest.mock.patch.object(sut.output, "download")
    @unittest.mock.patch.object(sut.wheel, "url")
    def test_tags_preserve_priority_order(
        self,
        mock_wheel_url: unittest.mock.MagicMock,
        mock_output_download: unittest.mock.MagicMock,
        mock_output_get: unittest.mock.MagicMock,
    ) -> None:
        mock_output_get.return_value = "output_name"
        # First call checks literal URLs (none), second downloads the PyPI URL.
        mock_output_download.side_effect = [False, True]
        mock_wheel_url.return_value = "https://example.com/pkg.whl"

        runner = click.testing.CliRunner()
        result = runner.invoke(
            cli=sut.main,
            args=[
                "--package-name",
                "some-package",
                "--interpreter",
                "cp313",
                # Duplicates must be removed without changing priority order.
                "--abi",
                "cp313",
                "--abi",
                "abi3",
                "--abi",
                "cp313",
                "--platform",
                "manylinux_2_17_x86_64",
                "--platform",
                "linux_x86_64",
                "--platform",
                "manylinux_2_17_x86_64",
            ],
        )

        assert result.exit_code == 0, result.output
        tag_list = mock_wheel_url.call_args.kwargs["tags"]
        self.assertEqual(
            tag_list,
            [
                "cp313-cp313-manylinux_2_17_x86_64",
                "cp313-abi3-manylinux_2_17_x86_64",
                "cp313-none-manylinux_2_17_x86_64",
                "cp313-cp313-linux_x86_64",
                "cp313-abi3-linux_x86_64",
                "cp313-none-linux_x86_64",
                "cp313-cp313-any",
                "cp313-abi3-any",
                "cp313-none-any",
            ],
        )

    @unittest.mock.patch.object(sut.output, "get")
    @unittest.mock.patch.object(sut.output, "download")
    @unittest.mock.patch.object(sut.wheel, "url")
    def test_prefers_more_specific_tag_from_older_interpreter(
        self,
        mock_wheel_url: unittest.mock.MagicMock,
        mock_output_download: unittest.mock.MagicMock,
        mock_output_get: unittest.mock.MagicMock,
    ) -> None:
        """A more specific wheel (abi3 on a specific platform) built for an older
        interpreter is preferred over a less specific wheel (no ABI, any platform)
        for a newer interpreter."""
        mock_output_get.return_value = "output_name"
        mock_output_download.side_effect = [False, True]
        mock_wheel_url.return_value = "https://example.com/pkg.whl"

        platform = "manylinux_2_17_x86_64"
        runner = click.testing.CliRunner()
        result = runner.invoke(
            cli=sut.main,
            args=[
                "--package-name",
                "some-package",
                "--interpreter",
                "cp314",
                "--interpreter",
                "cp313",
                "--abi",
                "abi3",
                "--abi",
                "none",
                "--platform",
                "manylinux_2_17_x86_64",
            ],
        )
        assert result.exit_code == 0, result.output
        tag_list = mock_wheel_url.call_args.kwargs["tags"]

        self.assertEqual(
            tag_list,
            [
                "cp314-abi3-manylinux_2_17_x86_64",
                # tag for older interpreter but specific ABI appears
                # before tag for newer interpreter but no ABI.
                "cp313-abi3-manylinux_2_17_x86_64",
                "cp314-none-manylinux_2_17_x86_64",
                "cp313-none-manylinux_2_17_x86_64",
                "cp314-abi3-any",
                "cp313-abi3-any",
                "cp314-none-any",
                "cp313-none-any",
            ],
        )

    @unittest.mock.patch.object(sut, "_LOGGER")
    @unittest.mock.patch.object(sut.output, "get")
    def test_output_not_set_error(
        self,
        mock_output_get: unittest.mock.MagicMock,
        mock_logger: unittest.mock.MagicMock,
    ) -> None:
        mock_output_get.side_effect = sut.output.OutputNotSetError

        runner = click.testing.CliRunner()
        result = runner.invoke(cli=sut.main, args=["--package-name", "some-package"])

        mock_logger.error.assert_called_once_with("could not get $OUTS")
        assert result.exit_code == 1

    @unittest.mock.patch.object(sut.output, "get")
    @unittest.mock.patch.object(sut.output, "download")
    @unittest.mock.patch.object(sut.wheel, "url")
    @unittest.mock.patch.object(sut, "_LOGGER")
    def test_wheel_url_error(
        self,
        mock_logger: unittest.mock.MagicMock,
        mock_wheel_url: unittest.mock.MagicMock,
        mock_output_download: unittest.mock.MagicMock,
        mock_output_get: unittest.mock.MagicMock,
    ) -> None:

        # Setup variables
        package_name = "test-package"
        package_version = "1.0.0"
        exception_message = "Test Exception"

        # Set up mocks
        mock_output_get.return_value = "output_name"
        mock_output_download.return_value = False
        mock_wheel_url.side_effect = Exception(exception_message)

        # Run the command
        runner = click.testing.CliRunner()
        result = runner.invoke(
            cli=sut.main,
            args=[
                "--package-name",
                f"{package_name}",
                "--package-version",
                f"{package_version}",
            ],
        )

        # Check that the error was logged correctly
        mock_logger.error.assert_any_call(
            f"could not find PyPI URL for {package_name}-{package_version}",
        )

        # Check that the program exited with an error code
        assert result.exit_code == 1


class TestOrderedTags(unittest.TestCase):
    def test_orders_by_platform_then_abi_then_interpreter(self) -> None:
        self.assertEqual(
            sut._ordered_tags(["cp314", "cp313"], ["abi3", "none"], ["linux_x86_64"]),
            [
                "cp314-abi3-linux_x86_64",
                "cp313-abi3-linux_x86_64",
                "cp314-none-linux_x86_64",
                "cp313-none-linux_x86_64",
                "cp314-abi3-any",
                "cp313-abi3-any",
                "cp314-none-any",
                "cp313-none-any",
            ],
        )

    def test_adds_none_abi_last_when_missing(self) -> None:
        self.assertEqual(
            sut._ordered_tags(["cp313"], ["cp313", "abi3"], ["linux_x86_64"]),
            [
                "cp313-cp313-linux_x86_64",
                "cp313-abi3-linux_x86_64",
                "cp313-none-linux_x86_64",
                "cp313-cp313-any",
                "cp313-abi3-any",
                "cp313-none-any",
            ],
        )

    def test_keeps_explicit_none_abi_position(self) -> None:
        self.assertEqual(
            sut._ordered_tags(["cp313"], ["none", "abi3"], ["linux_x86_64"]),
            [
                "cp313-none-linux_x86_64",
                "cp313-abi3-linux_x86_64",
                "cp313-none-any",
                "cp313-abi3-any",
            ],
        )

    def test_removes_duplicates_keeping_first(self) -> None:
        self.assertEqual(
            sut._ordered_tags(
                ["cp313", "cp313"],
                ["abi3", "none", "abi3"],
                ["linux_x86_64", "any", "linux_x86_64"],
            ),
            [
                "cp313-abi3-linux_x86_64",
                "cp313-none-linux_x86_64",
                "cp313-abi3-any",
                "cp313-none-any",
            ],
        )

    def test_accepts_generators(self) -> None:
        self.assertEqual(
            sut._ordered_tags(
                (i for i in ["cp313"]),
                (a for a in ["abi3"]),
                (p for p in ["linux_x86_64"]),
            ),
            [
                "cp313-abi3-linux_x86_64",
                "cp313-none-linux_x86_64",
                "cp313-abi3-any",
                "cp313-none-any",
            ],
        )
