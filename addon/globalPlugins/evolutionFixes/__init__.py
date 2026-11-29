"""Evolution's message list (its ETable/ETree, not a GtkTreeView) for Linda.

Two gaps in Linda for that list:
- The list never carries the focused state (the canvas around it holds the keyboard), so Linda drops
  every object:active-descendant-changed it sends as stale, and arrowing says nothing.
- It has no toolkit=gtk attribute, so Linda reads only the one cell the cursor is in, not the row.
- Its cells have no TableCell interface, so Linda cannot find their row and reads them as empty; the
  list's Table interface gives the row and column from the cell's index instead.
- Its rows never carry the selected state, so every one was read as "not selected".

A row is read bluntly: "unread" when it is, then sender name, subject, date. Every answer that does
not change while the list is open is kept, since each question to Evolution is a round trip over the
accessibility bus and it answers slowly while it syncs.
"""

import globalPluginHandler
from logHandler import log
from linuxPlatform.atspi import handler
from linuxPlatform.atspi.client import Node, NodeGone
import NVDAObjects.AtSpi as atspiObjects
from linuxPlatform.atspi import client as atspiClient
from linuxPlatform.atspi.client import Atspi, call
from controlTypes import State

from .rows import _READ_COLUMNS, rowText

_EVOLUTION = "evolution"
_pidNames: dict[int, str] = {}
#: Whether a node is Evolution's list, by node key. Table nodes live as long as the folder view.
_listCache: dict[object, bool] = {}
#: Per list: the column index of each header that is read.
_columnCache: dict[object, dict[str, int]] = {}
_CACHE_LIMIT = 512


def _isEvolution(node: Node) -> bool:
	try:
		pid = handler.processIDOf(node)
	except Exception:
		return False
	name = _pidNames.get(pid)
	if name is None:
		try:
			with open(f"/proc/{pid}/comm") as f:
				name = f.read().strip()
		except OSError:
			name = ""
		_pidNames[pid] = name
	return name == _EVOLUTION


def isEvolutionList(node: Node) -> bool:
	"""Evolution's own e-table list: a table or tree table that manages its rows but, unlike a GTK 3
	tree view, names no toolkit."""
	known = _listCache.get(node.key)
	if known is not None:
		return known
	c = handler.client()
	try:
		result = (
			c.role(node) in ("table", "tree table")
			and _isEvolution(node)
			and "manages-descendants" in c.states(node)
			and "toolkit" not in c.attributes(node)
			and "Table" in c.interfaces(node)
		)
	except NodeGone:
		return False
	if len(_listCache) >= _CACHE_LIMIT:
		_listCache.clear()
	_listCache[node.key] = result
	return result


def _columns(table: Node) -> dict[str, int]:
	# shortcut: a column moved or added while the list is open is not seen until Linda restarts or the
	# folder view is rebuilt; ask again per key if that turns out to matter.
	columns = _columnCache.get(table.key)
	if columns is None:
		c = handler.client()
		_rows, count = c.tableSize(table)
		columns = {}
		for column in range(count):
			header = c.columnHeader(table, column)
			if header in _READ_COLUMNS and header not in columns:
				columns[header] = column
		if len(_columnCache) >= _CACHE_LIMIT:
			_columnCache.clear()
		_columnCache[table.key] = columns
	return columns


def _patch(module, name, makeWrapper):
	original = getattr(module, name)
	if getattr(original, "_evolutionFixes", False):
		return None
	wrapper = makeWrapper(original)
	wrapper._evolutionFixes = True
	setattr(module, name, wrapper)
	return original


def _wrapFocusCandidate(original):
	def _focusCandidate(event):
		node = original(event)
		if node is not None or event[0] != "object:active-descendant-changed":
			return node
		source, anyData = event[1], event[4]
		if isinstance(anyData, Node) and isEvolutionList(source):
			# The list's row cursor moved; it is the focus even though the list says it is not focused.
			return anyData
		return None

	return _focusCandidate


def _wrapRowTableColumns(original):
	def _gtkRowTableColumns(node, tableRole, states):
		columns = original(node, tableRole, states)
		if columns is not None or not isEvolutionList(node):
			return columns
		try:
			_rows, columns = handler.client().tableSize(node)
		except NodeGone:
			return None
		return columns if columns <= atspiObjects.GTK_ROW_TABLE_COLUMN_LIMIT else None

	return _gtkRowTableColumns


def _wrapCellPosition(original):
	def cellPosition(self, node):
		if "TableCell" in self.interfaces(node):
			return original(self, node)
		table = self.parent(node)
		if table is None or not isEvolutionList(table):
			return original(self, node)
		index = self.indexInParent(node)
		return (
			call(table, Atspi.Table.get_row_at_index, index),
			call(table, Atspi.Table.get_column_at_index, index),
		)

	return cellPosition


class EvolutionRow(atspiObjects.TableRowItem):
	def _get_name(self) -> str:
		# Bluntly: the attachment and flag columns carry their own column name as text whether set or
		# not, so they say nothing, and the status column only matters when the message is unread.
		c = handler.client()
		table = self.atspiParentNode
		try:
			columns = _columns(table)
			if not columns:
				return super().name
			row, _column = c.cellPosition(self.node)
			texts = {}
			for header, column in columns.items():
				cell = c.cellAt(table, row, column)
				texts[header] = c.name(cell) if cell is not None else ""
		except NodeGone:
			return ""
		return rowText(texts)

	def _get_states(self):
		states = super().states
		# The row the cursor is on is the selection; Evolution never says so.
		states.discard(State.SELECTABLE)
		return states


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	def __init__(self):
		super().__init__()
		self._originals = []
		for module, name, wrap in (
			(handler, "_focusCandidate", _wrapFocusCandidate),
			(atspiObjects, "_gtkRowTableColumns", _wrapRowTableColumns),
			(atspiClient.Client, "cellPosition", _wrapCellPosition),
		):
			try:
				original = _patch(module, name, wrap)
				if original is not None:
					self._originals.append((module, name, original))
			except Exception:
				log.error(f"evolutionFixes: could not patch {name}", exc_info=True)

	def chooseNVDAObjectOverlayClasses(self, obj, clsList):
		if atspiObjects.TableRowItem in clsList:
			table = getattr(obj, "atspiParentNode", None)
			if table is not None and isEvolutionList(table):
				clsList.insert(0, EvolutionRow)

	def terminate(self):
		for module, name, original in self._originals:
			setattr(module, name, original)
		super().terminate()
