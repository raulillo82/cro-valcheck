import json, os, subprocess, hashlib, base64, datetime
import urllib.request

OLD_VP = {
    'Crypto Lion':  40_156_300,
    'Forbole':      15_647_419,
    'polkachu.com':  6_648_160,
    'SiriusNodes':   6_397_426,
    'Forza':         4_605_568,
    'DexPad':        4_495_346,
    'ByteBoosters':  4_341_960,
    'Satay Stakers': 4_075_545,
}
TRACKED_KEYS = list(OLD_VP.keys())
MY_OP = 'crocncl1wk3lygurp3tfv5yyguy078l374t6gzmz0mgpw9'
RESTART_THRESHOLD = 500   # missed blocks still in window = was offline post-upgrade
SCAN_BLOCKS = 500         # blocks to scan for jailed validator signatures (~48 min)

def moniker_key(moniker):
    for k in TRACKED_KEYS:
        if k.lower() in moniker.lower():
            return k
    return None

# --- Chain queries ---
r = subprocess.run(['chain-maind','query','staking','validators','--home',os.path.expanduser('~/.chain-maind'),
    '--page-limit','400','--output','json'], capture_output=True, text=True)
vals = json.loads(r.stdout)['validators']

bonded    = sorted([v for v in vals if v['status']=='BOND_STATUS_BONDED'],
                   key=lambda v: int(v['tokens']), reverse=True)
rank_map  = {v['operator_address']: i+1 for i,v in enumerate(bonded)}
bonded_set = {v['operator_address'] for v in bonded}

r2 = subprocess.run(['chain-maind','query','slashing','signing-infos','--home',os.path.expanduser('~/.chain-maind'),
    '--page-limit','400','--output','json'], capture_output=True, text=True)
info_map = {inf['address']: inf for inf in json.loads(r2.stdout)['info']}

tip_blk  = json.loads(urllib.request.urlopen('http://localhost:26657/block').read())
tip_sigs = tip_blk['result']['block']['last_commit']['signatures']
height   = int(tip_blk['result']['block']['header']['height'])
signed_hex_tip = {s['validator_address'] for s in tip_sigs if s.get('signature')}

# --- Helpers ---
def pk_to_hex(pk_b64):
    return hashlib.sha256(base64.b64decode(pk_b64)).digest()[:20].hex().upper()

def bech32_encode(hrp, data):
    C = 'qpzry9x8gf2tvdw0s3jn54khce6mua7l'
    def pm(v):
        G=[0x3b6a57b2,0x26508e6d,0x1ea119fa,0x3d4233dd,0x2a1462b3]; chk=1
        for vv in v:
            b=(chk>>25); chk=(chk&0x1ffffff)<<5^vv
            for i in range(5): chk^=G[i] if (b>>i)&1 else 0
        return chk
    def cv(d,fb,tb):
        acc=0;bits=0;ret=[];mv=(1<<tb)-1
        for val in d:
            acc=((acc<<fb)|val)&0xffffffff; bits+=fb
            while bits>=tb: bits-=tb; ret.append((acc>>bits)&mv)
        if bits: ret.append((acc<<(tb-bits))&mv)
        return ret
    d5=cv(data,8,5)
    he=[ord(c)>>5 for c in hrp]+[0]+[ord(c)&31 for c in hrp]
    chk=pm(he+d5+[0,0,0,0,0,0])^1
    return hrp+'1'+''.join(C[d] for d in d5)+''.join(C[(chk>>(5*(5-i)))&31] for i in range(6))

def pk_to_cons(pk_b64):
    return bech32_encode('crocnclcons', hashlib.sha256(base64.b64decode(pk_b64)).digest()[:20])

def get_pk_hex(v):
    pk  = v.get('consensus_pubkey',{})
    pkv = pk.get('key') or pk.get('value','')
    try:
        return pk_to_hex(pkv), pk_to_cons(pkv)
    except:
        return '?', '?'

# Scan last N blocks for a set of hex addresses; returns {hex: last_block_seen or None}
def scan_commits(target_hexes, n):
    last_seen = {h: None for h in target_hexes}
    remaining = set(target_hexes)
    for h in range(height, height - n, -1):
        if not remaining:
            break
        blk = json.loads(urllib.request.urlopen(
            'http://localhost:26657/block?height={}'.format(h)).read())
        found = {s['validator_address'] for s in
                 blk['result']['block']['last_commit']['signatures']
                 if s.get('signature')}
        for addr in list(remaining):
            if addr in found:
                last_seen[addr] = h
                remaining.discard(addr)
    return last_seen

def jail_eta(inf):
    ju = inf.get('jailed_until','')
    if not ju or ju.startswith('0001'):
        return ''
    try:
        dt      = datetime.datetime.strptime(ju[:19], '%Y-%m-%dT%H:%M:%S')
        dt_cest = dt + datetime.timedelta(hours=2)
        return 'unjail >= ' + dt_cest.strftime('%H:%M CEST')
    except:
        return ju[:19]

def fmt_delta(d):
    return ('+' if d >= 0 else '') + '{:,}'.format(d)

# --- Identify jailed tracked validators and scan their commits ---
jailed_hexes = {}
for v in vals:
    moniker = v.get('description',{}).get('moniker','?')
    if not moniker_key(moniker):
        continue
    if not v.get('jailed', False):
        continue
    h, _ = get_pk_hex(v)
    if h != '?':
        jailed_hexes[h] = v['operator_address']

print('Scanning last {} blocks for {} jailed validator(s)...'.format(
    SCAN_BLOCKS, len(jailed_hexes)), flush=True)
commit_scan = scan_commits(list(jailed_hexes.keys()), SCAN_BLOCKS)

def jailed_sign_str(hex_addr):
    last = commit_scan.get(hex_addr)
    if last is None:
        return 'no', 'not seen in last {} blk'.format(SCAN_BLOCKS)
    blocks_ago = height - last
    return 'YES', 'last signed {} blk ago'.format(blocks_ago)

# --- Build rows ---
seen_ops = set()
rows = []

my_rank = rank_map.get(MY_OP)

# Section A: the 8 originally not-signing tracked validators
for v in vals:
    moniker = v.get('description',{}).get('moniker','?')
    mk = moniker_key(moniker)
    if mk is None:
        continue
    op = v['operator_address']
    if op in seen_ops:
        continue
    seen_ops.add(op)
    h_hex, cons = get_pk_hex(v)
    inf    = info_map.get(cons, {})
    missed = int(inf.get('missed_blocks_counter', 0))
    jailed = v.get('jailed', False)
    in_act = op in bonded_set
    rank   = rank_map.get(op)
    rank_str = str(rank) if rank else 'JAILED'
    new_vp = int(v['tokens']) // 100_000_000
    old_vp = OLD_VP.get(mk, 0)
    delta  = new_vp - old_vp
    if in_act:
        sign_str  = 'YES' if h_hex in signed_hex_tip else 'NO'
        restarted = (h_hex in signed_hex_tip) and missed >= RESTART_THRESHOLD
        notes     = ''
    elif jailed:
        sign_str, notes = jailed_sign_str(h_hex)
        restarted = (sign_str == 'YES')
        notes = jail_eta(inf) + ('  |  ' if jail_eta(inf) else '') + notes
    else:
        sign_str = 'N/A'; restarted = False; notes = ''
    sort_key = rank if rank else 9999
    rows.append(('A', sort_key, rank_str, moniker[:30], old_vp, new_vp, delta,
                 missed, sign_str, restarted, notes))

# Section B: user + validators between user and #100
if my_rank:
    for i in range(my_rank - 1, min(100, len(bonded))):
        v  = bonded[i]
        op = v['operator_address']
        if op in seen_ops:
            continue
        seen_ops.add(op)
        moniker  = v.get('description',{}).get('moniker','?')
        h_hex, cons = get_pk_hex(v)
        inf    = info_map.get(cons, {})
        missed = int(inf.get('missed_blocks_counter', 0))
        new_vp = int(v['tokens']) // 100_000_000
        sign_str  = 'YES' if h_hex in signed_hex_tip else 'NO'
        restarted = (h_hex in signed_hex_tip) and missed >= RESTART_THRESHOLD
        label  = moniker[:30] + (' <YOU' if op == MY_OP else '')
        rows.append(('B', i+1, str(i+1), label, 0, new_vp, 0,
                     missed, sign_str, restarted, ''))

# Fallback: include user if not in bonded (unbonded/jailed)
if MY_OP not in seen_ops:
    for v in vals:
        if v['operator_address'] != MY_OP:
            continue
        seen_ops.add(MY_OP)
        moniker  = v.get('description',{}).get('moniker','?')
        h_hex, cons = get_pk_hex(v)
        inf    = info_map.get(cons, {})
        missed = int(inf.get('missed_blocks_counter', 0))
        jailed = v.get('jailed', False)
        rank   = rank_map.get(MY_OP)
        rank_str = str(rank) if rank else ('JAILED' if jailed else 'UNBONDED')
        new_vp = int(v['tokens']) // 100_000_000
        if rank:
            sign_str = 'YES' if h_hex in signed_hex_tip else 'NO'
        elif jailed:
            sign_str, _ = jailed_sign_str(h_hex)
        else:
            sign_str = 'N/A'
        restarted = False
        rows.append(('B', rank or 9998, rank_str, moniker[:30]+' <YOU', 1_686_863,
                     new_vp, new_vp-1_686_863, missed, sign_str, restarted, ''))
        break

rows.sort(key=lambda r: (r[0], r[1]))

sec_jailed   = [r for r in rows if r[0]=='A' and r[2]=='JAILED']
sec_active_a = [r for r in rows if r[0]=='A' and r[2]!='JAILED']
sec_b        = [r for r in rows if r[0]=='B']

# --- Output ---
now_cest = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=2)
print('block: {:,} | time: {} CEST\n'.format(height, now_cest.strftime('%H:%M')))

HDR = '{:>6}  {:<30}  {:>12}  {:>12}  {:>8}  {:>6}  {:>7}  {:>10}  {}'.format(
    'Rank','Moniker','Old VP','New VP','Delta','Missed','Signing','Restarted?','Notes')
SEP = '-' * 120

def print_row(r):
    _, _, rank_str, moniker, old_vp, new_vp, delta, missed, sign_str, restarted, notes = r
    old_s   = '{:>12,}'.format(old_vp) if old_vp else '{:>12}'.format('—')
    delta_s = fmt_delta(delta) if old_vp else '—'
    rst     = 'YES *' if restarted else ('—' if sign_str in ('N/A',) else 'no')
    print('{:>6}  {:<30}  {}  {:>12,}  {:>8}  {:>6}  {:>7}  {:>10}  {}'.format(
        rank_str, moniker, old_s, new_vp, delta_s, missed, sign_str, rst, notes))

print('=== Still JAILED — signing check covers last {} blocks ==='.format(SCAN_BLOCKS))
print(HDR); print(SEP)
for r in sec_jailed:
    print_row(r)

print()
print('=== Previously offline, back in active set ===')
print(HDR); print(SEP)
for r in sec_active_a:
    print_row(r)

print()
print('=== Your validator and neighbours (#{}–100) ==='.format(my_rank or '?'))
print(HDR); print(SEP)
for r in sec_b:
    print_row(r)

print()
print('* Restarted? YES = signing now but >=500 missed blocks still in the 12k-block window')
