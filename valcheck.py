import json, os, subprocess, hashlib, base64

r = subprocess.run(['chain-maind','query','staking','validators','--home',os.path.expanduser('~/.chain-maind'),'--page-limit','400','--output','json'], capture_output=True, text=True)
vals = json.loads(r.stdout)['validators']
bonded = sorted([v for v in vals if v['status']=='BOND_STATUS_BONDED'], key=lambda v: int(v['tokens']), reverse=True)

r2 = subprocess.run(['chain-maind','query','slashing','signing-infos','--home',os.path.expanduser('~/.chain-maind'),'--page-limit','400','--output','json'], capture_output=True, text=True)
infos = json.loads(r2.stdout)['info']
info_map = {inf['address']: inf for inf in infos}

def pubkey_to_cons_addr(pubkey_b64):
    raw = base64.b64decode(pubkey_b64)
    return hashlib.new('sha256', raw).digest()[:20]

def bech32_encode(hrp, data):
    CHARSET = 'qpzry9x8gf2tvdw0s3jn54khce6mua7l'
    def polymod(values):
        GEN = [0x3b6a57b2,0x26508e6d,0x1ea119fa,0x3d4233dd,0x2a1462b3]
        chk = 1
        for v in values:
            b = (chk >> 25); chk = (chk & 0x1ffffff) << 5 ^ v
            for i in range(5): chk ^= GEN[i] if ((b>>i)&1) else 0
        return chk
    def cvtbits(data, fb, tb, pad=True):
        acc=0; bits=0; ret=[]; maxv=(1<<tb)-1
        for value in data:
            acc=((acc<<fb)|value)&0xffffffff; bits+=fb
            while bits>=tb:
                bits-=tb; ret.append((acc>>bits)&maxv)
        if pad and bits: ret.append((acc<<(tb-bits))&maxv)
        return ret
    d5 = cvtbits(data, 8, 5)
    combined = [ord(c)-97 for c in hrp] + [0] + d5
    chk = polymod(combined + [0,0,0,0,0,0]) ^ 1
    return hrp + '1' + ''.join(CHARSET[d] for d in d5) + ''.join(CHARSET[(chk>>(5*(5-i)))&31] for i in range(6))

window = 12000
threshold = 6000
upgrade_block = 29782800
blocks_per_sec = 5.7386
import datetime
upgrade_time = datetime.datetime(2026,5,20,7,10,58)

print('{:>3} {:<32} {:>7} {:>8} {}'.format('#','Moniker','Missed','% window','Risk'))
print('-'*75)
at_risk = []
for i, v in enumerate(bonded):
    moniker = v.get('description',{}).get('moniker','?')[:31]
    pk = v.get('consensus_pubkey',{})
    pk_val = pk.get('key') or pk.get('value','')
    try:
        cons_addr = bech32_encode('crocnclcons', pubkey_to_cons_addr(pk_val))
    except:
        cons_addr = '?'
    inf = info_map.get(cons_addr, {})
    missed = int(inf.get('missed_blocks_counter', 0))
    pct = missed / window * 100
    blocks_to_jail = max(0, threshold - missed)
    secs = blocks_to_jail * blocks_per_sec
    jail_time = upgrade_time + datetime.timedelta(seconds=(missed + blocks_to_jail) * blocks_per_sec)
    jail_cest = jail_time + datetime.timedelta(hours=2)
    if missed == 0:
        risk = 'ok'
        eta = ''
    elif missed >= threshold:
        risk = 'JAILED NOW'
        eta = ''
    elif missed > 3000:
        risk = 'HIGH RISK'
        eta = 'jail ~' + jail_cest.strftime('%H:%M CEST')
    elif missed > 0:
        risk = 'MISSING'
        eta = 'jail ~' + jail_cest.strftime('%H:%M CEST')
    print('{:>3} {:<32} {:>7} {:>7.1f}%  {} {}'.format(i+1, moniker, missed, pct, risk, eta))
