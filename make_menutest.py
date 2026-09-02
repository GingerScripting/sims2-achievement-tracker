#!/usr/bin/env python3
"""Build MenuMapTest.package — a 3-entry object that settles the pie-menu
label/action mapping definitively.

Three menu entries, unmistakable names, each running a tree that announces
ITS OWN identity. One click each tells us exactly how the game pairs a
TTAs label with a TTAB action:

  click "AAA First"  -> if it says "ran AAA" the mapping is correct
                        if it says "ran BBB" actions are +1 from labels
                        if it says "ran CCC" they are +2, etc.

Deliberately tiny: no inventory ops, no loops, no semiglobals in play.
"""

import os
import struct
import sys
from pathlib import Path

PARSER_DIR = os.environ.get('SIMS2PARSER_DIR',
                            str(Path.home() / 'Documents' / 'sims_2_project'))
sys.path.insert(0, PARSER_DIR)

import s2parser
from s2object import (
    RET_TRUE, RET_ERROR, OP_DIALOG, EXPR_EQ, OWNER_LITERAL,
    TYPE_BHAV, TYPE_CTSS, TYPE_GLOB, TYPE_NREF, TYPE_OBJD, TYPE_OBJF,
    TYPE_SLOT, TYPE_STR, TYPE_TTAB, TYPE_TTAS,
    instr, expr, dialog_ops, bhav, str_resource, ttab,
    ttab_entry_template, patch_objd,
)
from s2writer import Resource, write_package, read_all_resources

PROJECT = Path(__file__).parent
DONOR = PROJECT / 'donors' / 'Christianlov_CounterfeitCollegeDiploma.package'
SB_DONOR = PROJECT / 'donors' / 'Sim Blender.package'
OUTPUT = PROJECT / 'MenuMapTest.package'

GROUP = 0x7FB3C0FF
GUID = 0xB3CCA7EE
T_INIT, T_MAIN, T_GUARD = 0x1000, 0x1001, 0x1004
T_A, T_B, T_C = 0x1010, 0x1011, 0x1012

# Variant knob: how the TTAs index is stored in each TTAB entry.
#   0 = store the label's own index      (naive)
#   1 = store label index - 1            (what the tracker ships today)
OFFSET = int(os.environ.get('MENUTEST_OFFSET', '0'))
USE_GUARD = os.environ.get('MENUTEST_GUARD', '1') == '1'


def main():
    donor = {(r.type_id, r.instance_id): r for r in read_all_resources(DONOR)}
    sb_ttab = next(r.data for r in read_all_resources(SB_DONOR)
                   if r.type_name == 'TTAB')
    template = ttab_entry_template(sb_ttab)

    resources = []

    def add(type_id, instance, data):
        resources.append(Resource(type_id, GROUP, instance, data))

    def d(type_id, instance):
        return donor[(type_id, instance)]

    # Slots 0-9 reserved for the painting semiglobal pie entries.
    ttas = ['View', 'View Diploma', 'Take Diploma', '', '', '', '', '', '', '']
    dialogs = []

    tags = [('AAA', T_A), ('BBB', T_B), ('CCC', T_C)]
    trees = {}
    for tag, tree_id in tags:
        msg = len(dialogs)
        dialogs.append(f'You clicked a menu entry and the tree that RAN '
                       f'was: {tag}')
        add(TYPE_BHAV, tree_id, bhav(f'Interaction - {tag}', [
            instr(OP_DIALOG, RET_TRUE, RET_TRUE, dialog_ops(msg))
        ], argc=1))
        trees[tag] = tree_id

    labels = [f'{tag} entry' for tag, _ in tags]
    label_base = len(ttas)
    ttas += labels

    # a dedicated marker label + tree for the sacrificial slots
    marker_msg = len(dialogs)
    dialogs.append('(header/sacrifice row - ignore)')
    marker_idx = len(ttas)
    ttas.append('- ignore this row -')
    add(TYPE_BHAV, 0x10FF, bhav('Interaction - MARK', [
        instr(OP_DIALOG, RET_TRUE, RET_TRUE, dialog_ops(marker_msg))], argc=1))

    entries = []
    if os.environ.get('MENUTEST_MODE', 'raw') == 'shifted':
        # Clicking the item at display-position p runs entry[p-1]'s action
        # while showing entry[p]'s label, AND the physically-last entry
        # blanks when clicked. So: a header entry absorbs position 0, each
        # real action sits one entry before its label, and a trailing
        # sacrificial entry keeps the last real label off the final slot.
        rows = [
            (trees['AAA'], marker_idx),       # header; action feeds 'AAA'
            (trees['BBB'], label_base + 0),   # label 'AAA', action feeds 'BBB'
            (trees['CCC'], label_base + 1),   # label 'BBB', action feeds 'CCC'
            (0x10FF,       label_base + 2),   # label 'CCC', action -> marker
            (0x10FF,       marker_idx),       # trailing sacrifice
        ]
        for act, lbl in rows:
            entries.append((act, T_GUARD if USE_GUARD else 0, lbl))
    else:
        for i, (tag, tree_id) in enumerate(tags):
            entries.append((tree_id, T_GUARD if USE_GUARD else 0,
                            label_base + i - OFFSET))

    add(TYPE_BHAV, T_GUARD, bhav('Guard - Always', [
        expr(1, 1, EXPR_EQ, OWNER_LITERAL, OWNER_LITERAL,
             t=RET_TRUE, f=RET_TRUE)
    ], argc=1))

    donor_init = d(TYPE_BHAV, 0x1000).data
    first = bytearray(donor_init[76:76 + 23])
    struct.pack_into('<H', first, 2, RET_TRUE)
    add(TYPE_BHAV, T_INIT, bhav('Function - Init', [bytes(first)]))
    add(TYPE_BHAV, T_MAIN, d(TYPE_BHAV, 0x1001).data)

    add(TYPE_TTAB, 1, ttab(template, entries))
    add(TYPE_TTAS, 1, str_resource('Pie Menu Strings', ttas))
    add(TYPE_STR, 0x12D, str_resource('Dialog prim string set', dialogs))
    add(TYPE_STR, 0x85, d(TYPE_STR, 0x85).data)
    add(TYPE_CTSS, 0x7D0, str_resource('', [
        'Menu Map Test',
        'Diagnostic: three entries that report which tree actually ran.']))
    add(TYPE_GLOB, 1, d(TYPE_GLOB, 1).data)
    add(TYPE_SLOT, 0x80, d(TYPE_SLOT, 0x80).data)
    add(0x856DDBAC, 5, d(0x856DDBAC, 5).data)
    add(TYPE_OBJF, 0x41A7, d(TYPE_OBJF, 0x41A7).data)
    add(TYPE_NREF, 0x41A7, b'REBECCAMENUMAPTEST')
    add(TYPE_OBJD, 0x41A7, patch_objd(
        d(TYPE_OBJD, 0x41A7).data, filename='Menu Map Test by Rebecca',
        guid=GUID, attr_count=0, price=0))

    write_package(OUTPUT, resources)
    print(f'wrote {OUTPUT.name} (OFFSET={OFFSET}, guard='
          f'{"tree" if USE_GUARD else "0"}): {len(resources)} resources')
    for tree, guard, field in entries:
        lbl = ttas[field] if field < len(ttas) else '?'
        print(f'  entry: action={tree:#06x} guard={guard:#06x} '
              f'field={field} label={lbl!r}')

    for r in read_all_resources(OUTPUT):
        if r.type_name == 'BHAV':
            s2parser.parse_bhav(r.data)
    print('  lint OK')


if __name__ == '__main__':
    main()
