import json, os, subprocess, hashlib, base64, datetime
import urllib.request

OLD_VP = {
    'Crypto Lion': 40_156_300,
    'Forbole': 15_647_419,
    'polkachu.com': 6_648_160,
    'SiriusNodes': 6_397_426,
    'Forza': 4_605_568,
    'DexPad': 4_495_346,
    'ByteBoosters': 4_341_960,
    'Satay Stakers': 4_075_545,
    'KcalbApp': 2_937_767,
    'Raul-node': 1_686_863,
}
TRACKED = set(OLD_VP.keys())

def moniker_key(moniker):
    for k in TRACKED:
        if k.lower() in moniker.lower():
            return k
    return None

r = subprocess.run(['chain-maind','query','staking','validators','--home',os.path.expanduser('~/.chain-maind'),'--page-limit','400','--output','json'], capture_output=True, text=True)
vals = json.loads(r.stdout)['validators']
bonded = sorted([v for v in vals if v['status']=='BOND_STATUS_BONDED'], key=lambda v: int(v['tokens']), reverse=True)
bonded_set = {v['operator_address'] for v in bonded}

my_op = 'crocncl1wk3lygurp3tfv5yyguy078l374t6gzmz0mgpw9'

r2 = subprocess.run(['chain-maind','query','slashing','signing-infos','--home',os.path.expanduser('~/.chain-maind'),'--page-limit','400','--output','json'], capture_output=True, text=True)
infos = json.loads(r2.stdout)['info']
info_map = {inf['address']: inf for inf in infos}

block = json.loads(urllib.request.urlopen('http://localhost:26657/block').read())
sigs = block['result']['block']['last_commit']['signatures']
height = block['result']['block']['header']['height']
signed_hex = {s['validator_address'] for s in sigs if s.get('signature')}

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
    def cv(data,fb,tb,pad=True):
        acc=0;bits=0;ret=[];mv=(1<<tb)-1
        for val in data:
            acc=((acc<<fb)|val)&0xffffffff; bits+=fb
            while bits>=tb: bits-=tb; ret.append((acc>>bits)&mv)
        if pad and bits: ret.append((acc<<(tb-bits))&mv)
        return ret
    d5=cv(data,8,5)
    he=[ord(c)>>5 for c in hrp]+[0]+[ord(c)&31 for c in hrp]
    chk=pm(he+d5+[0,0,0,0,0,0])^1
    return hrp+'1'+''.join(C[d] for d in d5)+''.join(C[(chk>>(5*(5-i)))&31] for i in range(6))

def pk_to_cons(pk_b64):
    return bech32_encode('crocnclcons', hashlib.sha256(base64.b64decode(pk_b64)).digest()[:20])

all_sorted = sorted(vals, key=lambda v: int(v['tokens']), reverse=True)
rank_map = {}
for i, v in enumerate(bonded):
    rank_map[v['operator_address']] = i+1

print('block: {} | signing: {} | absent: {}'.format(height, len(signed_hex), 100-len(signed_hex)))
print()
print('{:<4} {:<32} {:>12} {:>12} {:>7} {:>7}  {}'.format(
    'Rnk','Moniker','Old VP','New VP','Missed','Signing','Status'))
print('-'*100)
print('-- Previously NOT SIGNING (jailed ~18:44 CEST) --')
print('-'*100)

prev_jailed = ['Crypto Lion','Forbole','polkachu.com','SiriusNodes','Forza','DexPad','ByteBoosters','Satay Stakers']

for v in vals:
    moniker = v.get('description',{}).get('moniker','?')
    mk = moniker_key(moniker)
    if mk not in prev_jailed:
        continue
    pk = v.get('consensus_pubkey',{})
    pk_val = pk.get('key') or pk.get('value','')
    try:
        h = pk_to_hex(pk_val); cons = pk_to_cons(pk_val)
    except:
        h = '?'; cons = '?'
    inf = info_map.get(cons, {})
    missed = int(inf.get('missed_blocks_counter', 0))
    jailed = v.get('jailed', False)
    in_active = v['operator_address'] in bonded_set
    cur_rank = rank_map.get(v['operator_address'], '-')
    if in_active:
        signing = 'YES' if h in signed_hex else 'NO'
        status = 'active'
    elif jailed:
        signing = 'N/A'
        status = 'JAILED'
    else:
        signing = 'N/A'
        status = v['status'].replace('BOND_STATUS_','')
    new_vp = int(v['tokens']) // 100_000_000
    old_vp = OLD_VP.get(mk, 0)
    diff = new_vp - old_vp
    diff_str = ('+' if diff >= 0 else '') + '{:,}'.format(diff)
    print('{:<4} {:<32} {:>12,} {:>12,} {:>7} {:>7}  {}  ({})'.format(
        cur_rank, moniker[:31], old_vp, new_vp, missed, signing, status, diff_str))

print('-'*100)
print('-- Reference: #100 and YOU --')
print('-'*100)

for v in vals:
    moniker = v.get('description',{}).get('moniker','?')
    mk = moniker_key(moniker)
    is_me = v['operator_address'] == my_op
    if mk not in ('KcalbApp',) and not is_me:
        continue
    pk = v.get('consensus_pubkey',{})
    pk_val = pk.get('key') or pk.get('value','')
    try:
        h = pk_to_hex(pk_val); cons = pk_to_cons(pk_val)
    except:
        h = '?'; cons = '?'
    inf = info_map.get(cons, {})
    missed = int(inf.get('missed_blocks_counter', 0))
    jailed = v.get('jailed', False)
    in_active = v['operator_address'] in bonded_set
    cur_rank = rank_map.get(v['operator_address'], '-')
    if in_active:
        signing = 'YES' if h in signed_hex else 'NO'
        status = 'active'
    elif jailed:
        signing = 'N/A'
        status = 'JAILED'
    else:
        signing = 'N/A'
        status = v['status'].replace('BOND_STATUS_','')
    new_vp = int(v['tokens']) // 100_000_000
    old_vp = OLD_VP.get(mk, OLD_VP.get('Raul-node', 0)) if is_me else OLD_VP.get(mk, 0)
    diff = new_vp - old_vp
    diff_str = ('+' if diff >= 0 else '') + '{:,}'.format(diff)
    label = '<-- YOU' if is_me else ''
    print('{:<4} {:<32} {:>12,} {:>12,} {:>7} {:>7}  {}  ({})  {}'.format(
        cur_rank, moniker[:31], old_vp, new_vp, missed, signing, status, diff_str, label))

