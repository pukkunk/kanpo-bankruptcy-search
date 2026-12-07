from pathlib import Path
import pytest

from conftest import PDF_NAMES


@pytest.mark.integration
@pytest.mark.network
def test_download_four_sample_pdfs(sample_pdfs):
    assert len(sample_pdfs) == 4
    assert [path.name for path in sample_pdfs] == list(PDF_NAMES)
    for path in sample_pdfs:
        assert path.is_file()
        assert path.stat().st_size > 5
        assert path.read_bytes()[:5] == b"%PDF-"


def test_pdf_cache_directory_is_git_ignored():
    gitignore = (Path(__file__).resolve().parents[1] / ".gitignore").read_text(encoding="utf-8")
    assert "testdata/pdf/" in gitignore
