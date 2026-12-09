#!/usr/bin/env python3
# kpatch.py — read/inspect an Apple fileset kernelcache's __TEXT_EXEC.
# Subcommands (all read-only unless 'patch'):
#   xref  <kc> <hexvaddr>...                  find ADRP(+ADD/+LDR) refs to each vaddr
#   dis   <kc> <hexvaddr> <count>             mini-disassemble a window
#   find  <kc> <hexword> <hexmask>           find all insns matching (w & mask)==word
#   funcstart <kc> <hexvaddr>                 scan back to a likely function start
#   patch <kc> <out> <hexvaddr>=<hexword>...  write copies with words replaced
import sys, struct, mmap

def load(path):
    f=open(path,'rb'); d=mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)
    ncmds,=struct.unpack_from('<I',d,16); off=32; segs=[]
    for _ in range(ncmds):
        cmd,sz=struct.unpack_from('<II',d,off)
        if cmd==0x19:
            name=d[off+8:off+24].rstrip(b'\0').decode('latin1')
            va,vs,fo,fs=struct.unpack_from('<QQQQ',d,off+24); segs.append((name,va,fo,fs))
        off+=sz
    te=[s for s in segs if s[0]=='__TEXT_EXEC'][0]
    return d,segs,te

def v2o(segs,v):
    for n,va,fo,fs in segs:
        if va<=v<va+fs: return fo+(v-va)

def rd32(d,segs,v): return struct.unpack_from('<I',d,v2o(segs,v))[0]

def xref(d,te,targets):
    name,TVA,TFO,TFS=te
    pages={t&~0xfff for t in targets}
    recent={}  # rd -> (idx,page)
    res={t:[] for t in targets}
    for k in range(TFS//4):
        i=k*4; w,=struct.unpack_from('<I',d,TFO+i); pc=TVA+i
        if (w&0x9f000000)==0x90000000:
            immhi=(w>>5)&0x7ffff; immlo=(w>>29)&3; imm=(immhi<<2|immlo)
            if imm&(1<<20): imm-=1<<21
            recent[w&31]=(k,(pc&~0xfff)+(imm<<12)); continue
        rn=(w>>5)&31
        if (w&0x7f800000)==0x11000000:  # ADD imm (shift in bit22)
            low=((w>>10)&0xfff)<<(12 if (w>>22)&1 else 0); rd=w&31
            r=recent.get(rn)
            if r and k-r[0]<=80:
                t=r[1]+low
                if t in res: res[t].append(('ADD',pc,rd))
            if rd!=rn and (w&31) in recent: recent.pop(w&31,None)
        elif (w&0x3b000000)==0x39000000:  # LDR/STR unsigned imm
            size=(w>>30)&3; low=((w>>10)&0xfff)<<size
            r=recent.get(rn)
            if r and k-r[0]<=80:
                t=r[1]+low
                if t in res: res[t].append(('LDR',pc,w&31))
    return res

# ---- mini disassembler (enough to read control flow + patch anchors) ----
def dis1(w,pc):
    rn=(w>>5)&31; rd=w&31; rm=(w>>16)&31
    def R(n,sf=1): return ('x' if sf else 'w')+(str(n) if n!=31 else ('sp' if False else 'zr'))
    if w==0xd503201f: return "nop"
    if w==0xd65f03c0: return "ret"
    if (w&0xfc000000)==0x14000000:
        off=(w&0x3ffffff); off=off-(1<<26) if off&(1<<25) else off; return f"b {pc+off*4:#x}"
    if (w&0xfc000000)==0x94000000:
        off=(w&0x3ffffff); off=off-(1<<26) if off&(1<<25) else off; return f"bl {pc+off*4:#x}"
    if (w&0xff000010)==0x54000000:
        off=(w>>5)&0x7ffff; off=off-(1<<19) if off&(1<<18) else off
        c=["eq","ne","hs","lo","mi","pl","vs","vc","hi","ls","ge","lt","gt","le","al"][w&0xf]
        return f"b.{c} {pc+off*4:#x}"
    if (w&0x7f000000)==0x34000000:
        sf=(w>>31)&1; off=(w>>5)&0x7ffff; off=off-(1<<19) if off&(1<<18) else off
        op="cbnz" if (w>>24)&1 else "cbz"; return f"{op} {R(rd,sf)}, {pc+off*4:#x}"
    if (w&0x7e000000)==0x36000000:
        b5=(w>>31)&1; b40=(w>>19)&0x1f; bit=(b5<<5)|b40; off=(w>>5)&0x3fff
        off=off-(1<<14) if off&(1<<13) else off; op="tbnz" if (w>>24)&1 else "tbz"
        return f"{op} {R(rd,b5)}, #{bit}, {pc+off*4:#x}"
    if (w&0x9f000000)==0x90000000:
        immhi=(w>>5)&0x7ffff; immlo=(w>>29)&3; imm=(immhi<<2|immlo); imm=imm-(1<<21) if imm&(1<<20) else imm
        return f"adrp {R(rd)}, {((pc&~0xfff)+(imm<<12)):#x}"
    if (w&0x7f800000)==0x11000000:
        sf=(w>>31)&1; sh=(w>>22)&1; imm=((w>>10)&0xfff)<<(12 if sh else 0); return f"add {R(rd,sf)}, {R(rn,sf)}, #{imm:#x}"
    if (w&0x7f800000)==0x51000000:
        sf=(w>>31)&1; sh=(w>>22)&1; imm=((w>>10)&0xfff)<<(12 if sh else 0); return f"sub {R(rd,sf)}, {R(rn,sf)}, #{imm:#x}"
    if (w&0x7f800000)==0x71000000:
        sf=(w>>31)&1; imm=((w>>10)&0xfff); return f"subs {R(rd,sf)}, {R(rn,sf)}, #{imm:#x}  (cmp if rd=zr)"
    if (w&0x7f800000)==0x31000000:
        sf=(w>>31)&1; imm=((w>>10)&0xfff); return f"adds {R(rd,sf)}, {R(rn,sf)}, #{imm:#x}"
    if (w&0x7f800000)==0x52800000:
        sf=(w>>31)&1; imm=(w>>5)&0xffff; return f"movz {R(rd,sf)}, #{imm:#x}"
    if (w&0x7f800000)==0x72800000:
        sf=(w>>31)&1; imm=(w>>5)&0xffff; hw=(w>>21)&3; return f"movk {R(rd,sf)}, #{imm:#x}, lsl #{hw*16}"
    if (w&0x7f800000)==0x12800000:
        sf=(w>>31)&1; imm=(w>>5)&0xffff; return f"movn {R(rd,sf)}, #{imm:#x}"
    if (w&0xffe00c00)==0x39400000 or (w&0xffc00000)==0x39400000:
        size=(w>>30)&3; imm=((w>>10)&0xfff)<<size; ld="ldr" if (w>>22)&1 else "str"; t="b" if size==0 else "h" if size==1 else ""
        return f"{ld}{t} {R(rd, size==3)}, [{R(rn)}, #{imm:#x}]"
    if (w&0x3b000000)==0x39000000:
        size=(w>>30)&3; imm=((w>>10)&0xfff)<<size; ld="ldr" if (w>>22)&1 else "str"
        return f"{ld} {R(rd, size==3)}, [{R(rn)}, #{imm:#x}]"
    if (w&0xff000000)==0x6b000000 or (w&0xff200000)==0x6b000000:
        return f"subs(cmp) reg {R(rd)}, {R(rn)}, {R(rm)}"
    return f".word {w:#010x}"

def main():
    cmd=sys.argv[1]; d,segs,te=load(sys.argv[2])
    if cmd=='xref':
        ts=[int(x,16) for x in sys.argv[3:]]; r=xref(d,te,set(ts))
        for t in ts: print(f"{t:#x}: "+", ".join(f"{k}@{pc:#x}(r{rd})" for k,pc,rd in r[t]))
    elif cmd=='dis':
        v=int(sys.argv[3],16); n=int(sys.argv[4])
        for k in range(n):
            pc=v+k*4; w=rd32(d,segs,pc); print(f"{pc:#x}: {w:08x}  {dis1(w,pc)}")
    elif cmd=='find':
        word=int(sys.argv[3],16); mask=int(sys.argv[4],16); name,TVA,TFO,TFS=te; out=[]
        for k in range(TFS//4):
            w,=struct.unpack_from('<I',d,TFO+k*4)
            if (w&mask)==word: out.append(TVA+k*4)
        print(f"{len(out)} matches:", " ".join(hex(x) for x in out[:60]))
    elif cmd=='funcstart':
        v=int(sys.argv[3],16)
        # scan back for 'ret'/'b' terminator followed by prologue-ish, or paciasp/pacibsp/stp
        for k in range(0,4000):
            pc=v-k*4; w=rd32(d,segs,pc)
            if w in (0xd503233f,0xd503237f):  # paciasp / pacibsp
                print(f"func start ~ {pc:#x} (pac)"); return
            if (w&0xffc003e0)==0xa9800000 and ((w>>5)&31)==31 and (w&0xffe0001f)==0xa98003e0:
                pass
        print("no pac prologue found within range")
    elif cmd=='patch':
        out=sys.argv[3]; data=bytearray(open(sys.argv[2],'rb').read())
        for spec in sys.argv[4:]:
            a,b=spec.split('='); v=int(a,16); w=int(b,16); o=v2o(segs,v)
            old=struct.unpack_from('<I',data,o)[0]; struct.pack_into('<I',data,o,w)
            print(f"{v:#x}: {old:08x} -> {w:08x}")
        open(out,'wb').write(data); print("wrote",out)

main()
