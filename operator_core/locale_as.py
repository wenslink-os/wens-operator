"""Optional Assamese command lexicon. Unicode escapes keep source presentation English-first.

These mappings are deterministic aliases, not a translation model.
"""
EXACT_COMMANDS = {
    '\u09ab\u09be\u0987\u09b2 \u09a6\u09c7\u0996\u09c1\u09f1\u09be\u0993\u0995': 'list files',
    '\u09b8\u09ae\u09cd\u09aa\u09be\u09a6\u0995 \u0996\u09cb\u09b2\u0995': 'open editor',
    '\u0997\u09a3\u0995\u09af\u09a8\u09cd\u09a4\u09cd\u09f0 \u0996\u09cb\u09b2\u0995': 'open calculator',
    '\u09aa\u09c7\u0987\u09a3\u09cd\u099f \u0996\u09cb\u09b2\u0995': 'open paint',
    '\u0995\u09f0\u09cd\u09ae\u0995\u09cd\u09b7\u09c7\u09a4\u09cd\u09f0 \u0996\u09cb\u09b2\u0995': 'open workspace',
    '\u0996\u09cb\u09b2\u09be \u098f\u09aa\u09b8\u09ae\u09c2\u09b9 \u09a6\u09c7\u0996\u09c1\u09f1\u09be\u0993\u0995': 'list apps',
}

PREFIX_COMMANDS = {
    '\u099f\u09cb\u0995\u09be': 'note',
    '\u09aa\u09f0\u09c0\u0995\u09cd\u09b7\u09be': 'check',
    '\u0996\u09cb\u09b2\u0995': 'open',
    '\u09aa\u09c3\u09b7\u09cd\u09a0\u09be \u09aa\u09f0\u09c0\u0995\u09cd\u09b7\u09be \u0995\u09f0\u0995': 'verify page',
    '\u09ab\u09be\u0987\u09b2 \u0995\u09aa\u09bf \u0995\u09f0\u0995': 'copy file',
    '\u09ab\u09be\u0987\u09b2 \u09ac\u09bf\u099a\u09be\u09f0\u0995': 'find files',
    '\u09b2\u09bf\u0996\u09a8\u09c0 \u09ac\u09bf\u099a\u09be\u09f0\u0995': 'search text',
}

DRAFT_ALIASES = {
    '\u09ae\u09cb\u09f0 \u09ab\u09be\u0987\u09b2\u09b8\u09ae\u09c2\u09b9 \u09a6\u09c7\u0996\u09c1\u09f1\u09be\u0993\u0995': 'list files',
    '\u0996\u09cb\u09b2\u09be \u098f\u09aa\u09b8\u09ae\u09c2\u09b9 \u09a6\u09c7\u0996\u09c1\u09f1\u09be\u0993\u0995': 'list apps',
}

ARITHMETIC_OPERATORS = {
    '\u09af\u09cb\u0997': '+',
    '\u09ac\u09bf\u09af\u09bc\u09cb\u0997': '-',
    '\u09aa\u09c2\u09f0\u09a3': '*',
    '\u09b9\u09f0\u09a3': '/',
}

NUMBER_WORDS = {
    '\u09b6\u09c2\u09a8\u09cd\u09af': '0',
    '\u098f\u0995': '1',
    '\u09a6\u09c1\u0987': '2',
    '\u09a4\u09bf\u09a8\u09bf': '3',
    '\u099a\u09be\u09f0\u09bf': '4',
    '\u09aa\u09be\u0981\u099a': '5',
    '\u099b\u09af\u09bc': '6',
    '\u099b\u09df': '6',
    '\u09b8\u09be\u09a4': '7',
    '\u0986\u09a0': '8',
    '\u09a8': '9',
    '\u09a8\u09af\u09bc': '9',
    '\u09a8\u09df': '9',
}

def command_alias(text):
    if text in EXACT_COMMANDS:
        return EXACT_COMMANDS[text]
    for source, target in PREFIX_COMMANDS.items():
        if text.startswith(source) and len(text)>len(source) and text[len(source)].isspace():
            return target+text[len(source):]
    return text


def arithmetic_alias(text):
    text=text.translate({0x09E6+i:ord(str(i)) for i in range(10)})
    prefix=PREFIX_CALCULATE+" "
    if text.startswith(prefix):
        text="calculate "+text[len(prefix):]
    for word,symbol in ARITHMETIC_OPERATORS.items():
        text=text.replace(" "+word+" ",symbol)
    return text

PREFIX_CALCULATE = '\u09b9\u09bf\u099a\u09be\u09aa \u0995\u09f0\u0995'
