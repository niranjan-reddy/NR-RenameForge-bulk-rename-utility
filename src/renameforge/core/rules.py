"""Composable, Pydantic-serializable filename transformation rules."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal, Sequence, Union

from pydantic import BaseModel, ConfigDict, Field

from renameforge.core.tokens import resolve_template


def _is_directory_path(path: Path | None, is_directory: bool | None) -> bool:
    if is_directory is not None:
        return is_directory
    return path.is_dir() if path is not None else False


def _split_name(
    name: str,
    *,
    path: Path | None = None,
    is_directory: bool | None = None,
) -> tuple[str, str]:
    if _is_directory_path(path, is_directory):
        return name, ""
    path = Path(name)
    return path.stem, path.suffix


def _join_name(stem: str, extension: str) -> str:
    return f"{stem}{extension}"


class RenameRule(BaseModel):
    """Base type for rule objects and serialization configuration."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    kind: str

    def apply(
        self,
        name: str,
        *,
        path: Path | None = None,
        num: int = 1,
        is_directory: bool | None = None,
    ) -> str:
        raise NotImplementedError


class FindReplaceRule(RenameRule):
    kind: Literal["find_replace"] = "find_replace"
    find: str
    replacement: str = Field(default="", alias="replace")
    use_regex: bool = False
    case_sensitive: bool = True
    scope: Literal["stem", "extension", "full"] = "stem"

    def apply(
        self,
        name: str,
        *,
        path: Path | None = None,
        num: int = 1,
        is_directory: bool | None = None,
    ) -> str:
        if not self.find:
            raise ValueError("Find text cannot be empty")
        if self.scope == "full":
            return self._replace(name)
        stem, extension = _split_name(
            name, path=path, is_directory=is_directory
        )
        if self.scope == "stem":
            return _join_name(self._replace(stem), extension)
        if not extension:
            return name
        changed_extension = self._replace(extension[1:] if extension else "")
        return f"{stem}.{changed_extension}" if changed_extension else stem

    def _replace(self, value: str) -> str:
        pattern = self.find if self.use_regex else re.escape(self.find)
        flags = 0 if self.case_sensitive else re.IGNORECASE
        if self.use_regex:
            return re.sub(pattern, self.replacement, value, flags=flags)
        return re.sub(pattern, lambda _: self.replacement, value, flags=flags)


class ExtensionRule(RenameRule):
    kind: Literal["extension"] = "extension"
    action: Literal[
        "replace", "lowercase", "uppercase", "strip", "append",
        "force_lowercase", "force_uppercase", "strip_last", "append_extension",
    ] = "replace"
    old_extension: str | None = None
    new_extension: str | None = None
    extension: str | None = None

    @staticmethod
    def _normalized_extension(value: str | None) -> str:
        if value is None:
            return ""
        return value[1:] if value.startswith(".") else value

    def apply(
        self,
        name: str,
        *,
        path: Path | None = None,
        num: int = 1,
        is_directory: bool | None = None,
    ) -> str:
        if _is_directory_path(path, is_directory):
            return name
        stem, current = _split_name(
            name, path=path, is_directory=is_directory
        )
        current_without_dot = current[1:] if current.startswith(".") else current
        action = {
            "force_lowercase": "lowercase",
            "force_uppercase": "uppercase",
            "strip_last": "strip",
            "append_extension": "append",
        }.get(self.action, self.action)
        if action == "replace":
            old_extension = self._normalized_extension(self.old_extension)
            if (
                self.old_extension is not None
                and current_without_dot.casefold() != old_extension.casefold()
            ):
                return name
            replacement = self._normalized_extension(
                self.new_extension or self.extension
            )
            return f"{stem}.{replacement}" if replacement else stem
        if action == "lowercase":
            return f"{stem}.{current_without_dot.lower()}" if current else name
        if action == "uppercase":
            return f"{stem}.{current_without_dot.upper()}" if current else name
        if action == "strip":
            return stem if current else name
        extension = self._normalized_extension(self.extension or self.new_extension)
        if not extension:
            raise ValueError("An extension is required for the append action")
        return f"{name}.{extension}"


class InsertAffixRule(RenameRule):
    kind: Literal["insert_affix"] = "insert_affix"
    action: Literal["prefix", "suffix", "insert"]
    text: str
    index: int = 0

    def apply(
        self,
        name: str,
        *,
        path: Path | None = None,
        num: int = 1,
        is_directory: bool | None = None,
    ) -> str:
        stem, extension = _split_name(
            name, path=path, is_directory=is_directory
        )
        if self.action == "prefix":
            changed = self.text + stem
        elif self.action == "suffix":
            changed = stem + self.text
        else:
            index = self.index if self.index >= 0 else max(0, len(stem) + self.index)
            index = min(index, len(stem))
            changed = stem[:index] + self.text + stem[index:]
        return _join_name(changed, extension)


class StripTrimRule(RenameRule):
    kind: Literal["strip_trim"] = "strip_trim"
    action: Literal[
        "remove_first", "remove_last", "strip_leading", "strip_trailing", "collapse",
    ]
    count: int = Field(default=1, ge=0)

    def apply(
        self,
        name: str,
        *,
        path: Path | None = None,
        num: int = 1,
        is_directory: bool | None = None,
    ) -> str:
        stem, extension = _split_name(
            name, path=path, is_directory=is_directory
        )
        if self.action == "remove_first":
            changed = stem[self.count:]
        elif self.action == "remove_last":
            changed = stem[:-self.count] if self.count else stem
        elif self.action == "strip_leading":
            changed = stem.lstrip()
        elif self.action == "strip_trailing":
            changed = stem.rstrip()
        else:
            changed = re.sub(r"[ _]{2,}", "_", stem)
        return _join_name(changed, extension)


def _words(value: str) -> list[str]:
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value)
    value = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", value)
    return re.findall(r"[A-Za-z0-9]+", value)


class CaseRule(RenameRule):
    kind: Literal["case"] = "case"
    mode: Literal[
        "lowercase", "UPPERCASE", "Title Case", "snake_case", "kebab-case", "camelCase",
    ]

    def apply(
        self,
        name: str,
        *,
        path: Path | None = None,
        num: int = 1,
        is_directory: bool | None = None,
    ) -> str:
        stem, extension = _split_name(
            name, path=path, is_directory=is_directory
        )
        if self.mode == "lowercase":
            changed = stem.lower()
        elif self.mode == "UPPERCASE":
            changed = stem.upper()
        elif self.mode == "Title Case":
            changed = " ".join(word.capitalize() for word in _words(stem))
        elif self.mode == "snake_case":
            changed = "_".join(word.lower() for word in _words(stem))
        elif self.mode == "kebab-case":
            changed = "-".join(word.lower() for word in _words(stem))
        else:
            words = [word.lower() for word in _words(stem)]
            changed = ""
            if words:
                changed = words[0] + "".join(word.capitalize() for word in words[1:])
        return _join_name(changed, extension)


class SequenceRule(RenameRule):
    kind: Literal["sequence"] = "sequence"
    start: int = 1
    step: int = 1
    padding: int = Field(default=0, ge=0, le=20)
    position: Literal["prefix", "suffix", "token"] = "prefix"
    sort_order: Literal["name", "modified", "size"] = "name"
    token: str = "{num}"

    def apply(
        self,
        name: str,
        *,
        path: Path | None = None,
        num: int = 1,
        is_directory: bool | None = None,
    ) -> str:
        number = f"{num:0{self.padding}d}" if self.padding else str(num)
        stem, extension = _split_name(
            name, path=path, is_directory=is_directory
        )
        if self.position == "prefix":
            changed = number + stem
        elif self.position == "suffix":
            changed = stem + number
        else:
            changed = stem.replace(self.token, number)
        return _join_name(changed, extension)


class TokenTemplateRule(RenameRule):
    kind: Literal["token_template"] = "token_template"
    template: str

    def apply(
        self,
        name: str,
        *,
        path: Path | None = None,
        num: int = 1,
        is_directory: bool | None = None,
    ) -> str:
        source = path if path is not None else Path(name)
        return resolve_template(
            source,
            self.template,
            num=num,
            name=name,
            is_directory=is_directory,
        )


Rule = Union[
    FindReplaceRule,
    ExtensionRule,
    InsertAffixRule,
    StripTrimRule,
    CaseRule,
    SequenceRule,
    TokenTemplateRule,
]

_RULE_TYPES: dict[str, type[RenameRule]] = {
    "find_replace": FindReplaceRule,
    "extension": ExtensionRule,
    "insert_affix": InsertAffixRule,
    "strip_trim": StripTrimRule,
    "case": CaseRule,
    "sequence": SequenceRule,
    "token_template": TokenTemplateRule,
}


def serialize_rule(rule: Rule) -> dict[str, object]:
    """Return a JSON-compatible dictionary with a stable rule discriminator."""
    return rule.model_dump(mode="json")


def deserialize_rule(data: dict[str, object]) -> Rule:
    """Reconstruct a rule previously returned by :func:`serialize_rule`."""
    kind = data.get("kind")
    try:
        rule_type = _RULE_TYPES[str(kind)]
    except KeyError as error:
        raise ValueError(f"Unknown rule kind: {kind}") from error
    return rule_type.model_validate(data)  # type: ignore[return-value]


def _sequence_rank(paths: Sequence[Path], rule: SequenceRule) -> dict[Path, int]:
    def sort_key(path: Path) -> tuple[object, ...]:
        if rule.sort_order == "modified":
            try:
                return (path.stat().st_mtime, path.name.casefold(), str(path))
            except OSError:
                return (0.0, path.name.casefold(), str(path))
        if rule.sort_order == "size":
            try:
                return (path.stat().st_size, path.name.casefold(), str(path))
            except OSError:
                return (0, path.name.casefold(), str(path))
        return (path.name.casefold(), str(path))

    ordered = sorted(paths, key=sort_key)
    return {
        path: rule.start + index * rule.step
        for index, path in enumerate(ordered)
    }


def apply_rules_to_paths(paths: Sequence[Path], rules: Sequence[Rule]) -> list[Path]:
    """Apply a rule pipeline to paths while preserving input row order."""
    results: list[Path] = []
    sequence_numbers = {
        id(rule): _sequence_rank(paths, rule)
        for rule in rules
        if isinstance(rule, SequenceRule)
    }
    for source in paths:
        name = source.name
        is_directory = source.is_dir()
        for rule in rules:
            number = (
                sequence_numbers[id(rule)].get(source, rule.start)
                if isinstance(rule, SequenceRule)
                else 1
            )
            name = rule.apply(
                name,
                path=source,
                num=number,
                is_directory=is_directory,
            )
        results.append(source.with_name(name))
    return results