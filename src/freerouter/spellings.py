"""One spelling for each model: undoes how providers decorate its name."""
import re

# Makers that providers put before the model's own name, with or without a dash: openaigpt-6, nvidia-nemotron-3.
_MAKERS = {
    "openai": r"gpt|o\d", "google": "gemini|gemma", "nvidia": "nemotron", "anthropic": "claude", "moonshotai": "kimi",
    "z-ai|zai-org|zai|zhipuai": "glm", "xiaomi": "mimo", "baidu": "ernie", "meta-llama|meta": "llama|muse",
    "mistralai": "(?:mis|minis|magis|devs|codes)tral", "bytedance": "seed", "cohere": "command",
}
# Applied to a slug in this order.
_RULES = (
    (re.compile(r"(?<=.)(?:-?free)+$"), ""),  # ...-0731free
    (re.compile(r"^free(?=(?:gemma|glm|intellect|flint|qwen|deepseek|kimi|minimax|mimo|gpt)-?\w)"), ""),
    (re.compile(r"^0g-"), ""),  # the 0G network hosts models of other makers
    (re.compile(r"^([a-z]{3,})-?\1(?=[-\d])"), r"\1"),  # deepseekdeepseek-v4-flash
    *((re.compile(rf"^(?:{maker})-?(?={family})"), "") for maker, family in _MAKERS.items()),
    (re.compile(r"(?<!\d)(\d)p(\d)(?!\d)"), r"\1-\2"),  # v4p1
    (re.compile(r"^(qwen|lfm|moondream)-(?=\d(?:-|$))"), r"\1"),  # qwen-3-8-27b
    (re.compile(r"^(gemma|glm)(?=\d(?:-|$))"), r"\1-"),  # gemma4-31b
    (re.compile(r"^(deepseek-.+)-(?:20)?2\d(\d{4})$"), r"\1-\2"),  # DeepSeek names a release by month and day: 261214
)
_SAME = {
    "mimo-v26-flash": "mimo-v2-6-flash", "solar-pro4": "solar-pro-4",
    "nemotron-lightning-3-5-30b-a3b": "nemotron-3-5-lightning-30b-a3b",
    "gemini-omni-1-2-flash": "gemini-omni-flash-1-2",
}


def plain_slug(slug: str) -> str:
    for pattern, plain in _RULES:
        slug = pattern.sub(plain, slug)
    return _SAME.get(slug, slug)
