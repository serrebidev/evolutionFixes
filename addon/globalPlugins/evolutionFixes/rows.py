"""How a row of Evolution's message list is read; no NVDA imports, so it is tested on its own."""

_SPOKEN_COLUMNS = ("From", "Subject", "Date")
_READ_COLUMNS = ("Status", *_SPOKEN_COLUMNS)


def _displayName(sender: str) -> str:
	"""'Google <no-reply@accounts.google.com>' as 'Google'; a bare address stays as it is."""
	name, sep, _rest = sender.partition(" <")
	return name.strip().strip('"') if sep and name.strip() else sender


def rowText(texts: dict[str, str]) -> str:
	parts = ["unread"] if texts.get("Status") == "Unseen" else []
	if texts.get("From"):
		texts = {**texts, "From": _displayName(texts["From"])}
	parts += [texts[h] for h in _SPOKEN_COLUMNS if texts.get(h)]
	return ", ".join(parts)
