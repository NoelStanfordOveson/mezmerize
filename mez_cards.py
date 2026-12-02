"""
mez_cards: the card logic for the mezmerize programs.

This is the middle floor. It reads, compares, and writes cards; it has no menus,
prompts, or keypresses. It imports only Python's own modules and mez_common
(the floor below), so nothing can import in a circle.
"""
import csv
import difflib
import shutil

from mez_common import BUILTIN_DECKS, csv_path

MASTER_FILE = "master.csv"
BACKUP_FILE = "master.bak"
FIELDS = ["acronym", "full_name", "description"]
MASTER_FIELDS = FIELDS + ["notes"]                                      # only master.csv keeps notes
NOTE_SEPARATOR = "|"                                                    # between notes in the notes field


# 1a. read_rows(filename)
# 1b. write_sorted(filename, rows)
# 2a. deck_file_for(label)
# 2b. version_of(card)
# 2c. find_row(rows, card)
# 2d. decks_with_version(card)
# 2e. decks_with_acronym(acronym)
# 2f. deck_notes(card)
# 2g. closest_version(card, rows)
# 2h. merge_identical(cards)
# 3. update_master(old_entry, new_entry)
# 4a. split_notes(text)
# 4b. notes_for(card)
# 4c. save_notes(card, notes)


# 1. Deck files
# # 1a. Read every row of a deck file
def read_rows(filename):
    """Read a CSV from the data folder. Return a list of row dictionaries."""
    rows = []
    with open(csv_path(filename), mode="r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        for row in reader:
            acronym = (row.get("acronym") or "").strip()
            full_name = (row.get("full_name") or "").strip()
            description = (row.get("description") or "").strip()

            extra = row.get(None)                                       # unquoted commas split the description
            if extra:
                description = ",".join([description] + extra).strip().strip('"')
                print(f"Repaired {filename} line {reader.line_num}: "
                      f"{acronym} description had unquoted commas.")

            if not acronym and not full_name and not description:
                continue                                                # skip empty rows
            rows.append({
                "acronym": acronym,
                "full_name": full_name,
                "description": description,
                "notes": (row.get("notes") or "").strip(),              # Blank in deck files
            })
    return rows

# 1b. Sort rows by acronym and save them back to the file
def write_sorted(filename, rows):
    """
    Sort rows by acronym (ignoring capitals), then write the file with its header.
    Before master.csv is written, copy it to master.bak (one step of undo).
    """
    rows.sort(key=lambda row: row["acronym"].casefold())
    if filename == MASTER_FILE:
        shutil.copy2(csv_path(MASTER_FILE), csv_path(BACKUP_FILE))      # back up master first
    with open(csv_path(filename), mode="w", encoding="utf-8", newline="") as file:
        fieldnames = MASTER_FIELDS if filename == MASTER_FILE else FIELDS
        writer = csv.DictWriter(file, fieldnames=fieldnames, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


# 2. Card identity
# 2a. Find the CSV file for a built-in deck label
def deck_file_for(label):
    """Return the file name for a built-in deck label, or None if it isn't a built-in deck."""
    for deck_label, filename in BUILTIN_DECKS:
        if deck_label == label:
            return filename
    return None

# 2b. A card's identity: its acronym, full name, and description together
def version_of(card):
    """Return the tuple that identifies this exact version of a card."""
    return (card["acronym"].casefold(), card["full_name"].casefold(), card["description"])

# 2c. Find which row in a file holds this exact version of the card
def find_row(rows, card):
    """Return the position of the first row with this exact version, or None if no row matches."""
    for position, row in enumerate(rows):
        if version_of(row) == version_of(card):
            return position
    return None

# 2d. Find every built-in deck that holds this exact version of the card
def decks_with_version(card):
    """Return (label, filename) for every built-in deck that has this exact version."""
    found = []
    for label, filename in BUILTIN_DECKS:
        if find_row(read_rows(filename), card) is not None:
            found.append((label, filename))
    return found

# 2e. Find every built-in deck that has a card with this acronym (any version)
def decks_with_acronym(acronym):
    """Return the labels of the built-in decks that have at least one card with this acronym."""
    wanted = acronym.strip().casefold()
    found = []
    for label, filename in BUILTIN_DECKS:
        if any(row["acronym"].casefold() == wanted for row in read_rows(filename)):
            found.append(label)
    return found

# 2f. Label what each deck holds, compared with this card
def deck_notes(card):
    """
    Return {label: notes} for every built-in deck.
    Each other card with this acronym counts once, as its closest match.
    """
    wanted = card["acronym"].casefold()
    name = card["full_name"].casefold()
    notes = {}
    for label, filename in BUILTIN_DECKS:
        found = []
        for row in read_rows(filename):
            if row["acronym"].casefold() != wanted:
                continue
            if version_of(row) == version_of(card):
                if label == card["deck"]:                               # the card itself isn't a match
                    continue
                note = "identical"
            elif row["full_name"].casefold() == name:
                note = "same acronym & name"
            else:
                note = "same acronym"
            if note not in found:
                found.append(note)
        notes[label] = found
    return notes

# 2g. Find the row with this card's acronym that comes closest to the card
def closest_version(card, rows):
    """
    Among the rows with this card's acronym (capitals ignored), return the one whose
    full name and description read most like the card's. Return None if no row has it.
    """
    wanted = card["acronym"].casefold()
    candidates = [row for row in rows if row["acronym"].casefold() == wanted]
    if not candidates:
        return None
    text = f"{card['full_name']} {card['description']}"

    def likeness(row):
        """Score from 0 to 1: how alike this row's text is to the card's."""
        row_text = f"{row['full_name']} {row['description']}"
        return difflib.SequenceMatcher(None, text, row_text).ratio()

    return max(candidates, key=likeness)

# 2h. Keep one copy of each exact version, with every deck that holds it
def merge_identical(cards):
    """
    Return the cards with each exact version once, in their first order.
    Each card gets "decks": the labels of every deck that holds it.
    """
    merged = {}
    for card in cards:
        key = version_of(card)
        if key in merged:
            merged[key]["decks"].append(card["deck"])
        else:
            merged[key] = dict(card, decks=[card["deck"]])
    return list(merged.values())


# 3. Update master.csv: add the new version, drop the old one only if no deck still uses it
def update_master(old_entry, new_entry):
    """Apply the version rule to master.csv after the decks have been saved."""
    master_rows = read_rows(MASTER_FILE)
    old_position = find_row(master_rows, old_entry)
    notes = master_rows[old_position]["notes"] if old_position is not None else ""

    position = find_row(master_rows, new_entry)
    if position is None:
        master_rows.append({**new_entry, "notes": notes})               # new version: add it, notes and all
    else:
        kept = master_rows[position]["notes"] or notes
        master_rows[position] = {**new_entry, "notes": kept}            # already there: take the new spelling

    if not decks_with_version(old_entry):                               # no deck uses the old version anymore
        position = find_row(master_rows, old_entry)
        if position is not None:
            master_rows.pop(position)

    write_sorted(MASTER_FILE, master_rows)


# 4. Notes: kept in master.csv only, one field per version, separated by NOTE_SEPARATOR
# 4a. Split a notes field into a list of notes
def split_notes(text):
    """Return the notes in text as a list, each trimmed, blanks dropped."""
    return [note.strip() for note in text.split(NOTE_SEPARATOR) if note.strip()]

# 4b. The notes for this card's version
def notes_for(card):
    """Return the list of notes master.csv keeps for this card's version ([] if none)."""
    master_rows = read_rows(MASTER_FILE)
    position = find_row(master_rows, card)
    if position is None:
        return []
    return split_notes(master_rows[position]["notes"])

# 4c. Save the notes for this card's version
def save_notes(card, notes):
    """Write the list of notes to this card's version in master.csv. Return False if master lacks it."""
    master_rows = read_rows(MASTER_FILE)
    position = find_row(master_rows, card)
    if position is None:
        return False
    master_rows[position]["notes"] = f" {NOTE_SEPARATOR} ".join(notes)
    write_sorted(MASTER_FILE, master_rows)
    return True
