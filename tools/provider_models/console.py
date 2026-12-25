def confirm(question: str) -> bool:
    return input(f"{question} [y/N] ").strip().lower() == "y"
