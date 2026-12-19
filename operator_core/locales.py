"""English-first command parsing with optional localized aliases."""


def _has_assamese_script(text):
    return any(0x0980<=ord(char)<=0x09FF for char in text)


def command_alias(text):
    # ASCII commands and Unicode payloads not using localized prefixes remain intact.
    if text and 0x0980<=ord(text[0])<=0x09FF:
        from .locale_as import command_alias as local
        return local(text)
    from .english import english_alias
    return english_alias(text) or text


def arithmetic_alias(text):
    if _has_assamese_script(text):
        from .locale_as import arithmetic_alias as local
        return local(text)
    return text


def draft_alias(text):
    if text and 0x0980<=ord(text[0])<=0x09FF:
        from .locale_as import DRAFT_ALIASES
        return DRAFT_ALIASES.get(text,text)
    return text
