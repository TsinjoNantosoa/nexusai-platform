import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class ModerationDecision:
    allowed: bool
    code: str | None = None


class LocalModeration:
    def check(self, content: str) -> ModerationDecision:
        if any(
            unicodedata.category(character).startswith("C")
            and character not in "\n\r\t"
            for character in content
        ):
            return ModerationDecision(False, "content_control_character")
        lowered = content.casefold()
        if "<script" in lowered or "javascript:" in lowered:
            return ModerationDecision(False, "content_rejected")
        return ModerationDecision(True)
