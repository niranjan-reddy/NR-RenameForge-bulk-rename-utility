import pytest

from renameforge.core.rules import (
    CaseRule,
    ExtensionRule,
    FindReplaceRule,
    InsertAffixRule,
    SequenceRule,
    StripTrimRule,
    TokenTemplateRule,
    apply_rules_to_paths,
    deserialize_rule,
    serialize_rule,
)


@pytest.mark.parametrize(
    ("rule", "source", "expected"),
    [
        (FindReplaceRule(find="cat", replace="dog"), "cat file.TXT", "dog file.TXT"),
        (
            FindReplaceRule(find="[0-9]+", replacement="X", use_regex=True),
            "image123.png",
            "imageX.png",
        ),
        (
            FindReplaceRule(find=r"(\d+)", replace=r"n\1", use_regex=True),
            "image123.png",
            "imagen123.png",
        ),
        (
            FindReplaceRule(
                find="PNG",
                replacement="jpg",
                scope="extension",
                case_sensitive=False,
            ),
            "photo.PNG",
            "photo.jpg",
        ),
        (
            FindReplaceRule(find=".", replacement="_", scope="full"),
            "a.txt",
            "a_txt",
        ),
        (
            ExtensionRule(old_extension=".jpeg", new_extension=".jpg"),
            "photo.jpeg",
            "photo.jpg",
        ),
        (ExtensionRule(action="lowercase"), "photo.JpG", "photo.jpg"),
        (ExtensionRule(action="uppercase"), "photo.jpg", "photo.JPG"),
        (ExtensionRule(action="strip"), "archive.tar.gz", "archive.tar"),
        (ExtensionRule(action="append", extension="bak"), "data.txt", "data.txt.bak"),
        (
            InsertAffixRule(action="prefix", text="pre_"),
            "photo.jpg",
            "pre_photo.jpg",
        ),
        (
            InsertAffixRule(action="suffix", text="_edit"),
            "photo.jpg",
            "photo_edit.jpg",
        ),
        (
            InsertAffixRule(action="insert", text="X", index=2),
            "photo.jpg",
            "phXoto.jpg",
        ),
        (StripTrimRule(action="remove_first", count=2), "photo.jpg", "oto.jpg"),
        (StripTrimRule(action="remove_last", count=2), "photo.jpg", "pho.jpg"),
        (StripTrimRule(action="strip_leading"), "  photo.jpg", "photo.jpg"),
        (StripTrimRule(action="strip_trailing"), "photo  .jpg", "photo.jpg"),
        (StripTrimRule(action="collapse"), "one__  two.jpg", "one_two.jpg"),
        (CaseRule(mode="lowercase"), "MyPhoto.JPG", "myphoto.JPG"),
        (CaseRule(mode="UPPERCASE"), "MyPhoto.JPG", "MYPHOTO.JPG"),
        (CaseRule(mode="Title Case"), "my_photo-file.JPG", "My Photo File.JPG"),
        (CaseRule(mode="snake_case"), "MyHTTPFile.JPG", "my_http_file.JPG"),
        (CaseRule(mode="kebab-case"), "My HTTP File.JPG", "my-http-file.JPG"),
        (CaseRule(mode="camelCase"), "my_http_file.JPG", "myHttpFile.JPG"),
        (
            SequenceRule(start=2, step=3, padding=3, position="prefix"),
            "file.txt",
            "002file.txt",
        ),
        (SequenceRule(start=7, padding=2, position="suffix"), "file.txt", "file07.txt"),
        (SequenceRule(start=4, position="token"), "shot_{num}.png", "shot_4.png"),
    ],
)
def test_rules_transform_filenames(rule, source, expected):
    assert rule.apply(source) == expected


def test_rules_are_serializable_and_round_trip():
    rule = FindReplaceRule(
        find="old",
        replacement="new",
        scope="stem",
        case_sensitive=False,
    )
    assert deserialize_rule(serialize_rule(rule)) == rule


def test_sequence_sort_order_preserves_input_order(tmp_path):
    late = tmp_path / "z.txt"
    early = tmp_path / "a.txt"
    expected = apply_rules_to_paths(
        [late, early],
        [SequenceRule(start=1, padding=2, position="prefix", sort_order="name")],
    )
    assert expected == [tmp_path / "02z.txt", tmp_path / "01a.txt"]


def test_sequence_sort_order_can_use_size(tmp_path):
    small = tmp_path / "small.txt"
    large = tmp_path / "large.txt"
    small.write_text("x", encoding="utf-8")
    large.write_text("larger", encoding="utf-8")
    expected = apply_rules_to_paths(
        [large, small],
        [SequenceRule(start=1, position="suffix", sort_order="size")],
    )
    assert expected == [tmp_path / "large2.txt", tmp_path / "small1.txt"]


def test_directory_rules_treat_dotted_names_as_a_whole(tmp_path):
    source = tmp_path / "Release.V1"
    source.mkdir()
    expected = apply_rules_to_paths(
        [source],
        [
            FindReplaceRule(find="V1", replace="v2"),
            CaseRule(mode="lowercase"),
        ],
    )

    assert expected == [tmp_path / "release.v2"]
    assert ExtensionRule(action="strip").apply("Release.V1", path=source) == (
        "Release.V1"
    )


def test_token_template_rule_includes_number_and_extension(tmp_path):
    source = tmp_path / "picture.png"
    rule = TokenTemplateRule(template="{name}_{num:03d}.{ext}")
    assert rule.apply(source.name, path=source, num=5) == "picture_005.png"


def test_empty_find_is_rejected():
    with pytest.raises(ValueError, match="cannot be empty"):
        FindReplaceRule(find="").apply("file.txt")


def test_append_extension_requires_value():
    with pytest.raises(ValueError, match="required"):
        ExtensionRule(action="append").apply("file.txt")