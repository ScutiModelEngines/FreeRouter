"""The combos on the server and what each may hold."""

CHAT_COMBOS = {"light", "standard", "heavy", "extreme", "chats"}  # chats: models that answered without calling a tool
PREFIX = "combo/"  # saved combo names are PREFIX + the short name used in the CSV
COMBOS = ["light", "standard", "heavy", "extreme", "chats", "video", "embeddings", "image", "music"]
# The server rejects a combo name on these endpoints, so none is built; a CSV row that names one is skipped.
NO_COMBO = {"rerank", "transcription", "speech"}
KINDS = ["chat", "audio", "embedding", "rerank", "image", "video", "music"]  # moderation gets no combo
