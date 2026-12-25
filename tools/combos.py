"""Test the models of OmniRoute or FreeLLMAPI and build their combos.

Usage: uv run --no-project tools/combos.py omniroute|freellmapi [COMMAND]. Without a command it lists them.
"""
import sys

from provider_models.freellmapi import commands as freellmapi
from provider_models.omniroute import commands as omniroute

PROVIDERS = {"omniroute": omniroute, "freellmapi": freellmapi}


def main(arguments: list[str]) -> None:
    provider = PROVIDERS.get(arguments[0]) if arguments else None
    if provider is None:
        sys.exit(__doc__)
    command = provider.COMMANDS.get(arguments[1]) if len(arguments) > 1 else None
    if command is None:
        sys.exit(provider.__doc__)
    try:
        command(*arguments[2:3])
    except (OSError, RuntimeError, ValueError, KeyError, EOFError) as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main(sys.argv[1:])
