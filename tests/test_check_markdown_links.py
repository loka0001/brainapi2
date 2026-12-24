from __future__ import annotations

import urllib.error

import pytest

from scripts import check_markdown_links as links


def test_extracts_inline_reference_and_html_links_with_line_numbers():
    text = """[a](one.md) and [b](<two words.md> "title")
![shot](img/x_(1).png)

[ref]: three.md
[^note]: not a link
<a class="x" href="four.md">x</a> <img src='five.png'>
[![badge](six.svg)](seven.md)
"""
    assert links.extract_links(text) == [
        (1, "one.md"),
        (1, "two words.md"),
        (2, "img/x_(1).png"),
        (4, "three.md"),
        (6, "five.png"),
        (6, "four.md"),
        (7, "seven.md"),
        (7, "six.svg"),
    ]


def test_ignores_code_and_comments():
    text = """```md
[a](no.md)
~~~
[b](no.md)
```
`[c](no.md)` and ``[d](`no.md)``
<!-- [e](no.md)
[f](no.md) -->
~~~
[g](no.md)
~~~
[h](yes.md)
"""
    assert links.extract_links(text) == [(12, "yes.md")]


@pytest.mark.parametrize(
    ("heading", "anchor"),
    [
        ("Getting started", "getting-started"),
        ("What's new in v2.0?", "whats-new-in-v20"),
        ("`make start-all` & friends", "make-start-all--friends"),
        ("See [the guide](guide.md) **now**", "see-the-guide-now"),
        ("MODELS_MODE and _local_", "models_mode-and-local"),
        ("🚀 Quickstart", "-quickstart"),
        ("⚙\ufe0f Setup", "\ufe0f-setup"),
        ("Città", "città"),
    ],
)
def test_slugify_matches_github(heading: str, anchor: str):
    assert links.slugify(heading) == anchor


def test_heading_anchors_number_repeats_and_include_ids():
    text = """# Usage
## Usage
### Usage ###
Under
-----
<a id="custom"></a>
```sh
# not a heading
```
"""
    assert links.heading_anchors(text) == {
        "usage",
        "usage-1",
        "usage-2",
        "under",
        "custom",
    }


def run(tmp_path, capsys, *args: str) -> tuple[int, str]:
    code = links.main([str(tmp_path / "README.md"), *args], root=tmp_path)
    return code, capsys.readouterr().out


def test_reports_file_line_link_and_reason(tmp_path, capsys):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "guide one.md").write_text("# Setup\n", encoding="utf-8")
    (tmp_path / "README.md").write_text(
        "# Top\n"
        "[ok](docs/guide%20one.md#setup) [ok](#top) [ok](/docs) [ok](mailto:a@b.c)\n"
        "[bad](docs/gone.md)\n"
        "[bad](docs/guide%20one.md#gone)\n"
        "[bad](../outside.md)\n",
        encoding="utf-8",
    )
    code, out = run(tmp_path, capsys)
    assert code == 1
    assert out.splitlines() == [
        "README.md:3: docs/gone.md: file not found",
        "README.md:4: docs/guide%20one.md#gone: no heading or id for #gone",
        "README.md:5: ../outside.md: points outside the repository",
        "1 files checked, 3 broken links",
    ]


def test_clean_document_exits_zero(tmp_path, capsys):
    (tmp_path / "README.md").write_text("[ok](#top)\n\n# Top\n", encoding="utf-8")
    assert run(tmp_path, capsys)[0] == 0


def test_missing_path_exits_two(tmp_path):
    assert links.main([str(tmp_path / "gone.md")], root=tmp_path) == 2


def test_external_links_are_opt_in_and_requested_once(tmp_path, capsys, monkeypatch):
    requested = []

    def fake(url, timeout):
        requested.append((url, timeout))
        return "HTTP 404"

    monkeypatch.setattr(links, "check_external", fake)
    (tmp_path / "README.md").write_text(
        "[a](https://example.com/x) [b](https://example.com/x)\n"
        "[c](https://discord.gg/abc)\n",
        encoding="utf-8",
    )
    assert run(tmp_path, capsys)[0] == 0
    assert requested == []
    code, out = run(tmp_path, capsys, "--external", "--timeout", "3")
    assert code == 1
    assert requested == [("https://example.com/x", 3.0)]
    assert out.count("HTTP 404") == 2


@pytest.mark.parametrize(
    ("error", "attempts", "reason"),
    [
        (urllib.error.HTTPError("u", 404, "", None, None), 1, "HTTP 404"),
        (urllib.error.HTTPError("u", 503, "", None, None), 3, "HTTP 503"),
        (TimeoutError("timed out"), 3, "timed out"),
    ],
)
def test_external_retries_only_temporary_failures(monkeypatch, error, attempts, reason):
    calls = []

    def fail(request, timeout):
        calls.append(request.full_url)
        raise error

    monkeypatch.setattr(links.urllib.request, "urlopen", fail)
    monkeypatch.setattr(links.time, "sleep", lambda seconds: None)
    assert links.check_external("https://example.com/#part", 1) == reason
    assert calls == ["https://example.com/"] * attempts
