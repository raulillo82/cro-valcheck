import json, os, subprocess, hashlib, base64, datetime
import urllib.request

r = subprocess.run(['chain-maind','query','staking','validators','--home',os.path.expanduser('~/.chain-maind'),'--page-limit','400','--output','json'], capture_output=True, text=True)
vals = json.loads(r.stdout)['validators']
bonded = sorted([v for v in vals if v['status']=='BOND_STATUS_BONDED'], key=lambda v: int(v['tokens']), reverse=True)

my_op = 'crocncl1wk3lygurp3tfv5yyguy078l374t6gzmz0mgpw9'
eligible = sorted([v for v in vals if not v.get('jailed', False)], key=lambda v: int(v['tokens']), reverse=True)
my_rank = next((i+1 for i,v in enumerate(eligible) if v['operator_address']==my_op), None)
my_val  = next((v for v in eligible if v['operator_address']==my_op), None)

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

def row(rank, v, is_me=False):
    moniker = v.get('description',{}).get('moniker','?')[:31]
    vp = int(v['tokens']) // 100_000_000
    pk = v.get('consensus_pubkey',{})
    pk_val = pk.get('key') or pk.get('value','')
    try:
        h = pk_to_hex(pk_val); cons = pk_to_cons(pk_val)
    except:
        h = '?'; cons = '?'
    signing = 'YES' if h in signed_hex else ('N/A' if v['status'] != 'BOND_STATUS_BONDED' else 'NO')
    inf = info_map.get(cons, {})
    missed = int(inf.get('missed_blocks_counter', 0))
    if signing == 'NO':
        blocks_left = max(0, 6000 - missed)
        upgrade_time = datetime.datetime(2026,5,20,7,10,58)
        jail_cest = upgrade_time + datetime.timedelta(seconds=(missed+blocks_left)*5.7386) + datetime.timedelta(hours=2)
        status = 'NOT SIGNING -> jail ~' + jail_cest.strftime('%H:%M CEST')
    elif is_me:
        status = '<-- YOU (UNBONDING)'
    elif v['status'] != 'BOND_STATUS_BONDED':
        status = v['status'].replace('BOND_STATUS_','')
    else:
        status = 'ok'
    print('{:>3} {:<32} {:>10,} {:>7} {:>7}  {}'.format(rank, moniker, vp, missed, signing, status))

window = 12000
upgrade_time = datetime.datetime(2026,5,20,7,10,58)

print('block: {} | signing: {} | absent: {}'.format(height, len(signed_hex), 100-len(signed_hex)))
print()
print('{:>3} {:<32} {:>10} {:>7} {:>7}  {}'.format('#','Moniker','VP (CRO)','Missed','Signing','Status / ETA'))
print('-'*90)
for i, v in enumerate(bonded):
    pk = v.get('consensus_pubkey',{})
    pk_val = pk.get('key') or pk.get('value','')
    try: h = pk_to_hex(pk_val)
    except: h = '?'
    signing = 'YES' if h in signed_hex else 'NO'
    if signing == 'NO':
        row(i+1, v)
print('-'*90)
row(100, bonded[99])
print('-'*90)
if my_val:
    row(my_rank, my_val, is_me=True)
