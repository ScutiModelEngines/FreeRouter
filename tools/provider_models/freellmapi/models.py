"""What a row of the server's model list is called."""


def request_name(model: dict) -> str:
    return model.get("qualifiedModelId") or model["modelId"]


def source_of(model: dict) -> str:
    """A platform, or for a custom provider its key label (the gateway host)."""
    return model["keyLabel"] if model["platform"] == "custom" else model["platform"]
