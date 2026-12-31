"""The refusal sentences the app and the format package define, collected from their source: every text a module
appends to its problems, gives to the input reader's fail, puts into a HandoverRefused or returns as the problem of
a check, and every message constant a HandoverRefused carries. A placeholder of a formatted text becomes "…"."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ("ledger_rows", "vouchers", "reading", "building", "handover_rules", "settings", "delivery")
# The functions whose returned texts are problems: (module, function).
RETURNING = {
	("kanzleibote/ledger_rows.py", "ledger_number"),
	("kanzleibote/reading.py", "_not_turnable"),
	("kanzleibote/reading.py", "_cancelled"),
	("kanzleibote/building.py", "in_regular"),
	("kanzleibote/building.py", "reversed_before"),
	("kanzleibote/delivery.py", "guard_for_build"),
	("format/kanzleibote_format/schema.py", "problems"),
}


def files() -> list[Path]:
	return [ROOT / "kanzleibote" / f"{name}.py" for name in APP] + sorted(
		(ROOT / "format" / "kanzleibote_format").glob("*.py")
	)


def _text(node) -> str | None:
	if isinstance(node, ast.Constant) and isinstance(node.value, str):
		return node.value
	if isinstance(node, ast.JoinedStr):
		return "".join(part.value if isinstance(part, ast.Constant) else "…" for part in node.values)
	if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
		left, right = _text(node.left), _text(node.right)
		return left + right if left is not None and right is not None else None
	return None


def _message(node) -> str | None:
	"""messages.NAME, also messages.NAME.format(...), as "messages.NAME"."""
	if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format":
		node = node.func.value
	if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "messages":
		return f"messages.{node.attr}"
	return None


def _constants(tree) -> dict[str, str]:
	"""The texts a module assigns to a name at its top level."""
	found = {}
	for node in tree.body:
		if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
			text = _text(node.value)
			if text:
				found[node.targets[0].id] = text
	return found


def _text_of(node, constants: dict[str, str]) -> str | None:
	if (
		isinstance(node, ast.Call)
		and isinstance(node.func, ast.Attribute)
		and node.func.attr == "format"
		and isinstance(node.func.value, ast.Name)
	):
		return constants.get(node.func.value.id)
	if isinstance(node, ast.Name):
		return constants.get(node.id)
	return _text(node) or _message(node)


def collect() -> set[str]:
	found: set[str] = set()
	for path in files():
		relative = path.relative_to(ROOT).as_posix()
		tree = ast.parse(path.read_text(encoding="utf-8"))
		constants = _constants(tree)

		for function in ast.walk(tree):
			if isinstance(function, ast.FunctionDef) and (relative, function.name) in RETURNING:
				for node in ast.walk(function):
					if isinstance(node, ast.Return) and node.value is not None:
						values = (
							node.value.elts if isinstance(node.value, ast.Tuple | ast.List) else [node.value]
						)
						for value in values:
							if isinstance(value, ast.ListComp):
								value = value.elt
							text = _text_of(value, constants)
							if text:
								found.add(text)
		for node in ast.walk(tree):
			if isinstance(node, ast.ListComp) and _message(node.elt):
				found.add(_message(node.elt))
			if not isinstance(node, ast.Call):
				continue
			arguments = []
			if isinstance(node.func, ast.Attribute):
				owner = node.func.value
				if node.func.attr == "append" and isinstance(owner, ast.Name) and owner.id == "problems":
					arguments = node.args[:1]
				elif node.func.attr == "fail" and len(node.args) >= 2:
					arguments = node.args[1:2]
			elif isinstance(node.func, ast.Name) and node.func.id == "HandoverRefused" and node.args:
				first = node.args[0]
				arguments = first.elts if isinstance(first, ast.List) else []
			elif isinstance(node.func, ast.Name) and node.func.id == "failed" and len(node.args) >= 2:
				arguments = node.args[1:2]
			for argument in arguments:
				text = _text_of(argument, constants)
				if text:
					found.add(text)
	return found
