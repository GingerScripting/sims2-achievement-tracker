#!/usr/bin/env python3
"""Generate RebeccaAchievementTracker.package — v5, neighborhood-wide storage.

Architecture (see memory: manage-inventory-format):
- Done-flags live in the NEIGHBORHOOD GLOBAL inventory as one token GUID per
  item (GUID_BASE + id); token present = done. Uses ONLY the operations the
  in-game diagnostic proved on the global inventory: add / remove / find /
  count. No bind, no token properties (bind fails on the global inventory).
- Every GUID ships with a hidden type-4 OBJD (ACR token style: no TTAB
  reference, no catalog sort flags), all in one group.
- Three wall plaques (cloned from Christianlov's diploma, Maxis mesh) are the
  UI: Achievements (63) + Import/Test interactions, Lifetime Wants (36),
  Custom LTWs (50). Toggling shows a side-screen notification.
- No token code ever runs at lot load (init is inert); toggles are
  straight-line (no loops); the test tree's cleanup loop is iteration-capped.

One package, four groups: 3 plaques + 1 token-definition group.

Usage: python3 make_tracker.py
"""

import csv
import struct
from pathlib import Path

import os
import sys

# the format libraries live in the sims2parser checkout
PARSER_DIR = os.environ.get('SIMS2PARSER_DIR',
                            str(Path.home() / 'Documents' / 'sims_2_project'))
sys.path.insert(0, PARSER_DIR)

import s2parser
from s2object import (
    RET_TRUE, RET_ERROR,
    OP_DIALOG, OP_INVENTORY,
    EXPR_EQ, EXPR_ADD, EXPR_SET,
    OWNER_LITERAL, OWNER_LOCAL,
    INV_ADD, INV_REMOVE, INV_FIND, INV_BIND, INV_GETPROP, INV_SETPROP,
    INV_COMMIT, INV_COUNT, EXPR_GT,
    TYPE_BHAV, TYPE_CTSS, TYPE_GLOB, TYPE_NREF, TYPE_OBJD, TYPE_OBJF,
    TYPE_SLOT, TYPE_STR, TYPE_TTAB, TYPE_TTAS,
    Asm, instr, expr, expr_ops, dialog_ops, inv_ops, bhav, str_resource, ttab,
    ttab_entry_template, patch_objd,
)
from s2writer import Resource, write_package, read_all_resources

PROJECT = Path(__file__).parent
PLAQUE_DONOR = PROJECT / 'donors' / 'Christianlov_CounterfeitCollegeDiploma.package'
CSV_DIR = Path.home() / 'Documents' / 'The Sims 2'
OUTPUT = PROJECT / 'RebeccaAchievementTracker.package'

# One token GUID per item: GUID_BASE + item id. Presence in the global
# inventory = done. Every GUID ships with a hidden OBJD (ACR token style).
GUID_BASE = 0xB3CCA800
SENTINEL_ID = 200  # marks "CSV pre-seed done" (its own token GUID)
TEST_ID = 199      # scratch GUID for the Test Token Store diagnostic

ANCHOR_ID = 200    # anchor token: marks the sim who carries all tracker state
DIAG_MODE = False

PLAQUES = [  # (key, group, guid, catalog name)
    ('ach', 0x7FB3C001, 0xB3CCA701, 'Achievement Tracker'),
    ('ltw', 0x7FB3C002, 0xB3CCA703, 'Lifetime Wants Tracker'),
    ('custom', 0x7FB3C003, 0xB3CCA704, 'Custom Wants Tracker'),
]
TOKEN_GROUP = 0x7FB3C004

T_INIT, T_MAIN, T_VIEW, T_ABOUT, T_GUARD = 0x1000, 0x1001, 0x1002, 0x1003, 0x1004
T_IMPORT, T_TEST, T_AINFO, T_MARK = 0x1005, 0x1006, 0x1007, 0x1008
T_TOGGLE_BASE = 0x1010


def shifted_ttab_entries(menu_items, mark_tree, header_idx, trailing_idx):
    """Lay out TTAB entries for the game's observed pie-menu quirk (verified
    in-game with MenuMapTest): the item shown at display slot p executes the
    action of entry[p-1], and the physically-last entry blanks when clicked.
    So a header entry absorbs slot 0, every real action sits one entry before
    its label, and a trailing sacrifice entry keeps the last real label off
    the final slot. menu_items = [(tree_id, label_ttas_idx), ...] in order."""
    trees = [t for t, _ in menu_items]
    labels = [l for _, l in menu_items]
    m = len(menu_items)
    out = [(trees[0], 0, header_idx)]
    for i in range(1, m):
        out.append((trees[i], 0, labels[i - 1]))
    out.append((mark_tree, 0, labels[m - 1]))
    out.append((mark_tree, 0, trailing_idx))
    return out

# --------------------------------------------------------------------------
# Item data (categories keyed by exact CSV text; ids are 1-based, global)
# --------------------------------------------------------------------------

ACH_CATEGORY = {
    'Make a plantsim': 'Supernatural',
    'Make a traveler sim that has all the vacation achievements': 'Misc',
    'Run a successful beauty parlor': 'Business',
    'Business managed entirely by phone': 'Business',
    'Make a zombie': 'Supernatural',
    'Marry a zombie': 'Supernatural',
    'Make a servo': 'Supernatural',
    'Marry a servo': 'Supernatural',
    'Make a vampire family': 'Supernatural',
    'Make a werewolf': 'Supernatural',
    'Marry a werewolf': 'Supernatural',
    'Fulfill every lifetime wish': 'Lifetime Wishes',
    'Get 1,000,000 simoleons': 'Misc',
    'Max out all skills': 'Skills & Talents',
    'Get perma-platinum with a Family sim': 'Perma-Platinum',
    'Get perma-platinum with a Fortune sim': 'Perma-Platinum',
    'Get perma-platinum with a Knowledge sim': 'Perma-Platinum',
    'Get perma-platinum with a Popularity sim': 'Perma-Platinum',
    'Get perma-platinum with a Pleasure sim': 'Perma-Platinum',
    'Get perma-platinum with a Grilled Cheese sim': 'Perma-Platinum',
    'Rank 10 business': 'Business',
    'Death by disease': 'Deaths',
    'Death by drowning': 'Deaths',
    'Death by electrocution': 'Deaths',
    'Death by fire': 'Deaths',
    'Death by flies': 'Deaths',
    'Death by fright': 'Deaths',
    'Death by old age': 'Deaths',
    'Death by satellite': 'Deaths',
    'Death by starvation': 'Deaths',
    'Death by hail': 'Deaths',
    'Join the Garden Club': 'Misc',
    'Find Bigfoot': 'Supernatural',
    'Level 6 Greek House': 'College',
    'Join secret society': 'College',
    'Have a sim drop out of college': 'College',
    'Have a sim get kicked out of college from academic probation': 'College',
    'Have a litter of cats': 'Pets',
    'Have a litter of dogs': 'Pets',
    'Have a big man/woman on campus': 'College',
    'Have a maxed-out personality': 'Skills & Talents',
    'Mount 20 fish on the wall': 'Skills & Talents',
    'Make a gardener sim': 'Skills & Talents',
    'Have a terrible date': 'Misc',
    'Have a terrible vacation': 'Misc',
    'Romance two social bunnies': 'Misc',
    'Do the asylum challenge': 'Misc',
    'Have a successful bakery': 'Business',
    'Have a successful flower shop': 'Business',
    'Have a sim that is a professional painter': 'Skills & Talents',
    'Have a sim that is a professional gardener': 'Skills & Talents',
    'Play a family for five generations': 'Misc',
    'Get a sim really good at meditation': 'Skills & Talents',
    'Get a sim really good at yoga': 'Skills & Talents',
    'Get the alien abduction scholarship': 'College',
    'Have a novelist sim': 'Skills & Talents',
    'Make a custom dog or cat breed': 'Pets',
    'Make a crazy cat lady (1 woman, 7 cats)': 'Pets',
    'Make a sim family that lives off the land (no groceries)': 'Misc',
    'Achieve a lifetime wish': 'Lifetime Wishes',
    'Achieve a lifetime wish as an elder': 'Lifetime Wishes',
    'Achieve a lifetime wish as an adult': 'Lifetime Wishes',
    'Achieve a lifetime wish as a teen': 'Lifetime Wishes',
}

LTW_CATEGORY = {
    'Become Celebrity Chef': 'Careers (Base)',
    'Become Professional Party Guest': 'Careers (Base)',
    'Become General': 'Careers (Base)',
    'Become Hall of Famer': 'Careers (Base)',
    'Become Chief of Staff': 'Careers (Base)',
    'Become Mad Scientist': 'Careers (Base)',
    'Become Mayor': 'Careers (Base)',
    'Become Captain Hero': 'Careers (Base)',
    'Become Criminal Mastermind': 'Careers (Base)',
    'Become Business Tycoon': 'Careers (Base)',
    'Become Space Pirate': 'Careers (EP & Uni)',
    'Become Education Minister': 'Careers (EP & Uni)',
    'Become Game Designer': 'Careers (EP & Uni)',
    'Become Media Magnate': 'Careers (EP & Uni)',
    'Become The Law': 'Careers (EP & Uni)',
    'Become Rock God': 'Careers (EP & Uni)',
    'Graduate 3 Children from College': 'Family',
    'Have 6 Grandchildren': 'Family',
    'Marry off 6 Children': 'Family',
    'Reach Golden Anniversary': 'Family',
    'Have 20 Simultaneous Best Friends': 'Romance & Friends',
    'Have 20 Simultaneous Lovers': 'Romance & Friends',
    'WooHoo with 20 Different Sims': 'Romance & Friends',
    'Have 50 Dream Dates': 'Romance & Friends',
    'Have 50 1st Dates': 'Romance & Friends',
    'Earn §100,000': 'Wealth & Skills',
    'Max out 7 Skills': 'Wealth & Skills',
    'Own 5 Top Level Businesses': 'Wealth & Skills',
    'Eat 200 Grilled Cheese Sandwiches': 'Wealth & Skills',
    'Raise 20 Puppies or Kittens': 'Pets',
    'Have 20 Simultaneous Pet Best Friends': 'Pets',
    'Have 6 Pets Reach the Top Career Level': 'Pets',
}

UNI_LTWS = ['Become Visionary', 'Become Icon', 'Become Cult Leader',
            'Become Ecological Guru']

LAMARE_LTWS = {
    'Crafts': ['Sew 15 Items', 'Sculpt 15 Pottery Pieces', 'Make 15 Toys',
               'Create 15 Robotic Devices', 'Make 20 Flower Arrangements',
               'Restore 3 Cars', 'Perform 30 Salon Makeovers',
               'Publish Bestselling Novel', 'Paint Masterpiece',
               'Gain 6 Gold Badges'],
    'Hobbies': ['Collect All Vacation Mementos', 'Have 5 Good Vacations',
                'Achieve Ultimate Wellness', 'Become Astronomer',
                'Catch 50 Fish', 'Complete Insect Collection',
                'Max 3 Hobby Enthusiasms', 'Harvest 75 Best Produce',
                'Repair 40 Objects', 'Become Insider Member'],
    'Money': ['Earn by Street Performing', 'Earn as Personal Trainer',
              'Become Drinks Master', 'Make Money at Poker',
              'Make Money Hustling Pool', 'Earn as DJ',
              'Earn Playing Instruments', 'Black Widow', 'Perfect Mansion',
              'Self-Employed Talent'],
    'Supernatural': ['Turn Sims Into Vampires', 'Resurrect Sims as Zombies',
                     'Be 3 Supernaturals at Once', 'Surrounded by Robots',
                     'Get Abducted by Aliens', 'Witch Spellcaster',
                     'Witch Potion Seller'],
    'Social': ['Raise a Wonder Child', 'Have 10 Successful Parties',
               'Spend 40 Hours Teaching', 'Maximize and Use Influence',
               'Enemies and Bad Reputation', 'Win Fights with 15 Sims'],
    'Career & Contests': ['Job Hopper', 'Careerist Clan', 'Acclaimed Cook',
                          'Cybersport Gamer', 'Great Dancer', 'Food Critic',
                          'Reach Max Lifetime Aspiration'],
}


def load_items():
    """Return {plaque_key: [(item_id, category, name, done), ...]} with
    globally unique 1-based ids in stable order."""
    def read_csv(path):
        rows = []
        with open(path, newline='', encoding='utf-8-sig') as f:
            for row in csv.reader(f):
                if row and row[0] in ('TRUE', 'FALSE'):
                    rows.append((row[1].strip(), row[0] == 'TRUE'))
        return rows

    plaques = {'ach': [], 'ltw': [], 'custom': []}
    next_id = 1

    seen = set()
    for name, done in read_csv(CSV_DIR / 'Achievement Tracker-Table 1.csv'):
        if name in seen:
            continue  # CSV has a duplicate 'Death by disease' row
        seen.add(name)
        plaques['ach'].append((next_id, ACH_CATEGORY[name], name, done))
        next_id += 1

    for name, done in read_csv(CSV_DIR / 'Lifetime Wants-Table 1.csv'):
        plaques['ltw'].append((next_id, LTW_CATEGORY[name], name, done))
        next_id += 1
    for name in UNI_LTWS:
        plaques['ltw'].append((next_id, 'Careers (EP & Uni)', name, False))
        next_id += 1

    for cat, names in LAMARE_LTWS.items():
        for name in names:
            plaques['custom'].append((next_id, cat, name, False))
            next_id += 1

    assert next_id - 1 < SENTINEL_ID, 'item ids must stay below the sentinel'
    return plaques


# --------------------------------------------------------------------------
# BHAV builders — v7 "anchor sim": all tracker state lives as tokens in ONE
# sim's neighbor inventory (b1=03), where GUID-filtered find and save
# persistence are field-proven (Monique's bank). The anchor sim is whoever
# ran Initialize; plaques locate them by scanning hood sims for the anchor
# token, using ACR's set-to-next person-iteration pattern verbatim.
# --------------------------------------------------------------------------
# Register use: local0 = find iterator, local1 = count scratch,
# local2 = view counter, local3 = loop guard, local4 = anchor NID.

SCOPE_MY_PD = 0x12                      # my person data
NID_FIELD = 0x1F                        # person data field: neighbor id
SCAN_CAP = 2000
BOGUS_TEST_ID = 198  # registered OBJD, never added anywhere: GUID-filter probe

expr_operands = expr_ops


def item_guid(item_id: int) -> int:
    return GUID_BASE + item_id


# All inventory ops address a sim's inventory by NID held in local4
# (ACR 'Tokens - Remove From Hood' idiom: owner scope 0x19, by value).
def nid_inv(op, guid, **kw):
    return inv_ops(op, guid, inv_type=0x03,
                   owner_scope=OWNER_LOCAL, owner_id=4, **kw)


def set_to_next_nid_ops():
    """Set to Next (0x001F), enumeration 0x85 = neighbor id, target local4.
    Operand layout per ACR: [0]*5, enum, scope, 0, id. Seed local4 := 0."""
    return bytes([0, 0, 0, 0, 0, 0x85, OWNER_LOCAL, 0, 4])


def emit_my_nid(a, nxt):
    """local4 := my NID (person data 0x1F of the running sim)."""
    a.ins(0x0002, nxt, RET_ERROR,
          expr_operands(4, NID_FIELD, EXPR_SET, OWNER_LOCAL, SCOPE_MY_PD))


def emit_anchor_scan(a, found, notfound):
    """Walk hood neighbor ids (into local4) until one carries the anchor
    token; on 'found', local4 holds the anchor NID."""
    a.ins(0x0002, 'as.seed', RET_ERROR,
          expr_operands(3, 0, EXPR_SET, OWNER_LOCAL, OWNER_LITERAL))
    a.label('as.seed')
    a.ins(0x0002, 'as.next', RET_ERROR,
          expr_operands(4, 0, EXPR_SET, OWNER_LOCAL, OWNER_LITERAL))
    a.label('as.next')
    a.ins(0x001F, 'as.cap', notfound, set_to_next_nid_ops())
    a.label('as.cap')
    a.ins(0x0002, 'as.chk', RET_ERROR,
          expr_operands(3, 1, EXPR_ADD, OWNER_LOCAL, OWNER_LITERAL))
    a.label('as.chk')
    a.ins(0x0002, notfound, 'as.probe',
          expr_operands(3, SCAN_CAP, EXPR_EQ, OWNER_LOCAL, OWNER_LITERAL))
    a.label('as.probe')
    a.ins(0x0002, 'as.find', RET_ERROR,
          expr_operands(0, 0xFFFF, EXPR_SET, OWNER_LOCAL, OWNER_LITERAL))
    a.label('as.find')
    a.ins(OP_INVENTORY, found, 'as.next',
          nid_inv(INV_FIND, item_guid(ANCHOR_ID),
                  sel_scope=OWNER_LOCAL, sel_id=0))


def toggle_tree(name, item_id, done_str, notdone_str, noanchor_str,
                rmfail_str, addfail_str):
    g = item_guid(item_id)
    a = Asm()
    emit_anchor_scan(a, found='go', notfound='noanchor')
    a.label('go')
    # is it currently present?
    a.ins(0x0002, 'find', RET_ERROR,
          expr_operands(0, 0xFFFF, EXPR_SET, OWNER_LOCAL, OWNER_LITERAL))
    a.label('find')
    a.ins(OP_INVENTORY, 'rmloop', 'add',
          nid_inv(INV_FIND, g, sel_scope=OWNER_LOCAL, sel_id=0))
    # present -> remove every copy (capped), then notify off
    a.label('rmloop')
    a.ins(0x0002, 'rm.g', RET_ERROR,
          expr_operands(3, 0, EXPR_SET, OWNER_LOCAL, OWNER_LITERAL))
    a.label('rm.g')
    a.ins(0x0002, 'rm.find', RET_ERROR,
          expr_operands(0, 0xFFFF, EXPR_SET, OWNER_LOCAL, OWNER_LITERAL))
    a.label('rm.find')
    a.ins(OP_INVENTORY, 'rm.do', 'noff',
          nid_inv(INV_FIND, g, sel_scope=OWNER_LOCAL, sel_id=0))
    a.label('rm.do')
    a.ins(OP_INVENTORY, 'rm.step', 'rmfail',
          nid_inv(INV_REMOVE, g, sel_scope=OWNER_LOCAL, sel_id=0))
    a.label('rm.step')
    a.ins(0x0002, 'rm.cap', RET_ERROR,
          expr_operands(3, 1, EXPR_ADD, OWNER_LOCAL, OWNER_LITERAL))
    a.label('rm.cap')
    a.ins(0x0002, 'noff', 'rm.find',
          expr_operands(3, SCAN_CAP, EXPR_EQ, OWNER_LOCAL, OWNER_LITERAL))
    a.label('noff')
    a.ins(OP_DIALOG, RET_TRUE, RET_TRUE, dialog_ops(notdone_str))
    # absent -> add once, notify on
    a.label('add')
    a.ins(OP_INVENTORY, 'non', 'addfail', nid_inv(INV_ADD, g))
    a.label('non')
    a.ins(OP_DIALOG, RET_TRUE, RET_TRUE, dialog_ops(done_str))
    a.label('noanchor')
    a.ins(OP_DIALOG, RET_TRUE, RET_TRUE, dialog_ops(noanchor_str))
    a.label('rmfail')
    a.ins(OP_DIALOG, RET_TRUE, RET_TRUE, dialog_ops(rmfail_str))
    a.label('addfail')
    a.ins(OP_DIALOG, RET_TRUE, RET_TRUE, dialog_ops(addfail_str))
    return bhav(name, a.assemble(), argc=1, localc=5)


def view_tree(dialog_idx, all_item_ids, noanchor_str):
    a = Asm()
    emit_anchor_scan(a, found='go', notfound='noanchor')
    a.label('go')
    a.ins(0x0002, 'i0', RET_ERROR,
          expr_operands(2, 0, EXPR_SET, OWNER_LOCAL, OWNER_LITERAL))
    for n, item_id in enumerate(all_item_ids):
        a.label(f'i{n}')
        a.ins(0x0002, f'f{n}', RET_ERROR,
              expr_operands(0, 0xFFFF, EXPR_SET, OWNER_LOCAL, OWNER_LITERAL))
        a.label(f'f{n}')
        a.ins(OP_INVENTORY, f'c{n}', f'i{n + 1}',
              nid_inv(INV_FIND, item_guid(item_id),
                         sel_scope=OWNER_LOCAL, sel_id=0))
        a.label(f'c{n}')
        a.ins(0x0002, f'i{n + 1}', RET_ERROR,
              expr_operands(2, 1, EXPR_ADD, OWNER_LOCAL, OWNER_LITERAL))
    a.label(f'i{len(all_item_ids)}')
    a.ins(OP_DIALOG, RET_TRUE, RET_TRUE, dialog_ops(dialog_idx))
    a.label('noanchor')
    a.ins(OP_DIALOG, RET_TRUE, RET_TRUE, dialog_ops(noanchor_str))
    return bhav('Interaction - View Progress', a.assemble(), argc=1, localc=5)


def init_tree(donor_init_instr):
    """Inert: painting init only. Token code never runs at lot load."""
    first = bytearray(donor_init_instr)
    struct.pack_into('<H', first, 2, RET_TRUE)
    return bhav('Function - Init', [bytes(first)])


def import_tree(seed_ids, done_idx, already_idx, addfail_idx):
    """Initialize: the CLICKING sim becomes the anchor and receives the
    anchor token plus the CSV-done item tokens (straight line)."""
    a = Asm()
    emit_anchor_scan(a, found='already', notfound='mk')
    a.label('mk')
    emit_my_nid(a, 'mk2')
    a.label('mk2')
    a.ins(OP_INVENTORY, 's0', 'addfail',
          nid_inv(INV_ADD, item_guid(ANCHOR_ID)))
    for n, item_id in enumerate(seed_ids):
        a.label(f's{n}')
        a.ins(OP_INVENTORY, f's{n + 1}', 'addfail',
              nid_inv(INV_ADD, item_guid(item_id)))
    a.label(f's{len(seed_ids)}')
    a.ins(OP_DIALOG, RET_TRUE, RET_TRUE, dialog_ops(done_idx))
    a.label('already')
    a.ins(OP_DIALOG, RET_TRUE, RET_TRUE, dialog_ops(already_idx))
    a.label('addfail')
    a.ins(OP_DIALOG, RET_TRUE, RET_TRUE, dialog_ops(addfail_idx))
    return bhav('Interaction - Initialize Tracker', a.assemble(),
                argc=1, localc=5)


def anchor_info_tree(found_idx, bogus_yes_idx, bogus_no_idx, none_idx):
    """Scan for the anchor; report NID (tests $Local:4 substitution), then
    probe the matched sim for a never-added GUID to expose false matching."""
    a = Asm()
    emit_anchor_scan(a, found='report', notfound='none')
    a.label('report')
    a.ins(OP_DIALOG, 'probe', 'probe', dialog_ops(found_idx))

    a.label('probe')
    a.ins(0x0002, 'probe.f', RET_ERROR,
          expr_operands(0, 0xFFFF, EXPR_SET, OWNER_LOCAL, OWNER_LITERAL))
    a.label('probe.f')
    a.ins(OP_INVENTORY, 'byes', 'bno',
          nid_inv(INV_FIND, item_guid(BOGUS_TEST_ID),
                     sel_scope=OWNER_LOCAL, sel_id=0))
    a.label('byes')
    a.ins(OP_DIALOG, RET_TRUE, RET_TRUE, dialog_ops(bogus_yes_idx))
    a.label('bno')
    a.ins(OP_DIALOG, RET_TRUE, RET_TRUE, dialog_ops(bogus_no_idx))
    a.label('none')
    a.ins(OP_DIALOG, RET_TRUE, RET_TRUE, dialog_ops(none_idx))
    return bhav('Interaction - Anchor Info', a.assemble(), argc=1, localc=5)


TEST_STAGES = {
    'pass': '[T1] Token test: ALL OPERATIONS PASS on sim inventories, including '
            'the GUID filter. Safe to Initialize.',
    'add': 'Token test FAILED: add to my inventory returned false.',
    'count-op': 'Token test FAILED: count returned false.',
    'count-zero': 'Token test FAILED: add reported success but count is 0.',
    'findbogus': 'Token test FAILED: found a token that was never added '
                 '(GUID filter broken on sim inventories too).',
    'find': 'Token test FAILED: could not find the token just added.',
    'remove': 'Token test FAILED: remove returned false.',
    'gone': 'Token test FAILED: token still findable after remove.',
}


def test_tree(stage_strs):
    """Exercise add/count/find/GUID-filter/remove on the CLICKING sim's own
    inventory (Monique's byte patterns). Straight line, self-cleaning."""
    tg = item_guid(TEST_ID)
    a = Asm()

    def fail(stage):
        return f'fail_{stage}'

    emit_my_nid(a, 't.add')
    a.label('t.add')
    a.ins(OP_INVENTORY, 'cnt', fail('add'), nid_inv(INV_ADD, tg))
    a.label('cnt')
    a.ins(OP_INVENTORY, 'cmp', fail('count-op'),
          nid_inv(INV_COUNT, tg, val_scope=OWNER_LOCAL, val_id=1))
    a.label('cmp')
    a.ins(0x0002, 'bogus', fail('count-zero'),
          expr_operands(1, 0, EXPR_GT, OWNER_LOCAL, OWNER_LITERAL))
    a.label('bogus')
    a.ins(0x0002, 'bogus.f', RET_ERROR,
          expr_operands(0, 0xFFFF, EXPR_SET, OWNER_LOCAL, OWNER_LITERAL))
    a.label('bogus.f')
    a.ins(OP_INVENTORY, fail('findbogus'), 'find',
          nid_inv(INV_FIND, item_guid(BOGUS_TEST_ID),
                  sel_scope=OWNER_LOCAL, sel_id=0))
    a.label('find')
    a.ins(0x0002, 'find.f', RET_ERROR,
          expr_operands(0, 0xFFFF, EXPR_SET, OWNER_LOCAL, OWNER_LITERAL))
    a.label('find.f')
    a.ins(OP_INVENTORY, 'rm', fail('find'),
          nid_inv(INV_FIND, tg, sel_scope=OWNER_LOCAL, sel_id=0))
    a.label('rm')
    a.ins(OP_INVENTORY, 'gone', fail('remove'),
          nid_inv(INV_REMOVE, tg, sel_scope=OWNER_LOCAL, sel_id=0))
    a.label('gone')
    a.ins(0x0002, 'gone.f', RET_ERROR,
          expr_operands(0, 0xFFFF, EXPR_SET, OWNER_LOCAL, OWNER_LITERAL))
    a.label('gone.f')
    a.ins(OP_INVENTORY, fail('gone'), 'pass',
          nid_inv(INV_FIND, tg, sel_scope=OWNER_LOCAL, sel_id=0))
    a.label('pass')
    a.ins(OP_DIALOG, RET_TRUE, RET_TRUE, dialog_ops(stage_strs['pass']))
    for stage in TEST_STAGES:
        if stage == 'pass':
            continue
        a.label(fail(stage))
        a.ins(OP_DIALOG, RET_TRUE, RET_TRUE, dialog_ops(stage_strs[stage]))
    return bhav('Interaction - Test Token Store', a.assemble(),
                argc=1, localc=5)


# --------------------------------------------------------------------------

def build_plaque(resources, donor, key, group, guid, cat_name, items,
                 all_item_ids, seed_ids=None):
    def add(type_id, instance, data):
        resources.append(Resource(type_id, group, instance, data))

    def d(type_id, instance):
        return donor[(type_id, instance)]

    dialog_strings = []
    # slots 0-9 reserved for the PaintingGlobals semiglobal pie entries
    # (mirrors the diploma donor); our labels start at slot 10
    ttas_strings = ['View', 'View Diploma', 'Take Diploma',
                    '', '', '', '', '', '', '']
    about_idx = len(dialog_strings)
    dialog_strings.append(
        f'[A1] {cat_name}\r\rClick a category, then an item, to mark it done or '
        'not done. Progress is stored on the anchor sim and shared across '
        'every household in this neighborhood. Run Initialize Tracker once '
        'per neighborhood (on the Achievement Tracker plaque) first.')
    noanchor_idx = len(dialog_strings)
    dialog_strings.append(
        '[X1] No tracker anchor found in this neighborhood. Click Initialize '
        'Tracker on the Achievement Tracker plaque with the sim who should '
        'keep the records.')
    rmfail_idx = len(dialog_strings)
    dialog_strings.append('Tracker error: removing the token from the '
                          'anchor sim failed. Nothing was changed.')
    addfail_idx = len(dialog_strings)
    dialog_strings.append('Tracker error: adding the token to the anchor '
                          'sim failed. Nothing was changed.')

    menu_items = []   # (tree_id, label_ttas_idx) in display order
    trees = []
    for i, (item_id, cat, name, _done) in enumerate(items):
        done_idx = len(dialog_strings)
        dialog_strings.append(f'{name}\r\rStatus: DONE!')
        dialog_strings.append(f'{name}\r\rStatus: not done yet.')
        ttas_idx = len(ttas_strings)
        ttas_strings.append(f'{cat}.../{name}')
        tree_id = T_TOGGLE_BASE + i
        trees.append((tree_id, toggle_tree(f'Toggle - {name}'[:63], item_id,
                                           done_idx, done_idx + 1,
                                           noanchor_idx, rmfail_idx,
                                           addfail_idx)))
        menu_items.append((tree_id, ttas_idx))

    view_idx = len(dialog_strings)
    dialog_strings.append(
        f'[V2] {cat_name}: progress count ran to completion.')
    view_ttas = len(ttas_strings)
    ttas_strings.append('View Progress')
    about_ttas = len(ttas_strings)
    ttas_strings.append('About')
    menu_items.append((T_VIEW, view_ttas))
    menu_items.append((T_ABOUT, about_ttas))

    if seed_ids:
        import_done_idx = len(dialog_strings)
        dialog_strings.append(f'[I1] This sim is now the tracker anchor; '
                              f'{len(seed_ids)} spreadsheet items imported.')
        import_already_idx = len(dialog_strings)
        dialog_strings.append('[I2] This neighborhood already has a tracker '
                              'anchor; nothing to do.')
        stage_strs = {}
        for stage, text in TEST_STAGES.items():
            stage_strs[stage] = len(dialog_strings)
            dialog_strings.append(text)
        import_ttas = len(ttas_strings)
        ttas_strings.append('Initialize Tracker')
        test_ttas = len(ttas_strings)
        ttas_strings.append('Test Token Store')
        menu_items.append((T_IMPORT, import_ttas))
        menu_items.append((T_TEST, test_ttas))
        add(TYPE_BHAV, T_IMPORT, import_tree(seed_ids, import_done_idx,
                                             import_already_idx, addfail_idx))
        add(TYPE_BHAV, T_TEST, test_tree(stage_strs))
        ainfo_found = len(dialog_strings)
        dialog_strings.append('[N2] Anchor found: this neighborhood has a tracker anchor sim.')
        ainfo_byes = len(dialog_strings)
        dialog_strings.append('[N3] Bogus-GUID probe on the anchor: FOUND — the '
                              'anchor match is FALSE (find is not filtering '
                              'by GUID here).')
        ainfo_bno = len(dialog_strings)
        dialog_strings.append('[N4] Bogus-GUID probe on the anchor: not found — '
                              'GUID filtering looks correct.')
        ainfo_none = len(dialog_strings)
        dialog_strings.append('[N5] No anchor found in this neighborhood.')
        ainfo_ttas = len(ttas_strings)
        ttas_strings.append('Anchor Info')
        menu_items.append((T_AINFO, ainfo_ttas))
        add(TYPE_BHAV, T_AINFO, anchor_info_tree(ainfo_found, ainfo_byes,
                                                 ainfo_bno, ainfo_none))

    donor_init = d(TYPE_BHAV, 0x1000).data
    add(TYPE_BHAV, T_INIT, init_tree(donor_init[76:76 + 23]))
    add(TYPE_BHAV, T_MAIN, d(TYPE_BHAV, 0x1001).data)
    add(TYPE_BHAV, T_GUARD, bhav('Guard - Always', [
        expr(1, 1, EXPR_EQ, OWNER_LITERAL, OWNER_LITERAL, t=RET_TRUE, f=RET_TRUE)
    ], argc=1))
    mark_idx = len(dialog_strings)
    dialog_strings.append(f'{cat_name}\r\rThis is the menu header. Pick a '
                          'category below to check items off.')
    add(TYPE_BHAV, T_MARK, bhav('Interaction - Header', [
        instr(OP_DIALOG, RET_TRUE, RET_TRUE, dialog_ops(mark_idx))
    ], argc=1))
    add(TYPE_BHAV, T_VIEW, view_tree(view_idx, all_item_ids, noanchor_idx))
    add(TYPE_BHAV, T_ABOUT, bhav('Interaction - About', [
        instr(OP_DIALOG, RET_TRUE, RET_TRUE, dialog_ops(about_idx))
    ], argc=1))
    for tree_id, data in trees:
        add(TYPE_BHAV, tree_id, data)

    header_idx = len(ttas_strings)
    ttas_strings.append(f'= {cat_name} =')
    trailing_idx = len(ttas_strings)
    ttas_strings.append('= = =')
    entries = shifted_ttab_entries(menu_items, T_MARK, header_idx, trailing_idx)
    add(TYPE_TTAB, 1, ttab(TTAB_TEMPLATE, entries))
    add(TYPE_TTAS, 1, str_resource('Pie Menu Strings', ttas_strings))
    add(TYPE_STR, 0x12D, str_resource('Dialog prim string set', dialog_strings))
    add(TYPE_STR, 0x85, d(TYPE_STR, 0x85).data)
    add(TYPE_CTSS, 0x7D0, str_resource('', [
        cat_name,
        'Neighborhood-wide checklist. Click to check items off; progress is '
        'shared across all households. State is stored in the neighborhood, '
        'not the lot.']))
    add(TYPE_GLOB, 1, d(TYPE_GLOB, 1).data)
    add(TYPE_SLOT, 0x80, d(TYPE_SLOT, 0x80).data)
    add(0x856DDBAC, 5, d(0x856DDBAC, 5).data)
    add(TYPE_OBJF, 0x41A7, d(TYPE_OBJF, 0x41A7).data)
    add(TYPE_NREF, 0x41A7, f'REBECCATRACKER{key.upper()}'.encode('latin-1'))
    add(TYPE_OBJD, 0x41A7, patch_objd(
        d(TYPE_OBJD, 0x41A7).data,
        filename=f'{cat_name} by Rebecca', guid=guid, attr_count=0, price=0))


def build_token_object(resources, donor, all_item_ids):
    """One hidden token OBJD per item GUID (plus test + sentinel), all in a
    single group with shared support resources — ACR's multi-OBJD-per-group
    token pattern. Each OBJD gets a matching OBJf at the same instance."""
    def add(type_id, instance, data):
        resources.append(Resource(type_id, TOKEN_GROUP, instance, data))

    def d(type_id, instance):
        return donor[(type_id, instance)]

    donor_init = d(TYPE_BHAV, 0x1000).data
    add(TYPE_BHAV, T_INIT, init_tree(donor_init[76:76 + 23]))
    add(TYPE_BHAV, T_MAIN, d(TYPE_BHAV, 0x1001).data)
    add(TYPE_STR, 0x85, d(TYPE_STR, 0x85).data)
    add(TYPE_CTSS, 0x7D0, str_resource('', [
        'Tracker Data Token',
        'Invisible data object for the achievement trackers.']))
    add(TYPE_GLOB, 1, d(TYPE_GLOB, 1).data)
    add(TYPE_SLOT, 0x80, d(TYPE_SLOT, 0x80).data)
    add(0x856DDBAC, 5, d(0x856DDBAC, 5).data)
    add(TYPE_NREF, 0x41A7, b'REBECCATRACKERDATATOKENS')

    objf = d(TYPE_OBJF, 0x41A7).data
    objd = d(TYPE_OBJD, 0x41A7).data
    for n, item_id in enumerate(sorted(set(all_item_ids)
                                       | {TEST_ID, SENTINEL_ID, BOGUS_TEST_ID})):
        inst = 0x41A7 + n
        add(TYPE_OBJF, inst, objf)
        add(TYPE_OBJD, inst, patch_objd(
            objd, filename=f'Rebecca Tracker Token {item_id:03d}',
            guid=item_guid(item_id), attr_count=0, price=0, hidden=True))


def main():
    donor = {(r.type_id, r.instance_id): r
             for r in read_all_resources(PLAQUE_DONOR)}
    global TTAB_TEMPLATE
    sb = PROJECT / 'donors' / 'Sim Blender.package'
    sb_ttab = next(r.data for r in read_all_resources(sb)
                   if r.type_name == 'TTAB')
    TTAB_TEMPLATE = ttab_entry_template(sb_ttab)
    plaques = load_items()
    all_items = [it for key in ('ach', 'ltw', 'custom') for it in plaques[key]]
    seed_ids = [item_id for item_id, _, _, done in all_items if done]
    print(f"{len(all_items)} items across {len(PLAQUES)} plaques; "
          f"{len(seed_ids)} pre-seeded: {seed_ids}")

    all_item_ids = [item_id for item_id, *_ in all_items]
    resources = []
    for key, group, guid, cat_name in PLAQUES:
        # Import/Test interactions live on the Achievements plaque only
        build_plaque(resources, donor, key, group, guid, cat_name,
                     plaques[key], all_item_ids,
                     seed_ids=seed_ids if key == 'ach' else None)
    build_token_object(resources, donor, all_item_ids)

    write_package(OUTPUT, resources)
    print(f'wrote {OUTPUT.name}: {len(resources)} resources, '
          f'{OUTPUT.stat().st_size} bytes')

    # verify: everything reparses, per-group sanity
    reread = read_all_resources(OUTPUT)
    assert len(reread) == len(resources)
    groups = {}
    for r in reread:
        groups.setdefault(r.group_id, []).append(r)
        if r.type_name == 'BHAV':
            s2parser.parse_bhav(r.data)
    for g, rs in sorted(groups.items()):
        kinds = {}
        for r in rs:
            kinds[r.type_name] = kinds.get(r.type_name, 0) + 1
        objd = next(r for r in rs if r.type_name == 'OBJD')
        w = struct.unpack_from('<108H', objd.data, 64)
        print(f'  group {g:08x}: guid={w[15]:04x}{w[14]:04x} type={w[9]} '
              f'{sum(kinds.values())} res {kinds}')


if __name__ == '__main__':
    main()
