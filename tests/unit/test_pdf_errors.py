"""What the user reads when opendataloader-pdf cannot read a PDF."""

from __future__ import annotations

import logging
import subprocess

import opendataloader_pdf
import pytest

from domain.ingestion.pdf_extract import extract_pdf

COMMAND = ["java", "-jar", "opendataloader-pdf-cli.jar", "broken.pdf"]


def _fail_with(monkeypatch, returncode: int, stderr: str = "") -> None:
    def convert(**_kwargs):
        raise subprocess.CalledProcessError(returncode, COMMAND, output="", stderr=stderr)

    monkeypatch.setattr(opendataloader_pdf, "convert", convert)


def test_a_damaged_pdf_is_described_and_the_command_goes_to_the_log(monkeypatch, caplog):
    _fail_with(monkeypatch, 1)
    with caplog.at_level(logging.WARNING), pytest.raises(RuntimeError) as error:
        extract_pdf("broken.pdf")
    assert str(error.value) == "The PDF could not be read: the file may be damaged or protected by a password"
    assert "opendataloader-pdf-cli.jar" in caplog.text


@pytest.mark.parametrize("returncode, stderr", [
    (1, "The operation couldn’t be completed. Unable to locate a Java Runtime."),
    (1, "Error: java.lang.UnsupportedClassVersionError: org/opendataloader/pdf/cli/CLIMain"),
    (-9, ""),
])
def test_a_failure_of_the_java_runtime_is_not_blamed_on_the_file(monkeypatch, returncode, stderr):
    _fail_with(monkeypatch, returncode, stderr)
    with pytest.raises(RuntimeError, match="PDF extraction failed"):
        extract_pdf("fine.pdf")
